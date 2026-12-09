"""Chronological ML challenger competition against frozen stronger matchup model.

Optional research dependencies imported lazily. No live model transfer,
serialization of untrusted model objects or operational prediction writes.
"""
from __future__ import annotations
import argparse,json,math
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .state_space_v2 import historical_row
from .state_space_v2_backtest import compare
from .matchup_context import TRAIN,SELECT,TEST,season_rows,logit
from .matchup_context_shadow import correction
from .preseason_priors import history_for,PriorFilter,initial_state
from .adaptive_selection import PRIOR,gate

VERSION="nonlinear-ml-v1"
SEED=20271208
FEATURES=("controlLogit","skillLogit","venueDirection",
    "offenseGap","efgGap","threeAttemptGap","reboundGap","turnoverGap","paceGap",
    "offenseInteraction","efgInteraction","threeAttemptInteraction","reboundInteraction","turnoverInteraction","paceInteraction",
    "momentumGap","directionGap","restGap","roadGap","backToBackGap",
    "experienceGap","priorMeanGap","priorSdGap",
    "minimumExperience","maximumExperience","boxEligible","scheduleEligible","bothPriors")
SIGNED=23
FAMILIES=("calibration","logistic","boosting","forest","neural")
GRID={
    "calibration":(.1,1.,10.),
    "logistic":(.01,.1,1.),
    "boosting":(2,3,4),
    "forest":(4,6,8),
    "neural":(16,32,64),
}
BLENDS=(0.,.25,.5,.75,1.)

def vector(r,hg,ag,hp,ap):
    # hp/ap = preseason (mean,sd,known), not postseason ratings.
    p=correction(r["p"],r["x"],r["venue"]=="neutral")[-1]
    x=[logit(p),logit(r["p"]),float(r["venue"]=="home"),*r["x"],
       (min(hg,30)-min(ag,30))/30,(hp[0]-ap[0])/400,(hp[1]-ap[1])/200,
       min(hg,ag,30)/30,min(max(hg,ag),30)/30,float(r["boxEligible"]),float(r["scheduleEligible"]),float(hp[2] and ap[2])]
    if len(x)!=len(FEATURES) or any(not math.isfinite(v) for v in x):raise ValueError("Invalid feature row")
    return p,x

def mirrored(x):
    if len(x)!=len(FEATURES):raise ValueError("Invalid feature width")
    return [-v if i<SIGNED else v for i,v in enumerate(x)]

def collect(raw,pairs,history,y):
    prior={t:v["rating"] for t,v in history[y-1].items()}
    rows=season_rows(raw[y],pairs[y],prior,True,initial_filter=PriorFilter(history,y,PRIOR))
    by={g.contest_id:g for g in raw[y]}
    if len(rows)!=len(by) or len({r["id"] for r in rows})!=len(rows):raise ValueError("Game identity mismatch")
    counts=Counter();last=None;batch=[];out=[]
    for r in rows:
        if r["day"]!=last:
            for h,a in batch:counts[h]+=1;counts[a]+=1
            batch=[];last=r["day"]
        g=by[r["id"]];h,a,margin,venue=historical_row(g)
        if r["y"]!=int(margin>0) or r["venue"]!=venue:raise ValueError("Outcome identity mismatch")
        p,x=vector(r,counts[h],counts[a],initial_state(history,y,h,PRIOR),initial_state(history,y,a,PRIOR))
        out.append({"season":y,"day":r["day"],"id":r["id"],"venue":venue,"y":r["y"],"p":p,"x":x,
                    "early":min(counts[h],counts[a])<5,"boxEligible":r["boxEligible"]})
        batch.append((h,a))
    return out

def matrix(rows,reverse=False,calibration=False):
    import numpy as np
    a=np.asarray([mirrored(r["x"]) if reverse else r["x"] for r in rows],dtype=float)
    if calibration:a=a[:,[0,2]]
    return a

