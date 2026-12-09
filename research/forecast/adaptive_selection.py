"""Historical conditional convex portfolio; no changes to operational picks."""
from __future__ import annotations
import argparse,json,math
from collections import defaultdict,Counter
from datetime import datetime,timezone
from itertools import product
from pathlib import Path
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .state_space_v2 import historical_row
from .state_space_v2_backtest import compare
from .matchup_context import TRAIN,SELECT,TEST,season_rows
from .matchup_context_shadow import correction
from .preseason_priors import history_for,PriorFilter
from .march_forward import read_first,_metrics,ci,MODELS,CONTEXT_LABEL,SS2_LABEL,RESPONSIVE_LABEL,OPTIMIZED_LABEL

VERSION="adaptive-model-selection-v1"
NAMES=("Original skill","Original matchup","Strong prior skill","Strong prior matchup")
PRIOR=(1,1.15,320.,True)
ANCHOR=(0.,0.,0.,1.)
GRID=tuple(tuple(x/4 for x in c) for c in product(range(5),repeat=4) if sum(c)==4)
SHRINK=(0.,.25,.5,1.)
FAMILIES=("venue","confidence","experience","disagreement","momentum","venueConfidence","experienceConfidence")
MIN_FIT=200
MIN_CHECK=100
def mix(p,w):
    if len(p)!=4 or len(w)!=4 or any(not math.isfinite(v) or not 0<v<1 for v in p) or any(v<0 for v in w) or not math.isclose(sum(w),1.,abs_tol=1e-9):raise ValueError("Invalid portfolio")
    return sum(x*y for x,y in zip(p,w))
def regime(r,f):
    p=r["models"][3]
    venue="neutral" if r["venue"]=="neutral" else "listedHome"
    conf="close" if max(p,1-p)<.65 else "favorite" if max(p,1-p)<.80 else "heavyFavorite"
    exp="early" if min(r["homeGames"],r["awayGames"])<5 else "developing" if min(r["homeGames"],r["awayGames"])<12 else "established"
    if f=="venue":return venue
    if f=="confidence":return conf
    if f=="experience":return exp
    if f=="disagreement":return "high" if max(r["models"])-min(r["models"])>=.08 else "low"
    if f=="momentum":return "largeGap" if abs(r["momentumGap"])>=.5 else "smallGap"
    if f=="venueConfidence":return venue+"/"+conf
    if f=="experienceConfidence":return exp+"/"+conf
    raise ValueError("Unknown regime")
def brier(rows,w):
    return sum((mix(r["models"],w)-r["y"])**2 for r in rows)/len(rows)
def weights(rows,anchor):
    return min(GRID,key=lambda w:(brier(rows,w)+.0005*sum((a-b)**2 for a,b in zip(w,anchor)),sum((a-b)**2 for a,b in zip(w,anchor)),w))
def groups(rows,f):
    out=defaultdict(list)
    for r in rows:out[regime(r,f)].append(r)
    return out
def shrink(a,b,s):return tuple((1-s)*x+s*y for x,y in zip(a,b))
def train(fit,check):
    # Common fixed control fit on 2017–18; 2019 chooses one routing family.
    # Local weights never optimized on later held-out results.
    fixed=weights(fit,ANCHOR)
    trials=[];rules={}
    for f in FAMILIES:
        local={}
        a,b=groups(fit,f),groups(check,f)
        for k,rs in a.items():
            cs=b.get(k,[])
            if len(rs)<MIN_FIT or len(cs)<MIN_CHECK:continue
            raw=weights(rs,fixed)
            options=[(brier(cs,shrink(fixed,raw,s))+.0005*s*s,s) for s in SHRINK]
            _,s=min(options)
            w=shrink(fixed,raw,s)
            # Guard against unstable regime estimates; exact fixed fallback.
            if brier(cs,fixed)-brier(cs,w)<.0005:s=0.;w=fixed
            local[k]={"weights":list(w),"shrinkage":s,"fitGames":len(rs),"checkGames":len(cs),"checkGain":brier(cs,fixed)-brier(cs,w)}
        rules[f]=local
        loss=sum((mix(r["models"],local.get(regime(r,f),{}).get("weights",fixed))-r["y"])**2 for r in check)/len(check)
        active=sum(x["shrinkage"]>0 for x in local.values())
        trials.append({"family":f,"brier":loss,"activeRegimes":active,"objective":loss+.00015*active})
    baseline=brier(check,fixed)
    best=min(trials,key=lambda x:(x["objective"],x["activeRegimes"],x["family"]))
    family=best["family"] if baseline-best["objective"]>=.0005 else None
    return {"fixedWeights":list(fixed),"family":family,"rules":rules[family] if family else {},"selectionFixedBrier":baseline,"selectionTrials":trials}
def selected_weights(r,model):
    f=model["family"]
    return model["rules"].get(regime(r,f),{}).get("weights",model["fixedWeights"]) if f else model["fixedWeights"]
def collect(raw,pairs,history,y):
    prior={t:v["rating"] for t,v in history[y-1].items()}
    a=season_rows(raw[y],pairs[y],prior,True)
    b=season_rows(raw[y],pairs[y],prior,True,initial_filter=PriorFilter(history,y,PRIOR))
    if len(a)!=len(b) or any(x["id"]!=z["id"] or x["y"]!=z["y"] for x,z in zip(a,b)):raise ValueError("Unmatched source")
    by={g.contest_id:g for g in raw[y]};counts=Counter();out=[];batch=[];last=None
    for x,z in zip(a,b):
        if x["day"]!=last:
            for h,l in batch:counts[h]+=1;counts[l]+=1
            batch=[];last=x["day"]
        h,l,_,v=historical_row(by[x["id"]]);batch.append((h,l))
        ps=[x["p"],correction(x["p"],x["x"],v=="neutral")[-1],z["p"],correction(z["p"],z["x"],v=="neutral")[-1]]
        out.append({"season":y,"day":x["day"],"venue":v,"id":x["id"],"y":x["y"],"models":ps,"homeGames":counts[h],"awayGames":counts[l],"momentumGap":z["x"][12]})
    return out
