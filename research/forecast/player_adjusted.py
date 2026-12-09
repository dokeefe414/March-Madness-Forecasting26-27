"""ESPN-ID aligned player-feature incremental benchmark, historical only."""
from __future__ import annotations
import argparse,hashlib,json,math
from collections import Counter,defaultdict
from datetime import date,datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from .player_intelligence import BASE,FIELDS,ASSETS,parse,replay,ident,integer
from .state_space_v2 import Filter,Skill,BASE as SS_BASE,replay as skill_replay
from .state_space_v2_backtest import compare
from .matchup_context import CONFIG,logistic,logit,clip
from .core import Game

VERSION="player-adjusted-strength-v1"
TRAIN=(2022,2023)
SELECT=2024
TEST=(2025,2026)
# Asset ID, byte count, and pinned SHA-256. Older assets use observed
# digests from the successful December 7 benchmark, not provider claims.
PLAYER={
 2021:(530377389,2332195,"5fab65cc7be24e8c6b07672c8f661bbf14fe5a93f256d2ca4a1a9a7b63bb006f"),
 2022:(530379464,3259472,"86e3b24159222f27e150085aa91935de549ff4f45b3f5823d130595cf83a3ff4"),
 2023:(136827998,4300755,"5ab4586a8bcb7822a5cff94de3b97355d1d77a727d0320b44904a846b2474e05"),2024:(203075479,4293818,"5a0953a8199af746873f9a5cb48d31d327f489e220e65f9c6878830bf550de2a"),
 2025:(530382386,3497463,ASSETS[2025][0]),2026:(540047372,3397951,ASSETS[2026][0])}
SCHEDULE={2021:(103093437,465503,"26b26e9fd035a567ca66e65fadd8a3df9482e25e4a1c63ff40466e0d99c9cc76"),2022:(103094603,621024,"75a702d5c8db85bfd7ad30bc046a801742b88ac3f7a900d7e05450a6a4c10276"),
 2023:(136828039,1039184,"1a75500bd669a2e0f01b39623a1aa28d8d4cc1b8658f8adbabfc5319c73c496c"),2024:(203075540,1024630,"27889ecf392a9a6281e7898dc39d51a2f4a4576f689533dda0d67c4d57d52602"),
 2025:(476258610,1433410,"e01bf54b51c8d71b00cd8144e9a022ed170af2c2e57787b1cef672340891c45b"),
 2026:(540063494,1761833,"480896940f9502e537513386efa1ece6ed9cac0bcd8bd30f3493aa6254912aec")}
SCHED_BASE="https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_schedules/"
SCHED_FIELDS=("game_id","game_date","season","season_type","home_id","away_id","home_score","away_score","neutral_site","status_type_name","status_type_completed")
PLAYER_KEYS=("returningMinuteShare","incomingMinuteShare","unknownMinuteShare","ambiguousMinuteShare","priorTeamMinutesRepresented","topThreeMinuteShare","priorScoringPointsPer40","priorScoringMinuteCoverage")
GRID=(.01,.04,.12)
WEIGHTS=(0.,.25,.5,.75,1.)

def download(year,kind,folder):
    import pyarrow.parquet as pq
    aid,size,expected=(PLAYER if kind=="player" else SCHEDULE)[year]
    name=f"player_box_{year}.parquet" if kind=="player" else f"mbb_schedule_{year}.parquet"
    url=(BASE if kind=="player" else SCHED_BASE)+name
    # Fetch exact release asset ID metadata first, not merely a mutable name.
    api=f"https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/assets/{aid}"
    with urlopen(Request(api,headers={"User-Agent":"MarchPlayerResearch/1.0","Accept":"application/vnd.github+json"}),timeout=30) as resp:
        meta=json.load(resp)
    if meta["id"]!=aid or meta["name"]!=name or meta["size"]!=size or meta["browser_download_url"]!=url:raise ValueError("Release identity changed")
    with urlopen(Request(url,headers={"User-Agent":"MarchPlayerResearch/1.0"}),timeout=90) as resp:raw=resp.read(size+1)
    digest=hashlib.sha256(raw).hexdigest()
    if len(raw)!=size or expected and expected!=digest or meta.get("digest") and meta["digest"]!="sha256:"+digest:raise ValueError("Release digest or size mismatch")
    folder.mkdir(parents=True,exist_ok=True);path=folder/name;path.write_bytes(raw)
    table=pq.ParquetFile(path);fields=FIELDS if kind=="player" else SCHED_FIELDS
    if not set(fields)<=set(table.schema_arrow.names):raise ValueError("Missing source fields "+name)
    return table.read(columns=list(fields)).to_pylist(),{"assetId":aid,"bytes":size,"sha256":digest,"digestPinned":expected is not None,"providerPinned":bool(meta.get("digest")),"url":url}