def estimator(family,cfg):
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import HistGradientBoostingClassifier,RandomForestClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    if family in ("calibration","logistic"):
        return make_pipeline(StandardScaler(),LogisticRegression(C=cfg,max_iter=500,random_state=SEED))
    if family=="boosting":
        return HistGradientBoostingClassifier(max_depth=cfg,max_iter=150,learning_rate=.05,min_samples_leaf=100,l2_regularization=2.,early_stopping=False,random_state=SEED)
    if family=="forest":
        return RandomForestClassifier(n_estimators=160,max_depth=cfg,min_samples_leaf=75,max_features=.7,n_jobs=2,random_state=SEED)
    if family=="neural":
        # No random validation split or holdout early stopping. Fixed epochs
        # and regularization, configuration selected exclusively on 2019.
        return make_pipeline(StandardScaler(),MLPClassifier(hidden_layer_sizes=(cfg,),alpha=.05,max_iter=80,early_stopping=False,batch_size=256,learning_rate_init=.001,random_state=SEED))
    raise ValueError("Unknown model")

def fit_model(rows,family,cfg):
    import numpy as np
    from threadpoolctl import threadpool_limits
    m=estimator(family,cfg)
    x=np.concatenate([matrix(rows,False,family=="calibration"),matrix(rows,True,family=="calibration")])
    y=np.asarray([r["y"] for r in rows]);y=np.concatenate([y,1-y])
    with threadpool_limits(limits=2):m.fit(x,y)
    return m

def predict(m,rows,family):
    import numpy as np
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=2):
        a=m.predict_proba(matrix(rows,False,family=="calibration"))[:,1]
        b=m.predict_proba(matrix(rows,True,family=="calibration"))[:,1]
    p=np.clip((a+1-b)/2,1e-6,1-1e-6)
    if len(p)!=len(rows) or not np.isfinite(p).all():raise ValueError("Invalid predictions")
    return p

def blend(rows,p,w):
    if len(rows)!=len(p) or w not in BLENDS:raise ValueError("Invalid blend")
    return [{**r,"p":float((1-w)*r["p"]+w*v)} for r,v in zip(rows,p)]
def loss(rows,p,w):
    return sum((r["p"]*(1-w)+float(v)*w-r["y"])**2 for r,v in zip(rows,p))/len(rows)
def selection(fit,check):
    trials=[];chosen={}
    for family in FAMILIES:
        options=[]
        for cfg in GRID[family]:
            m=fit_model(fit,family,cfg);p=predict(m,check,family)
            for w in BLENDS:
                b=loss(check,p,w)
                record={"family":family,"config":cfg,"blend":w,"brier":b,"objective":b+.00025*w*w}
                trials.append(record);options.append((record,m))
        rec,m=min(options,key=lambda v:(v[0]["objective"],v[0]["blend"],v[0]["config"]))
        chosen[family]=(rec,m)
    best=min((v[0] for v in chosen.values()),key=lambda x:(x["objective"],x["blend"],FAMILIES.index(x["family"]),x["config"]))
    base=sum((r["p"]-r["y"])**2 for r in check)/len(check)
    selected=best["family"] if best["blend"]>0 and base-best["objective"]>=.0005 else None
    return chosen,selected,trials,base

def subset(rows,other,fn):
    return compare([r for r in rows if fn(r)],[v for r,v in zip(rows,other) if fn(r)])
