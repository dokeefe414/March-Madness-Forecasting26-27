"""Prior-date matchup, momentum, schedule and conditional ensemble benchmark.

Historical research only; never changes the operational forecast or ledger.
"""
from __future__ import annotations
import argparse,json,math
from collections import defaultdict
from dataclasses import dataclass,field
from datetime import datetime,timezone
from pathlib import Path
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .state_space_v2 import Filter,BASE,historical_row,replay
from .state_space_v2_backtest import compare,metrics

VERSION="matchup-context-v1"
TRAIN=(2017,2018)
SELECT=(2019,)
TEST=(2021,2022,2023,2024,2025)
CONFIG=(75.,18.,225.,.55,0.)
# Predetermined population reference scales; not fitted on test data.
CENTER=(100.,.50,.34,.30,.20,70.)
SCALE=(15.,.08,.08,.08,.05,10.)
GROUPS={"matchup":tuple(range(12)),"momentum":(12,13),"schedule":(14,15,16),"combined":tuple(range(17))}
WEIGHTS=(0.,.25,.5,.75,1.)

def clip(x,limit=3.):return max(-limit,min(limit,x))
def logistic(x):return 1/(1+math.exp(-clip(x,20.)))
def logit(p):return math.log(p/(1-p))

def profile(own,other):
    f=own["factors"];o=other["factors"]
    values=(own["off"],(f["fgm"]+.5*f["fg3m"])/f["fga"],
            own["extras"]["fg3a"]/f["fga"],f["orb"]/max(1,f["orb"]+o["drb"]),
            f["tov"]/own["poss"],own["poss"])
    return tuple(clip((v-c)/s) for v,c,s in zip(values,CENTER,SCALE))

@dataclass
class Team:
    attack:list=field(default_factory=lambda:[0.]*6)
    allowed:list=field(default_factory=lambda:[0.]*6)
    boxes:int=0
    games:int=0
    momentum:float=0.
    direction:float=0.
    last:int|None=None
    road:int=0
    def averages(self):
        return [x/(self.boxes+6) for x in self.attack],[x/(self.boxes+6) for x in self.allowed]

def matchup(x,y):
    a,d=x.averages();b,e=y.averages()
    # Opposing offense and allowed rates interact, not just rank differences.
    # First six are additive expected-rate gaps; next six are interaction terms.
    return [clip(a[i]+e[i]-b[i]-d[i]) for i in range(6)]+[clip(a[i]*e[i]-b[i]*d[i]) for i in range(6)]

def rest(t,day):
    return min(7,max(0,day-t.last-1)) if t.last is not None else 3

def features(x,y,day,venue):
    z=matchup(x,y)
    return z+[clip(x.momentum-y.momentum),clip(x.direction-y.direction),
        (rest(x,day)-rest(y,day))/4,
        (min(x.road,4)-min(y.road,4))/4,
        float(x.last is not None and rest(x,day)==0)-float(y.last is not None and rest(y,day)==0)]