def schedule_index(rows,year, *, season_types=(2,)):
    result={};bad=set()
    for r in rows:
        try:
            if integer(r["season"])!=year or integer(r["season_type"]) not in season_types or r["status_type_name"]!="STATUS_FINAL" or r["status_type_completed"] is not True:continue
            gid=ident(r["game_id"]);h,a=ident(r["home_id"]),ident(r["away_id"]);hs,as_=integer(r["home_score"]),integer(r["away_score"])
            day=date.fromisoformat(str(r["game_date"])[:10])
            if type(r["neutral_site"]) is not bool or h==a or min(hs,as_)<=0 or hs==as_ or not date(year-1,10,1)<=day<=date(year,4,30):continue
            v={"id":gid,"date":day.isoformat(),"home":h,"away":a,"h":hs,"a":as_,"neutral":r["neutral_site"]}
            if gid in result:bad.add(gid)
            result[gid]=v
        except (KeyError,ValueError,TypeError):continue
    return {k:v for k,v in result.items() if k not in bad}

def align(games,schedule):
    out=[]
    for g in games:
        s=schedule.get(g["id"])
        if not s or g["date"]!=s["date"] or set(g["sides"])!={s["home"],s["away"]}:continue
        if (g["sides"][s["home"]]["score"],g["sides"][s["away"]]["score"])!=(s["h"],s["a"]):continue
        out.append({**g,"schedule":s})
    return out

def game_record(s,year):
    h,a=int(s["home"]),int(s["away"]);hs,as_=s["h"],s["a"];win=hs>as_
    return Game(year,(date.fromisoformat(s["date"])-date(year-1,10,1)).days,
                h if win else a,a if win else h,max(hs,as_),min(hs,as_),"N" if s["neutral"] else "H" if win else "A",s["id"])

class StrongPrior(Filter):
    """Single-season strong-prior sensitivity on this provider's score scale."""
    def __init__(self,prior,counts):
        super().__init__(CONFIG,prior);self.counts=counts
    def state(self,t):
        if t not in self.states:
            if t not in self.priors:self.states[t]=Skill()
            else:
                support=min(1.,self.counts.get(t,0)/25)
                mean=1500+1.15*max(-320,min(320,self.priors[t]-1500))*support
                self.states[t]=Skill(mean,(125+75*(1-support))**2)
        return self.states[t]

def team_features(state):
    n,pts,allowed,fg,three,fga,fta,tov,ast=state
    den=n+5.
    return [(pts-allowed)/(den*15),((fg+.5*three)-.5*fga)/max(300.,fga)/.1,
            (fta-.3*fga)/max(300.,fga)/.2,(tov-12*n)/(den*6),(ast-12*n)/(den*6)]

def player_features(p):
    if not p:return None
    centers=(.45,.20,.25,.0,.45,.45,14.,.6);scales=(.25,.25,.25,.1,.25,.2,10.,.3)
    return [clip(((p[k] if p[k] is not None else c)-c)/s) for k,c,s in zip(PLAYER_KEYS,centers,scales)]

def rows_for(year,games,previous,schedules,prior_schedule):
    prior_games=[game_record(s,year-1) for s in prior_schedule.values()]
    _,priors=skill_replay(prior_games,SS_BASE,masked=True)
    counts=Counter(t for g in prior_games for t in (g.winner,g.loser))
    model=StrongPrior(priors,counts)
    # Player features and team aggregates both use exactly accepted earlier boxes.
    aligned=align(games,schedules);past=align(previous,prior_schedule)
    with_features,_=replay(aligned,past);by=defaultdict(list);state=defaultdict(lambda:[0.]*9);result=[]
    for g in with_features:by[g["date"]].append(g)
    # Update skill on all schedule final scores, not only player-matched games.
    scheduled=defaultdict(list)
    for s in schedules.values():scheduled[s["date"]].append(s)
    for day,batch in sorted(scheduled.items()):
        for g in sorted(by.get(day,[]),key=lambda g:g["id"]):
            s=g["schedule"];h,a=s["home"],s["away"];p=model.predict(int(h),int(a),"neutral" if s["neutral"] else "home")
            x,z=team_features(state[h]),team_features(state[a])
            hp,ap=player_features(g["features"][h]),player_features(g["features"][a])
            eligible=hp is not None and ap is not None
            result.append({"id":g["id"],"season":year,"day":(date.fromisoformat(day)-date(year-1,10,1)).days,
                           "venue":"neutral" if s["neutral"] else "home","y":int(s["h"]>s["a"]),"p":p,
                           "team":[clip(v-w) for v,w in zip(x,z)],"player":[clip(v-w) for v,w in zip(hp,ap)] if eligible else [0.]*len(PLAYER_KEYS),
                           "eligible":eligible,"early":min(state[h][0],state[a][0])<8})
        for g in by.get(day,[]):
            for t,side in g["sides"].items():
                ps=side["players"].values()
                vals=[1,side["score"],side["opponentScore"],*[sum(p[k] for p in ps) for k in ("field_goals_made","three_point_field_goals_made","field_goals_attempted","free_throws_attempted","turnovers","assists")]]
                state[t]=[a+b for a,b in zip(state[t],vals)]
        model.update_day([(int(s["home"]),int(s["away"]),s["h"]-s["a"],"unknown") for s in sorted(batch,key=lambda s:s["id"])])
    return result

