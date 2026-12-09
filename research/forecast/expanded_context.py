"""Incremental prior-date schedule, variance and repeat-opponent context.

No inferred conference memberships, arena coordinates or cross-provider player IDs.
Separate observed features from their eligibility; never use target-game data.
"""
from __future__ import annotations
import argparse,json,math
from collections import defaultdict,deque
from dataclasses import dataclass,field
from datetime import datetime,timezone
from pathlib import Path
from .nonlinear_ml import collect,fit_model,predict,blend
from .matchup_context import TRAIN,SELECT,TEST,clip,logistic,logit
from .preseason_priors import history_for,PriorFilter
from .adaptive_selection import PRIOR,gate
from .state_space_v2 import historical_row
from .state_space_v2_backtest import compare
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
VERSION="expanded-training-context-v1"
GROUPS={"schedule":("seasonOpponentStrength","recentOpponentStrength","scheduleChange","strongOpponentExposure"),
        "variability":("residualVariance","recentResidualVariance","marginVariance","residualTailRate"),
        "repeatOpponent":("priorPairResidual","priorPairGames")}
KEYS=tuple(k for g in GROUPS.values() for k in g)
PENALTIES=(.02,.08,.2)
BLENDS=(0.,.25,.5,.75,1.)
FAMILIES=("schedule","variability","repeatOpponent","all")
@dataclass
class Team:
    opponents:list=field(default_factory=list)
    residuals:list=field(default_factory=list)
    margins:list=field(default_factory=list)

def mean(x,prior=0.,n=4.):return (sum(x)+n*prior)/(len(x)+n)
def variance(x,prior=1.,n=6.):
    mu=mean(x,0.,n)
    return (sum((v-mu)**2 for v in x)+n*prior)/(len(x)+n)
def profile(t):
    o=t.opponents;r=t.residuals;m=t.margins
    all_s=mean(o);recent=mean(o[-5:])
    return (all_s,recent,recent-all_s,mean([float(v>.5) for v in o],.3),
        math.sqrt(variance(r)),math.sqrt(variance(r[-5:])),math.sqrt(variance(m)),
        mean([float(abs(v)>1.5) for v in r],.15))
def features(h,a,pair):
    x,y=profile(h),profile(a)
    supported=len(h.opponents)>=4 and len(a.opponents)>=4
    z=[clip(v-w) if supported else 0. for v,w in zip(x,y)]
    # Pair history is directed; count is symmetric and cannot alone change
    # win direction. Signed residual is shrunk by six pseudo-observations.
    z.extend((clip(mean(pair,0.,6.)),0.))
    return z,{"schedule":supported,"variability":supported,"repeatOpponent":bool(pair)}
def contexts(games,history,year):
    model=PriorFilter(history,year,PRIOR);teams=defaultdict(Team);pairs=defaultdict(list);out={};days=defaultdict(list)
    for g in games:days[g.day_num].append(g)
    for day,batch in sorted(days.items()):
        obs=[];updates=[]
        for g in sorted(batch,key=lambda g:g.contest_id):
            h,a,margin,venue=historical_row(g);x,y=teams[h],teams[a]
            z,eligible=features(x,y,pairs[h,a])
            if g.contest_id in out:raise ValueError("Duplicate contest")
            out[g.contest_id]={"extra":z,"eligible":eligible,"pairGames":len(pairs[h,a]),"skillP":model.predict(h,a,venue)}
            # Mask venue in skill updates exactly as reference. Residual uses
            # prior-day skill estimates, not the rating after the game.
            hm,am=model.state(h).mean,model.state(a).mean
            residual=clip((max(-400.,min(400.,18*margin))-(hm-am))/225.)
            updates.append((h,a,clip((am-1500)/200),clip((hm-1500)/200),residual,clip(margin/15)))
            obs.append((h,a,margin,"unknown"))
        for h,a,ho,ao,r,m in updates:
            for t,o,v,z in ((h,ho,r,m),(a,ao,-r,-m)):
                s=teams[t];s.opponents.append(o);s.residuals.append(v);s.margins.append(z)
            pairs[h,a].append(r);pairs[a,h].append(-r)
        model.update_day(obs)
    return out
def rows_for(raw,pairs,history,y):
    base=collect(raw,pairs,history,y);extra=contexts(raw[y],history,y)
    if len(base)!=len(extra) or set(extra)!={r["id"] for r in base}:raise ValueError("Source alignment")
    out=[]
    for r in base:
        c=extra[r["id"]]
        if abs(logit(c["skillP"])-r["x"][1])>1e-9:raise ValueError("Prior skill replay disagreement")
        out.append({**r,**c})
    return out
def indices(f):
    if f not in FAMILIES:raise ValueError("Unknown feature family")
    return tuple(i for i,k in enumerate(KEYS) if f=="all" or k in GROUPS[f])
def fit(rows,ix,penalty):
    w=[0.]*len(ix);data=[(logit(r["p"]),r["y"],[r["extra"][i] for i in ix]) for r in rows]
    for _ in range(120):
        grad=[0.]*len(w)
        for p,y,x in data:
            e=logistic(p+sum(a*b for a,b in zip(w,x)))-y
            for j,v in enumerate(x):grad[j]+=e*v
        w=[v-.4*(g/len(data)+penalty*v) for v,g in zip(w,grad)]
    return w