def summary(rows,model):
    a=[{**r,"p":r["models"][3]} for r in rows]
    b=[{**r,"p":mix(r["models"],model["fixedWeights"])} for r in rows]
    c=[{**r,"p":mix(r["models"],selected_weights(r,model))} for r in rows]
    return {"games":len(rows),"routedGames":sum(tuple(selected_weights(r,model))!=tuple(model["fixedWeights"]) for r in rows),
        "fixedVsStrong":compare(a,b),"adaptiveVsStrong":compare(a,c),"adaptiveVsFixed":compare(b,c)}
def gate(x,by):
    g=x["gain"];a,b=x["baseline"],x["candidate"]
    return bool(g is not None and g>=.001 and x["dateBlock95"] and x["dateBlock95"][0]>0 and b["logLoss"]<=a["logLoss"] and b["ece"]<=a["ece"]+.005 and sum(v["gain"]>0 for v in by)>=4)
def evaluate(raw,pairs,coverage):
    years=(*TRAIN,*SELECT,*TEST)
    for y in years:
        if len(raw.get(y,[]))<3000 or max(g.day_num for g in raw[y])<132 or coverage["coverageBySeason"][str(y)]["coverage"]<.90:raise ValueError("Incomplete season")
    history=history_for(raw,(y-1 for y in years))
    data={y:collect(raw,pairs,history,y) for y in years}
    fit=[r for y in TRAIN for r in data[y]];check=[r for y in SELECT for r in data[y]]
    model=train(fit,check);test=[r for y in TEST for r in data[y]]
    overall=summary(test,model);by=[{"season":y,**summary(data[y],model)} for y in TEST]
    fixed=gate(overall["fixedVsStrong"],[v["fixedVsStrong"] for v in by])
    adaptive=bool(model["family"] and gate(overall["adaptiveVsFixed"],[v["adaptiveVsFixed"] for v in by]) and gate(overall["adaptiveVsStrong"],[v["adaptiveVsStrong"] for v in by]))
    return {"model":model,"holdout":overall,"bySeason":by,"fixedGate":fixed,"adaptiveGate":adaptive,
        "effectiveResearch":"adaptive" if adaptive else "fixed" if fixed else "strongPriorMatchup",
        "fitGames":len(fit),"selectionGames":len(check),
        "segments":{f:{k:summary(rs,model) for k,rs in groups(test,f).items()} for f in FAMILIES},
        "componentComparisons":{name:compare([{**r,"p":r["models"][3]} for r in test],[{**r,"p":r["models"][i]} for r in test]) for i,name in enumerate(NAMES)}}
def archived(ledger,now):
    # Different live model families are audited separately. No transfer of
    # historical weights onto incompatible live receipts.
    rows,_,first=read_first(ledger,now)
    labels=("Production",MODELS["carryover"],OPTIMIZED_LABEL,RESPONSIVE_LABEL,SS2_LABEL,CONTEXT_LABEL)
    coverage={k:{"games":sum(k in r["p"] for r in rows),"dates":len({r["date"] for r in rows if k in r["p"]})} for k in labels}
    common=[r for r in rows if all(k in r["p"] for k in labels)]
    return {"firstPicks":first,"verifiedFinals":len(rows),"coverage":coverage,"allModelCommonGames":len(common),
        "allModelCommonDates":len({r["date"] for r in common}),"allModelCommonMetrics":{k:_metrics(common,k) for k in labels},
        "policy":"Frozen source-verified first picks only; live model versions differ from historical portfolio. Common cohort is intersection, no missing probability filled and no weights fitted."}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"));a=p.parse_args()
    download_all(a.data_dir);raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes());pairs,coverage=parse_detail(download_detailed(),raw,(*TRAIN,*SELECT,*TEST))
    h=evaluate(raw,pairs,coverage);now=datetime.now(timezone.utc)
    d={"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":now.isoformat(),"components":list(NAMES),
        "historical":h,"prospectiveCoverage":archived(a.ledger,now),"source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
        "policy":"Four correlated historical skill/context variants, not every production model. Strong preseason configuration frozen from earlier research. Fit convex quarter-step weights on 2017–18, select one routing family and shrink local weights on 2019 with minimum 200 fit/100 selection games; unsupported regimes use fixed weights. Selectively tested prior-date confidence, venue, experience, model disagreement and existing residual momentum gap, not the failed sustained-regime detector. 2021–25 previously examined holdout; compare same games to strongest prior matchup and fixed ensemble. Gate >=.001 Brier gain, positive day-block interval, nonworse log loss, ECE tolerance .005 and four of five seasons improved. No live weight transfer: versions and coverage differ. No original pick, ranking or production changes."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Adaptive selection:",json.dumps({"historical":{k:h[k] for k in ("model","holdout","fixedGate","adaptiveGate","effectiveResearch","fitGames","selectionGames","bySeason")},"prospectiveCoverage":d["prospectiveCoverage"]}))
if __name__=="__main__":main()
