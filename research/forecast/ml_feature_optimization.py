"""Grouped feature ablation and compact gradient-boosting optimization.

All holdout results are research on previously examined seasons. Keep the
frozen skill/matchup prediction in every blend; removing raw inputs does not
remove information already encoded in that prediction.
"""
from __future__ import annotations
import argparse,json,math
from datetime import datetime,timezone
from pathlib import Path
from .nonlinear_ml import FEATURES,SEED,collect,matrix,fit_model,predict,blend,loss,subset
from .matchup_context import TRAIN,SELECT,TEST
from .preseason_priors import history_for
from .adaptive_selection import gate
from .state_space_v2_backtest import compare
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1

VERSION="ml-feature-optimization-v1"
GROUPS={
 "skill":(1,), "additiveBox":tuple(range(3,9)), "boxInteractions":tuple(range(9,15)),
 "momentum":(15,16), "schedule":(17,18,19), "preseason":(21,22,27),
 "experienceEvidence":(20,23,24,25,26),
}
CORE=(0,2)
ALL=tuple(range(len(FEATURES)))
SUBSETS={"all":ALL,"calibrationInputs":CORE,
 "skillAndCalibration":(0,1,2),
 "noInteractions":tuple(i for i in ALL if i not in GROUPS["boxInteractions"]),
 "compact":tuple(i for i in ALL if i not in (*GROUPS["boxInteractions"],*GROUPS["momentum"],*GROUPS["schedule"])),
 "corePlusBox":tuple(sorted((*CORE,*GROUPS["additiveBox"])))}
# Reference is the exact depth-4, 150 iterations, .05, leaf100, ridge2 model.
REFERENCE=(4,150,.05,100,2.)
CONFIGS=(REFERENCE,(2,100,.05,150,5.),(3,100,.05,150,5.),
         (3,200,.03,200,8.),(4,100,.04,200,8.),(2,200,.03,250,10.))
BLENDS=(0.,.25,.5,.75,1.)
REF_BLEND=.75
CAL_BLEND=.5
def kept(group):
    if group not in GROUPS:raise ValueError("Unknown feature group")
    return tuple(i for i in ALL if i not in GROUPS[group])
def validate_indices(ix):
    if tuple(sorted(set(ix)))!=tuple(ix) or not set(CORE)<=set(ix) or not set(ix)<=set(ALL):raise ValueError("Invalid feature selection")
def design(rows,ix,reverse=False):
    validate_indices(ix)
    return matrix(rows,reverse)[:,ix]
def fit_tree(rows,ix,cfg):
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingClassifier
    from threadpoolctl import threadpool_limits
    depth,steps,lr,leaf,ridge=cfg
    x=np.concatenate([design(rows,ix),design(rows,ix,True)])
    y=np.asarray([r["y"] for r in rows]);y=np.concatenate([y,1-y])
    model=HistGradientBoostingClassifier(max_depth=depth,max_iter=steps,learning_rate=lr,
        min_samples_leaf=leaf,l2_regularization=ridge,early_stopping=False,random_state=SEED)
    with threadpool_limits(limits=2):model.fit(x,y)
    return model
def predict_tree(model,rows,ix):
    import numpy as np
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=2):
        a=model.predict_proba(design(rows,ix))[:,1]
        b=model.predict_proba(design(rows,ix,True))[:,1]
    p=np.clip((a+1-b)/2,1e-6,1-1e-6)
    if len(p)!=len(rows) or not np.isfinite(p).all():raise ValueError("Invalid prediction")
    return p
def selection(fit,check,ref_model=None):
    # No test argument: selection cannot inspect the later rows.
    trials=[];best=None
    for name,ix in SUBSETS.items():
        for cfg in CONFIGS:
            m=ref_model if name=="all" and cfg==REFERENCE and ref_model is not None else fit_tree(fit,ix,cfg)
            p=predict_tree(m,check,ix)
            for w in BLENDS:
                b=loss(check,p,w)
                # Mild shrinkage and explicit preference for compact input sets.
                obj=b+.00025*w*w+.0001*(len(ix)-len(CORE))/(len(ALL)-len(CORE))*w
                rec={"subset":name,"features":len(ix),"config":list(cfg),"blend":w,"brier":b,"objective":obj}
                trials.append(rec)
                key=(obj,w,len(ix),cfg,name)
                if best is None or key<best[0]:best=(key,rec,m)
    return best[1],best[2],trials
def paired(a,b):
    if len(a)!=len(b) or any((x["season"],x["id"])!=(y["season"],y["id"]) for x,y in zip(a,b)):raise ValueError("Mismatched contest IDs")
    return compare(a,b)
def with_seasons(a,b):
    return paired(a,b),[{"season":y,**paired([r for r in a if r["season"]==y],[r for r in b if r["season"]==y])} for y in TEST]