def apply(rows,ix,w,b):
    return [{**r,"p":(1-b)*r["p"]+b*logistic(logit(r["p"])+sum(r["extra"][i]*v for i,v in zip(ix,w)))} for r in rows]
def loss(rows):return sum((r["p"]-r["y"])**2 for r in rows)/len(rows)
def select(fit_rows,check):
    trials=[]
    for family in FAMILIES:
        ix=indices(family)
        for penalty in PENALTIES:
            w=fit(fit_rows,ix,penalty)
            for b in BLENDS:
                l=loss(apply(check,ix,w,b))
                trials.append({"family":family,"penalty":penalty,"blend":b,"coefficients":w,"features":[KEYS[i] for i in ix],"brier":l,"objective":l+.00025*b*b})
    return min(trials,key=lambda r:(r["objective"],r["blend"],len(r["features"]),r["family"],-r["penalty"])),trials
def compare_ids(a,b):
    if len(a)!=len(b) or any((x["season"],x["id"])!=(y["season"],y["id"]) for x,y in zip(a,b)):raise ValueError("Unmatched games")
    return compare(a,b)
def summary(a,b):
    return {"overall":compare_ids(a,b),"bySeason":[{"season":y,**compare_ids([r for r in a if r["season"]==y],[r for r in b if r["season"]==y])} for y in TEST]}
def evaluate(raw,pairs,coverage):
    years=(*TRAIN,*SELECT,*TEST)
    for y in years:
        if len(raw.get(y,[]))<3000 or max(g.day_num for g in raw[y])<132 or coverage["coverageBySeason"][str(y)]["coverage"]<.9:raise ValueError("Incomplete source")
    history=history_for(raw,(y-1 for y in years));data={y:rows_for(raw,pairs,history,y) for y in years}
    train=[r for y in TRAIN for r in data[y]];check=[r for y in SELECT for r in data[y]];test=[r for y in TEST for r in data[y]]
    # Existing calibration comparator is exactly frozen. New context is fitted
    # incrementally on both the uncalibrated and calibrated probability offsets.
    cm=fit_model(train,"calibration",10.)
    cal=lambda rows:blend(rows,predict(cm,rows,"calibration"),.5)
    controls={"strong":(train,check,test),"calibration":(cal(train),cal(check),cal(test))}
    results={}
    for name,(tr,de,te) in controls.items():
        best,trials=select(tr,de);ix=indices(best["family"]);candidate=apply(te,ix,best["coefficients"],best["blend"])
        s=summary(te,candidate);passed=bool(best["blend"]>0 and gate(s["overall"],s["bySeason"]))
        groups={}
        for fam in FAMILIES:
            rec=min((r for r in trials if r["family"]==fam),key=lambda r:(r["objective"],r["blend"],-r["penalty"]))
            groups[fam]={"selected":rec,**summary(te,apply(te,indices(fam),rec["coefficients"],rec["blend"]))}
        results[name]={"selected":best,"trials":trials,**s,"historicalGate":passed,"groups":groups,
            "segments":{k:compare_ids([r for r in te if fn(r)],[v for r,v in zip(te,candidate) if fn(r)]) for k,fn in (
              ("early",lambda r:r["early"]),("established",lambda r:not r["early"]),("neutral",lambda r:r["venue"]=="neutral"),("repeatOpponent",lambda r:r["eligible"]["repeatOpponent"]),("supportedSchedule",lambda r:r["eligible"]["schedule"]))}}
    return {"trainingGames":len(train),"selectionGames":len(check),"holdoutGames":len(test),"results":results,
       "featureCoverage":{k:sum(r["eligible"][k] for r in test) for k in GROUPS},
       "featureNames":list(KEYS),"historicalGate":all(v["historicalGate"] for v in results.values()),
       "calibrationControl":compare_ids(test,controls["calibration"][2])}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir);raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes());pairs,coverage=parse_detail(download_detailed(),raw,(*TRAIN,*SELECT,*TEST))
    h=evaluate(raw,pairs,coverage)
    d={"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),"historical":h,
       "source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
       "policy":"Prior-date opponent skill at time of earlier games, season and last-five schedule strength, exposure above 1600 skill, shrunk score-residual and margin variability, tail frequency, repeat-opponent residual. Four games per team for schedule/variance; unsupported differences zero. Same-day updates batched; no target-game outcomes or boxes in features. Pair residual is directed and shrunk; symmetric pair count used for coverage only (zero directional coefficient). Fit offset ridge on 2017–18, choose groups/penalty/blend on 2019, compare identical 2021–25 games to strong and frozen calibration controls separately. All previous holdouts examined; exploratory only. Player and roster data are separate provider research, no unverified ID joins. Travel and historical conference membership unavailable from pinned source, not inferred. No production or ledger changes."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Expanded context:",json.dumps({"holdoutGames":h["holdoutGames"],"featureCoverage":h["featureCoverage"],"historicalGate":h["historicalGate"],"results":{k:{j:v[j] for j in ("selected","overall","historicalGate","groups")} for k,v in h["results"].items()}}))
if __name__=="__main__":main()