def evaluate(raw,pairs,coverage):
    import sklearn,numpy,scipy
    years=(*TRAIN,*SELECT,*TEST)
    for y in years:
        if len(raw.get(y,[]))<3000 or max(g.day_num for g in raw[y])<132 or coverage["coverageBySeason"][str(y)]["coverage"]<.90:raise ValueError("Incomplete season")
    history=history_for(raw,(y-1 for y in years))
    data={y:collect(raw,pairs,history,y) for y in years}
    fit=[r for y in TRAIN for r in data[y]];check=[r for y in SELECT for r in data[y]]
    chosen,selected,trials,base=selection(fit,check)
    # Test data not passed to selection/fitting; no refit on holdout.
    test=[r for y in TEST for r in data[y]];results={};preds={}
    for family,(rec,m) in chosen.items():
        p=predict(m,test,family);candidate=blend(test,p,rec["blend"]);preds[family]=candidate
        overall=compare(test,candidate)
        by=[{"season":y,**subset(test,candidate,lambda r:r["season"]==y)} for y in TEST]
        results[family]={"selected":rec,"holdout":overall,"rawHoldout":compare(test,blend(test,p,1.)),
           "bySeason":by,"historicalGate":gate(overall,by),
           "segments":{k:subset(test,candidate,fn) for k,fn in (
               ("neutral",lambda r:r["venue"]=="neutral"),("listedHome",lambda r:r["venue"]=="home"),
               ("early",lambda r:r["early"]),("established",lambda r:not r["early"]),
               ("close",lambda r:max(r["p"],1-r["p"])<.65),("heavyFavorite",lambda r:max(r["p"],1-r["p"])>=.8),
               ("boxEligible",lambda r:r["boxEligible"]),("lowBoxEvidence",lambda r:not r["boxEligible"]))}}
    incremental=None;passed=False
    if selected:
        # Calibration-only is an explicitly selected comparator; nonlinear
        # winner must beat that simple alternative as well as strong control.
        inc=compare(preds["calibration"],preds[selected])
        by=[subset(preds["calibration"],preds[selected],lambda r:r["season"]==y) for y in TEST]
        incremental=inc
        passed=bool(results[selected]["historicalGate"] and (selected=="calibration" or gate(inc,by)))
    return {"trainingGames":len(fit),"selectionGames":len(check),"holdoutGames":len(test),
        "selectionControlBrier":base,"selectionTrials":trials,"selectedFamily":selected,
        "historicalGate":passed,"effectiveResearch":selected if passed else "strongPriorMatchup",
        "selectedVsCalibration":incremental,"models":results,
        "featureNames":list(FEATURES),"versions":{"sklearn":sklearn.__version__,"numpy":numpy.__version__,"scipy":scipy.__version__}}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir);raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes());pairs,coverage=parse_detail(download_detailed(),raw,(*TRAIN,*SELECT,*TEST))
    h=evaluate(raw,pairs,coverage)
    d={"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),"historical":h,
       "trainingSeasons":list(TRAIN),"selectionSeasons":list(SELECT),"holdoutSeasons":list(TEST),
       "source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
       "policy":"Historical-only strong preseason matchup baseline. 28 prior-date features, no team identifiers or target-game boxes, counts batched by date; orientation mirrored for fitting and predictions symmetrized, including signed venue. Calibration-only logistic sees control logit and venue, full logistic/boosted trees/random forest/one-hidden-layer MLP see all features. Fixed seeds, scaling fitted on 2017–18, fixed configurations and blend grid selected on 2019, no holdout refit. Same 2021–25 matched games, Brier/log loss/ECE/accuracy/date-block intervals. Preselected winner must beat strong control and, except calibration itself, calibration-only comparator with gain >=.001, positive lower interval, nonworse log loss, ECE tolerance .005 and four improved seasons. Previously examined holdouts; no prospective validation. No live model transfer, rankings, production or ledger changes."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Nonlinear ML:",json.dumps({"trainingGames":h["trainingGames"],"selectionGames":h["selectionGames"],"holdoutGames":h["holdoutGames"],"selectedFamily":h["selectedFamily"],"historicalGate":h["historicalGate"],"effectiveResearch":h["effectiveResearch"],"selectedVsCalibration":h["selectedVsCalibration"],"models":{k:{j:v[j] for j in ("selected","holdout","rawHoldout","historicalGate")} for k,v in h["models"].items()}}))
if __name__=="__main__":main()