def evaluate(raw,pairs,coverage):
    import sklearn
    years=(*TRAIN,*SELECT,*TEST)
    for y in years:
        if len(raw.get(y,[]))<3000 or max(g.day_num for g in raw[y])<132 or coverage["coverageBySeason"][str(y)]["coverage"]<.90:raise ValueError("Incomplete season")
    history=history_for(raw,(y-1 for y in years))
    data={y:collect(raw,pairs,history,y) for y in years}
    fit=[r for y in TRAIN for r in data[y]];check=[r for y in SELECT for r in data[y]]
    ref_model=fit_tree(fit,ALL,REFERENCE)
    reference_check=blend(check,predict_tree(ref_model,check,ALL),REF_BLEND)
    # Pin the previous comparator rather than choose it on holdout.
    cal_model=fit_model(fit,"calibration",10.)
    cal_check=blend(check,predict(cal_model,check,"calibration"),CAL_BLEND)
    chosen,model,trials=selection(fit,check,ref_model)
    test=[r for y in TEST for r in data[y]]
    reference=blend(test,predict_tree(ref_model,test,ALL),REF_BLEND)
    calibration=blend(test,predict(cal_model,test,"calibration"),CAL_BLEND)
    optimized=blend(test,predict_tree(model,test,SUBSETS[chosen["subset"]]),chosen["blend"])
    controls={"strong":test,"calibration":calibration,"originalBoosting":reference}
    comparisons={};gates={}
    for k,rows in controls.items():
        overall,by=with_seasons(rows,optimized)
        comparisons[k]={"overall":overall,"bySeason":by}
        gates[k]=gate(overall,by)
    accepted=bool(chosen["blend"]>0 and all(gates.values()))
    # Refit identical reference config and weight with one group excluded.
    # No feature importance from target-date outcomes enters selection.
    ablations=[]
    for name in GROUPS:
        ix=kept(name);m=fit_tree(fit,ix,REFERENCE)
        c=blend(check,predict_tree(m,check,ix),REF_BLEND)
        h=blend(test,predict_tree(m,test,ix),REF_BLEND)
        dev=paired(reference_check,c);held,by=with_seasons(reference,h)
        ablations.append({"group":name,"removed":[FEATURES[i] for i in GROUPS[name]],
            "selection":dev,"holdout":held,"bySeason":by,
            "selectionRemovalGain":dev["gain"],"holdoutRemovalGain":held["gain"]})
    # Difference is removal gain (positive means dropping helps), not a
    # causal importance ranking. Reference control itself encodes features.
    return {"fitGames":len(fit),"selectionGames":len(check),"holdoutGames":len(test),
        "selected":chosen,"selectionTrials":trials,"selectionControls":{"originalBoosting":paired(check,reference_check),"calibration":paired(check,cal_check)},
        "reference":paired(test,reference),"calibration":paired(test,calibration),
        "comparisons":comparisons,"gates":gates,"historicalGate":accepted,
        "effectiveResearch":"optimizedBoosting" if accepted else "strongPriorMatchup",
        "ablations":ablations,"subsets":{k:[FEATURES[i] for i in v] for k,v in SUBSETS.items()},
        "segments":{k:subset(test,optimized,fn) for k,fn in (
            ("neutral",lambda r:r["venue"]=="neutral"),("listedHome",lambda r:r["venue"]=="home"),
            ("early",lambda r:r["early"]),("established",lambda r:not r["early"]),
            ("close",lambda r:max(r["p"],1-r["p"])<.65),("heavyFavorite",lambda r:max(r["p"],1-r["p"])>=.8),
            ("boxEligible",lambda r:r["boxEligible"]),("lowBoxEvidence",lambda r:not r["boxEligible"]))},
        "versions":{"sklearn":sklearn.__version__}}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir);raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    pairs,coverage=parse_detail(download_detailed(),raw,(*TRAIN,*SELECT,*TEST));h=evaluate(raw,pairs,coverage)
    d={"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),"historical":h,
       "source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
       "policy":"Seven grouped leave-one-out refits of original depth-4 gradient boosting, fixed 75% blend. Positive removal gain means dropping raw inputs improved Brier; negative means their removal hurt. Conditional on other inputs and frozen matchup control, not causal importance, not total importance of statistics already embedded in control. Six feature subsets × six bounded tree configurations × five blend weights, trained 2017–18, selected 2019 with complexity penalty, evaluated 2021–25. Preserve exact original boosting and calibration controls. Require >=.001 Brier gain, positive date-block lower bound, nonworse log loss, ECE tolerance .005, four improved seasons against all three controls. Prior work examined these holdouts and informed architecture selection, so no independent confirmatory or prospective evidence. No production or ledger changes."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("ML feature optimization:",json.dumps({k:h[k] for k in ("fitGames","selectionGames","holdoutGames","selected","reference","calibration","comparisons","gates","historicalGate","effectiveResearch","ablations")}))
if __name__=="__main__":main()
