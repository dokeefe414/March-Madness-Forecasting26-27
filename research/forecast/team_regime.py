"""Persistent opponent-adjusted form vs transient three-point variance.

Historical benchmark against the frozen matchup model with stronger preseason
prior. Descriptive live watch uses current verified prior crosswalk and masked
venue; never modifies power ratings, forecast receipts or original picks.
"""
from __future__ import annotations
import argparse,math,json
from collections import defaultdict,deque,Counter
from dataclasses import dataclass,field
from datetime import datetime,date,timezone
from itertools import product
from pathlib import Path
from .core import Game
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .state_space_v2 import Filter,historical_row
from .state_space_v2_backtest import compare,metrics
from .matchup_context import CONFIG,TRAIN,SELECT,TEST,season_rows,logit,logistic
from .matchup_context_shadow import correction
from .preseason_priors import history_for,PriorFilter
from .efficiency import BOX_URL

VERSION="team-regime-detection-v1"
PRIOR=(1,1.15,320.,True)  # from completed preseason benchmark
WINDOWS=(4,6)
WEIGHTS=(0.,.10,.20,.35,.50)
THRESHOLDS=(.25,.5)
GRID=tuple(product(WINDOWS,THRESHOLDS,WEIGHTS))
SHOOTING_PRIOR=.34
MARGIN_SCALE=225./18.
def clip(x,lim=3.):return max(-lim,min(lim,x))

@dataclass
class Team:
    # Each record is one earlier game-date (multiple same-day games averaged).
    history:deque=field(default_factory=lambda:deque(maxlen=24))
    games:int=0
    boxes:int=0
    made:float=0.
    attempts:float=0.
    allowedMade:float=0.
    allowedAttempts:float=0.
    def shot_rate(self,opponent):
        own=(self.made+100*SHOOTING_PRIOR)/(self.attempts+100)
        allowed=(opponent.allowedMade+100*SHOOTING_PRIOR)/(opponent.allowedAttempts+100)
        return (own+allowed)/2

def shot(box):
    if box is None:return None
    f=box["factors"];a=box["extras"]["fg3a"];m=f["fg3m"]
    if type(a) not in (float,int) or type(m) not in (float,int) or not math.isfinite(a) or not math.isfinite(m) or not 0<=m<=a<=130:raise ValueError("Invalid three-point counts")
    return m,a

def trend(t,w,threshold,adjusted=True):
    # Same paired-box dates for raw and adjusted variants. Require a complete
    # recent and preceding window; do not silently treat missing boxes as zero.
    rows=list(t.history)[-2*w:]
    if len(rows)<2*w or any(r["adjusted"] is None for r in rows):return None
    k="adjusted" if adjusted else "raw"
    old=[r[k] for r in rows[:w]];recent=[r[k] for r in rows[w:]]
    before=sum(old)/w;after=sum(recent)/w
    delta=after-before
    same=sum((v>before) if delta>0 else (v<before) for v in recent)
    watch=abs(delta)>=threshold and same>=math.ceil(.75*w) and after*delta>0
    # Signal is conservative; both a regime change and current residual bias
    # must point in the same direction.
    signal=math.copysign(min(abs(delta),abs(after),1.5),delta) if watch else 0.
    return {"previous":before,"recent":after,"delta":delta,"support":same,"window":w,"signal":signal,
            "status":"improving" if signal>0 else "declining" if signal<0 else "stable",
            "shootingGap":sum(r["shooting"] for r in rows[w:])/w}

def probability(p,h,a,weight):
    if weight==0 or h is None or a is None:return p
    return logistic(logit(p)+weight*(h["signal"]-a["signal"]))