def fit(rows,key,offset,penalty):
    if not rows:raise ValueError("Empty development sample")
    w=[0.]*len(rows[0][key]);n=len(rows)
    data=[(logit(r[offset]),r["y"],r[key]) for r in rows]
    for _ in range(100):
        grad=[0.]*len(w)
        for p,y,x in data:
            e=logistic(p+sum(a*b for a,b in zip(w,x)))-y
            for j,v in enumerate(x):grad[j]+=e*v
        w=[v-.35*(g/n+penalty*v) for v,g in zip(w,grad)]
    return w

def adjust(r,key,offset,w):
    return logistic(logit(r[offset])+sum(v*x for v,x in zip(w,r[key])))

def evaluate(rows,audits):
    train=[r for y in TRAIN for r in rows[y]];select=rows[SELECT]
    # Fixed team-only control, fitted on development seasons only.
    tw=fit(train,"team","p",.04)
    for group in rows.values():
        for r in group:r["teamP"]=adjust(r,"team","p",tw)
    trained=[r for r in train if r["eligible"]]
    candidates=[]
    for penalty in GRID:
        w=fit(trained,"player","teamP",penalty)
        for blend in WEIGHTS:
            def p(r):return (1-blend)*r["teamP"]+blend*adjust(r,"player","teamP",w) if r["eligible"] else r["teamP"]
            loss=sum((p(r)-r["y"])**2 for r in select)/len(select)
            candidates.append({"penalty":penalty,"weight":blend,"coefficients":w,"brier":loss,"objective":loss+.00025*blend**2})
    best=min(candidates,key=lambda c:(c["objective"],c["weight"],-c["penalty"]))
    for group in rows.values():
        for r in group:r["candidate"]=(1-best["weight"])*r["teamP"]+best["weight"]*adjust(r,"player","teamP",best["coefficients"]) if r["eligible"] else r["teamP"]
    def paired(sample,a,b):return compare([{**r,"p":r[a]} for r in sample],[{**r,"p":r[b]} for r in sample])
    def summary(sample):return {"games":len(sample),"eligible":sum(r["eligible"] for r in sample),"teamVsSkill":paired(sample,"p","teamP"),"playerVsTeam":paired(sample,"teamP","candidate")}
    test=[r for y in TEST for r in rows[y]];overall=summary(test);by=[{"season":y,**summary(rows[y])} for y in TEST]
    segments={k:summary([r for r in test if fn(r)]) for k,fn in (("eligible",lambda r:r["eligible"]),("coldStart",lambda r:not r["eligible"]),("early",lambda r:r["early"]),("established",lambda r:not r["early"]),("neutral",lambda r:r["venue"]=="neutral"),("listedHome",lambda r:r["venue"]=="home"))}
    x=overall["playerVsTeam"];gate=bool(best["weight"]>0 and x["gain"]>=.001 and x["dateBlock95"] and x["dateBlock95"][0]>0 and x["candidate"]["logLoss"]<=x["baseline"]["logLoss"] and x["candidate"]["ece"]<=x["baseline"]["ece"]+.005 and all(y["playerVsTeam"]["gain"]>0 for y in by))
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"historicalGate":gate,
            "trainingSeasons":list(TRAIN),"selectionSeason":SELECT,"holdoutSeasons":list(TEST),"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
            "teamCoefficients":tw,"selected":best,"development":candidates,"holdout":overall,"bySeason":by,"segments":segments,"sourceAudit":audits,
            "policy":"ESPN-derived same-provider schedule and player boxes; exact game/date/team/score joins, final status, masked skill updates and observed prior-date rotations. This is not the Kaggle matchup ensemble or original prospective evidence. Team-only control includes a stronger prior, scores and prior-date team shooting/turnover/assist aggregates. Player correction uses earlier observed returning/incoming/unknown/ambiguous minute shares, concentration and prior scoring; no actual target lineup or transfer/injury assumptions. Source includes non-DI opponents; no verified DI-only membership filter. Older assets lacking provider digest are asset-ID/size checked and observed SHA recorded, not immutable pins. Two historical holdouts only; no production eligibility."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/player-benchmark"));a=p.parse_args()
    g={};s={};audit={}
    for y in PLAYER:
        pr,pm=download(y,"player",a.data_dir);sr,sm=download(y,"schedule",a.data_dir)
        g[y],pa=parse(pr,y,date(y,5,1));s[y]=schedule_index(sr,y)
        matched=len(align(g[y],s[y]))
        if len(g[y])<3000 or len(s[y])<3000 or matched/len(g[y])<.90 or pa["lastGameDate"]<f"{y}-03-01":raise ValueError("Incomplete ESPN source "+str(y))
        audit[str(y)]={"player":pm,"schedule":sm,"playerAudit":pa,"scheduleFinals":len(s[y]),"matched":matched}
    rows={y:rows_for(y,g[y],g[y-1],s[y],s[y-1]) for y in (*TRAIN,SELECT,*TEST)}
    d=evaluate(rows,audit);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Player adjusted:",json.dumps({k:d[k] for k in ("selected","holdout","bySeason","historicalGate","sourceAudit")}))
if __name__=="__main__":main()