def season_rows(games,pairs,priors,masked=False,return_state=False,initial_filter=None):
    # Optional research-only injection; default and existing prospective calls unchanged.
    model=initial_filter if initial_filter is not None else Filter(CONFIG,priors)
    teams=defaultdict(Team);days=defaultdict(list);rows=[]
    for g in games:days[g.day_num].append(g)
    for day,batch in sorted(days.items()):
        updates=defaultdict(list);observations=[]
        for g in sorted(batch,key=lambda g:g.contest_id):
            h,a,margin,venue=historical_row(g)
            x,y=teams[h],teams[a];p=model.predict(h,a,venue)
            rows.append({"season":g.season,"day":day,"venue":venue,"id":g.contest_id,
                "y":int(margin>0),"p":p,"x":features(x,y,day,venue),
                "boxEligible":min(x.boxes,y.boxes)>=3,"scheduleEligible":x.last is not None and y.last is not None})
            # Pre-day skill residual, not raw recent win percentage.
            expected=model.state(h).mean-model.state(a).mean+(CONFIG[0] if venue=="home" else 0.)
            # When training venue is masked do not use its labels for residuals or road streak.
            if masked and venue=="home":expected-=CONFIG[0]
            residual=clip((18*margin-expected)/225)
            pair=pairs.get(g.contest_id)
            hp=ap=None
            if pair:
                hb,ab=(pair["winner"],pair["loser"]) if h==g.winner else (pair["loser"],pair["winner"])
                hp,ap=profile(hb,ab),profile(ab,hb)
                # Opponent-adjusted profiles use only prior-date observed opponent tendencies.
                xa,xd=x.averages();ya,yd=y.averages()
                hp,ap=tuple(clip(v-o) for v,o in zip(hp,yd)),tuple(clip(v-o) for v,o in zip(ap,xd))
                # Allowed profiles remove the opposing pre-day attack, independently.
                hd=tuple(clip(v-o) for v,o in zip(profile(ab,hb),ya))
                ad=tuple(clip(v-o) for v,o in zip(profile(hb,ab),xa))
            else:hd=ad=None
            updates[h].append((residual,hp,hd,False))
            updates[a].append((-residual,ap,ad,not masked and venue=="home"))
            observations.append((h,a,margin,"unknown" if masked else venue))
        for team,obs in updates.items():
            t=teams[team];mean=sum(o[0] for o in obs)/len(obs)
            t.momentum=.72*t.momentum+.28*mean
            t.direction=.72*t.direction+.28*(1 if mean>.5 else -1 if mean<-.5 else 0)
            t.last=day;t.games+=len(obs)
            t.road=t.road+1 if all(o[3] for o in obs) else 0
            for _,attack,allowed,_ in obs:
                if attack is not None:
                    t.attack=[a+b for a,b in zip(t.attack,attack)]
                    t.allowed=[a+b for a,b in zip(t.allowed,allowed)]
                    t.boxes+=1
        model.update_day(observations)
    return (rows,model,teams) if return_state else rows

def fit(rows,indices):
    # Fixed ridge penalty, fixed iterations; offset is pinned State-Space logit.
    if not rows:raise ValueError("No development games")
    data=[(logit(r["p"]),r["y"],[r["x"][i] for i in indices]) for r in rows]
    w=[0.]*len(indices)
    for _ in range(100):
        grad=[0.]*len(w)
        for offset,y,x in data:
            err=logistic(offset+sum(a*b for a,b in zip(w,x)))-y
            for j,v in enumerate(x):grad[j]+=err*v
        w=[v-.4*(g/len(data)+.02*v) for v,g in zip(w,grad)]
    return w

def predict(r,indices,w):
    return logistic(logit(r["p"])+sum(r["x"][i]*v for i,v in zip(indices,w)))

def bucket(r):
    confidence=max(r["p"],1-r["p"])
    return ("neutral" if r["venue"]=="neutral" else "home")+(" / close" if confidence<.65 else " / favorite")

def choose_weights(rows):
    result={}
    for name in sorted({bucket(r) for r in rows}):
        group=[r for r in rows if bucket(r)==name]
        # Convex weight on residual model, fitted on separate 2019 only.
        def loss(w):return sum(((1-w)*r["p"]+w*r["combined"]-r["y"])**2 for r in group)/len(group)+.0005*w*w
        result[name]=min(WEIGHTS,key=lambda w:(loss(w),w)) if len(group)>=150 else 0.
    return result

def add_predictions(rows,coefficients):
    return [{**r,**{k:predict(r,ix,coefficients[k]) for k,ix in GROUPS.items()}} for r in rows]

def score(rows,key,baseline="p"):
    return compare([{**r,"p":r[baseline]} for r in rows],[{**r,"p":r[key]} for r in rows])

def confidence_audit(rows,key):
    out=[]
    for lo,hi in ((.5,.6),(.6,.7),(.7,.8),(.8,.9),(.9,1.00001)):
        cohort=[r for r in rows if lo<=max(r[key],1-r[key])<hi]
        if not cohort:continue
        actual=sum(.5 if r[key]==.5 else int((r[key]>.5)==bool(r["y"])) for r in cohort)/len(cohort)
        expected=sum(max(r[key],1-r[key]) for r in cohort)/len(cohort)
        out.append({"band":[lo,min(hi,1.)],"games":len(cohort),"expectedFavoriteWin":expected,"actualFavoriteWin":actual,"upsetRate":1-actual})
    return out