def replay_year(games,pairs,model,context=None):
    groups=defaultdict(list);states=defaultdict(Team);rows=[]
    for g in games:groups[g.day_num].append(g)
    contexts={r["id"]:r for r in context} if context is not None else {}
    for day,batch in sorted(groups.items()):
        updates=defaultdict(list);observations=[]
        for g in sorted(batch,key=lambda g:g.contest_id):
            h,a,margin,venue=historical_row(g);x,y=states[h],states[a]
            if context is not None:
                c=contexts[g.contest_id];p=correction(c["p"],c["x"],venue=="neutral")[-1]
                # Independently replay identical control skill state for score
                # residuals; fail on divergence rather than use mixed histories.
                if abs(model.predict(h,a,venue)-c["p"])>1e-10:raise ValueError("Skill replay disagreement")
                row={**c,"p":p,"home":h,"away":a,"homeGames":x.games,"awayGames":y.games,
                    "signals":{(w,t):[trend(x,w,t,False),trend(y,w,t,False),trend(x,w,t),trend(y,w,t)] for w,t in product(WINDOWS,THRESHOLDS)}}
                rows.append(row)
            # Masked training: no claim that listed source orientation is
            # actual venue; expected margin removes skill gap only.
            expected=(model.state(h).mean-model.state(a).mean)/18.
            raw=clip((max(-400.,min(400.,18*margin))/18.-expected)/MARGIN_SCALE)
            pair=pairs.get(g.contest_id);hs=as_=None;luck=None;adjusted=None
            if pair:
                hb,ab=(pair["winner"],pair["loser"]) if h==g.winner else (pair["loser"],pair["winner"])
                hs,as_=shot(hb),shot(ab)
                # Prior-date shrunk team/opponent three-point rates, using
                # observed attempts. Not a measure of shot quality or causality.
                luck=3*((hs[0]-hs[1]*x.shot_rate(y))-(as_[0]-as_[1]*y.shot_rate(x)))
                adjusted=clip(raw-luck/MARGIN_SCALE)
            updates[h].append((raw,adjusted,luck,hs,as_))
            updates[a].append((-raw,-adjusted if adjusted is not None else None,-luck if luck is not None else None,as_,hs))
            observations.append((h,a,margin,"unknown"))
        for team,obs in updates.items():
            t=states[team];n=len(obs);paired=[o for o in obs if o[1] is not None]
            t.games+=n;t.boxes+=len(paired)
            # Date is usable for the matched raw/adjusted window only when
            # every game that date has paired boxes.
            complete=len(paired)==n
            t.history.append({"day":day,"raw":sum(o[0] for o in obs)/n,
                "adjusted":sum(o[1] for o in obs)/n if complete else None,
                "shooting":sum(o[2] for o in obs)/n if complete else None})
            for _,_,_,own,opp in paired:
                t.made+=own[0];t.attempts+=own[1];t.allowedMade+=opp[0];t.allowedAttempts+=opp[1]
        model.update_day(observations)
    return rows,states,model

def select(rows,adjusted):
    trials=[]
    for w,t,z in GRID:
        predictions=[prediction(r,(w,t,z),adjusted) for r in rows]
        b=sum((p-r["y"])**2 for p,r in zip(predictions,rows))/len(rows)
        trials.append({"window":w,"threshold":t,"weight":z,"brier":b,"objective":b+.00025*z*z})
    best=min(trials,key=lambda r:(r["objective"],r["weight"],r["window"],r["threshold"]))
    return best,trials

def prediction(r,c,adjusted):
    w,t,z=c;s=r["signals"][(w,t)]
    return probability(r["p"],s[2 if adjusted else 0],s[3 if adjusted else 1],z)

def paired(rows,c,adjusted):
    return compare(rows,[{**r,"p":prediction(r,c,adjusted)} for r in rows])
def eligible(r,c):
    w,t,_=c;return all(v is not None for v in r["signals"][(w,t)])
def triggered(r,c):
    w,t,_=c;s=r["signals"][(w,t)]
    return eligible(r,c) and any(v["signal"]!=0 for v in s[2:])