def summarize(rows):
    return {"games":len(rows),"comparisons":{k:score(rows,k) for k in (*GROUPS,"ensemble")},
        "ensembleVsCombined":score(rows,"ensemble","combined"),
        "boxEligibleGames":sum(r["boxEligible"] for r in rows),
        "scheduleEligibleGames":sum(r["scheduleEligible"] for r in rows),
        "confidence":confidence_audit(rows,"ensemble"),
        "disagreements":score([r for r in rows if (r["p"]>.5)!=(r["ensemble"]>.5)],"ensemble"),
        "lowEvidence":score([r for r in rows if not r["boxEligible"] or not r["scheduleEligible"]],"ensemble")}

def evaluate(raw,pairs,coverage):
    for year in (2016,*TRAIN,*SELECT,2020,*TEST):
        games=raw.get(year,[])
        if len(games)<3000 or max(g.day_num for g in games)<(120 if year==2020 else 132):raise ValueError("Incomplete season")
    for year in (*TRAIN,*SELECT,*TEST):
        if coverage["coverageBySeason"][str(year)]["coverage"]<.90:raise ValueError("Insufficient verified box coverage")
    priors={y:replay(raw[y],BASE)[1] for y in (2016,2017,2018,2020,2021,2022,2023,2024)}
    def get(years,masked):
        return [r for y in years for r in season_rows(raw[y],pairs.get(y,{}),priors[y-1],masked)]
    regimes={}
    for masked in (False,True):
        train=get(TRAIN,masked)
        coef={k:fit(train,ix) for k,ix in GROUPS.items()}
        dev=add_predictions(get(SELECT,masked),coef)
        weights=choose_weights(dev)
        test=add_predictions(get(TEST,masked),coef)
        for r in test:
            w=weights.get(bucket(r),0.)
            r["ensemble"]=(1-w)*r["p"]+w*r["combined"]
        summary=summarize(test)
        by=[{"season":y,**summarize([r for r in test if r["season"]==y])} for y in TEST]
        c=summary["comparisons"]["ensemble"]
        gate=bool(c["gain"]>=.001 and c["dateBlock95"] and c["dateBlock95"][0]>0
            and c["candidate"]["logLoss"]<=c["baseline"]["logLoss"]
            and c["candidate"]["ece"]<=c["baseline"]["ece"]+.005
            and sum(x["comparisons"]["ensemble"]["gain"]>0 for x in by)>=4)
        regimes["masked" if masked else "known"]={"coefficients":coef,"weights":weights,
            "summary":summary,"bySeason":by,"historicalGate":gate}
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
        "trainingSeasons":list(TRAIN),"blendSelectionSeasons":list(SELECT),"holdoutSeasons":list(TEST),
        "historicalGate":all(r["historicalGate"] for r in regimes.values()),"regimes":regimes,"boxCoverage":coverage,
        "source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
        "limitations":["Historical previously examined seasons, not blind or original prospective forecasts.",
            "Estimated possessions, observed box counts, opponent adjustment is a shrunk approximation.",
            "Opponent three-point attempt tendencies, not directly observed perimeter defense or shot quality.",
            "Rest and consecutive road designations only; no verified arena coordinates or travel distance.",
            "Masked training removes road streak labels and venue from skill observations; target venue remains known.",
            "No production selector or immutable archive changes."]}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir)
    raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    pairs,coverage=parse_detail(download_detailed(),raw,(*TRAIN,*SELECT,*TEST))
    report=evaluate(raw,pairs,coverage)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("Matchup context result:",json.dumps({k:{"gate":v["historicalGate"],"weights":v["weights"],"comparisons":v["summary"]["comparisons"]} for k,v in report["regimes"].items()}))
if __name__=="__main__":main()