def evaluate(raw,pairs,coverage):
    years=(*TRAIN,*SELECT,*TEST)
    for y in years:
        if len(raw.get(y,[]))<3000 or max(g.day_num for g in raw[y])<132 or coverage["coverageBySeason"][str(y)]["coverage"]<.90:raise ValueError("Incomplete target season")
    history=history_for(raw,(y-1 for y in years))
    data={}
    for y in years:
        prev={t:v["rating"] for t,v in history[y-1].items()}
        c=season_rows(raw[y],pairs[y],prev,True,initial_filter=PriorFilter(history,y,PRIOR))
        data[y]=replay_year(raw[y],pairs[y],PriorFilter(history,y,PRIOR),c)[0]
    dev=[r for y in (*TRAIN,*SELECT) for r in data[y]]
    test=[r for y in TEST for r in data[y]]
    picks={};trials={};hold={}
    for name,adj in (("raw",False),("shootingAdjusted",True)):
        best,grid=select(dev,adj);picks[name]=best;trials[name]=grid
        c=tuple(best[k] for k in ("window","threshold","weight"))
        hold[name]=paired(test,c,adj)
    c=tuple(picks["shootingAdjusted"][k] for k in ("window","threshold","weight"))
    raw_c=tuple(picks["raw"][k] for k in ("window","threshold","weight"))
    a=hold["shootingAdjusted"];by=[{"season":y,"adjusted":paired(data[y],c,True),"raw":paired(data[y],raw_c,False)} for y in TEST]
    incremental=compare([{**r,"p":prediction(r,raw_c,False)} for r in test],[{**r,"p":prediction(r,c,True)} for r in test])
    gate=bool(c[2]>0 and a["gain"]>=.001 and a["dateBlock95"] and a["dateBlock95"][0]>0 and a["candidate"]["logLoss"]<=a["baseline"]["logLoss"] and a["candidate"]["ece"]<=a["baseline"]["ece"]+.005 and sum(v["adjusted"]["gain"]>0 for v in by)>=4)
    # Diagnostic selection fixed even if predictive weight is zero: watch
    # reports an evidence pattern, never an automatic rating change.
    return {"selected":picks,"development":trials,"holdout":hold,"shootingAdjustedVsRaw":incremental,"historicalGate":gate,"bySeason":by,
        "eligibleHoldoutGames":sum(eligible(r,c) for r in test),"triggeredHoldoutGames":sum(triggered(r,c) for r in test),
        "segments":{name:paired([r for r in test if fn(r)],c,True) for name,fn in (
            ("bothSupported",lambda r:eligible(r,c)),("triggered",lambda r:triggered(r,c)),
            ("neutral",lambda r:r["venue"]=="neutral"),("listedHome",lambda r:r["venue"]=="home"),
            ("early",lambda r:min(r["homeGames"],r["awayGames"])<12),("established",lambda r:min(r["homeGames"],r["awayGames"])>=12))}}

def live(ratings,source,boxes,priors,bench):
    stamp=ratings["retrievedAtUtc"];day=ratings["lastGameDate"]
    if ratings.get("mode")!="current" or ratings.get("season")!=2027 or source.get("season")!=2027 or source.get("retrievedAtUtc")!=stamp or boxes.get("schemaVersion")!=1 or boxes.get("season")!=2027 or boxes.get("retrievedAtUtc")!=stamp or boxes.get("sourceUrl")!=BOX_URL or priors.get("season")!=2027 or priors.get("ratingRetrievedAtUtc")!=stamp or priors.get("promotionEligible") is not False:raise ValueError("Live source mismatch")
    records=source["games"];by={str(g["id"]):g for g in records};bs={str(v["id"]):v for v in boxes["games"]}
    if len(records)!=len(by) or len(bs)!=len(boxes["games"]) or len(records)!=ratings["regularSeasonGames"] or boxes["acceptedScoreGames"]!=len(records) or max(g["date"] for g in records)!=day:raise ValueError("Source coverage")
    names={t["name"]:t for t in ratings["teams"]}
    if len(names)!=len(ratings["teams"]):raise ValueError("Duplicate team")
    p={}
    for name,x in priors["priors"].items():
        t=names.get(name)
        if t and str(t.get("espnSourceTeamId"))==str(x["espnTeamId"]) and type(x["rating"]) in (int,float) and 1400<=x["rating"]<=1600:p[name]=1500+(x["rating"]-1500)/.55
    if len(p)<300:raise ValueError("Insufficient live priors")
    games=[];pairs={}
    for gid,g in by.items():
        h,a,hs,as_=g["home"],g["away"],g["homeScore"],g["awayScore"]
        if h not in names or a not in names or h==a or type(hs) is not int or type(as_) is not int or min(hs,as_)<=0 or hs==as_ or g["date"]>day:raise ValueError("Invalid game")
        won=hs>as_;d=date.fromisoformat(g["date"]).toordinal()
        games.append(Game(2027,d,h if won else a,a if won else h,max(hs,as_),min(hs,as_),"N",gid))
        b=bs.get(gid)
        if not b:continue
        if any(b[k]!=g[k] for k in ("date","home","away")):raise ValueError("Box identity")
        def adapt(v):
            f=v.get("factors") or {}
            if not {"fg3m","fg3a"}<=set(f):return None
            return {"factors":f,"extras":{"fg3a":f["fg3a"]}}
        hb,ab=adapt(b["homeBox"]),adapt(b["awayBox"])
        if hb and ab:pairs[gid]={"winner":hb if won else ab,"loser":ab if won else hb}
    if set(bs)-set(by):raise ValueError("Unknown box ID")
    _,states,model=replay_year(games,pairs,Filter(CONFIG,p))
    w,t=bench["selected"]["shootingAdjusted"]["window"],bench["selected"]["shootingAdjusted"]["threshold"]
    rows=[]
    for name,item in names.items():
        if item.get("divisionIConfirmed") is not True:continue
        s=states.get(name)
        a=trend(s,w,t) if s and name in p else None
        raw=trend(s,w,t,False) if a is not None else None
        rows.append({"teamId":item["teamId"],"team":name,"games":s.games if s else 0,"boxes":s.boxes if s else 0,
            "verifiedPrior":name in p,"maskedSkill":model.state(name).mean if s else None,
            "status":a["status"] if a else "unassessed","adjusted":a,"raw":raw,
            "shootingOnlyWatch":bool(raw and raw["status"]!="stable" and a["status"]=="stable")})
    rows.sort(key=lambda r:(-(r["adjusted"]["signal"] if r["adjusted"] else 0),r["team"]))
    return {"sourceRetrievedAtUtc":stamp,"asOf":day,"sourceGames":len(games),"pairedBoxes":len(pairs),"priorTeams":len(p),
        "statusCounts":dict(Counter(r["status"] for r in rows)),"teams":rows}

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("--out",type=Path,required=True);a.add_argument("--data-dir",type=Path,default=Path("research/data/raw"))
    for k in ("ratings","games","boxes","priors"):a.add_argument("--"+k,type=Path)
    p=a.parse_args()
    download_all(p.data_dir);raw,_=read_games((p.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    pairs,coverage=parse_detail(download_detailed(),raw,(*TRAIN,*SELECT,*TEST))
    h=evaluate(raw,pairs,coverage)
    paths=(p.ratings,p.games,p.boxes,p.priors)
    if any(paths) and not all(paths):raise ValueError("All live inputs required together")
    current=live(*(json.loads(x.read_text()) for x in paths),h) if all(paths) else None
    d={"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
        "historical":h,"current":current,"source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
        "policy":"Historical frozen stronger preseason + masked matchup control. Prior-date skill-margin residuals and matched three-point deviation using shrunk own/allowed rates; raw and adjusted windows have identical required paired dates. Four/six recent vs preceding dates, >=75% directional agreement, positive current residual alignment; grid selected on 2017–19, tested 2021–25. No automatic promotion. Three-point adjustment is a descriptive proxy, not identification of random luck, shot quality, injuries or causal team change. Live watch uses verified prior crosswalk and current masked skill, not identical historical preseason scale; missing evidence unassessed. Relative residual patterns are not direct changes to power ranking or forecasts. Historical holdouts previously examined, no prospective validation."}
    p.out.parent.mkdir(parents=True,exist_ok=True);p.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Team regime:",json.dumps({"historical":{k:h[k] for k in ("selected","holdout","shootingAdjustedVsRaw","historicalGate","eligibleHoldoutGames","triggeredHoldoutGames","segments")},"current":None if not current else {"asOf":current["asOf"],"statusCounts":current["statusCounts"],"risers":[r for r in current["teams"] if r["status"]=="improving"][:5],"fallers":[r for r in reversed(current["teams"]) if r["status"]=="declining"][:5]}}))
if __name__=="__main__":main()
