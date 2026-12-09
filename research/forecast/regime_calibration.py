"""Read-only rolling-origin calibration challenger against existing V1.

Monotone piecewise logit slope, shrinkage by venue, and recency weighting.
No archived prediction changes; no target-date or later settlement training.
"""
from __future__ import annotations
import argparse,json,math
from datetime import datetime,date,timezone
from pathlib import Path
from itertools import product
from collections import Counter
from .live_calibration import choose as choose_v1,transform as transform_v1,digest,MIN_FIT,MIN_FIT_DATES,MIN_CHECK,CHECK_DATES
from .march_forward import read_first,_metrics,ci
from .calibration_audit import segments

VERSION="regime-calibration-v1"
KNOT=math.log(.65/.35)
SLOPES=(.8,1.,1.25,1.5,1.8,2.)
VENUE=(0.,.15,.3,-.15,-.3)
RECENCY=(0,14,28)
IDENTITY=(1.,1.,0.,0.,0)
BASE="Production"
V1="Temperature V1"
V2="Regime V2"
RAW="Ungated regime candidate"

def transform(p,neutral,c):
    low,high,venue_slope,offset,_=c
    z=math.log(p/(1-p));a=abs(z)
    # Continuous monotone in base probability; neutral symmetric.
    v=math.copysign(low*min(a,KNOT)+high*max(0.,a-KNOT),z)
    if not neutral:v+=venue_slope*z+offset
    return 1/(1+math.exp(-max(-35.,min(35.,v))))

def grid(fit):
    # Local venue terms require sufficient support, including both favorites.
    home=[r for r in fit if not r["neutral"]]
    neutral=[r for r in fit if r["neutral"]]
    venue=VENUE if len(home)>=150 and len(neutral)>=60 and min(sum(r["p"][BASE]>.5 for r in home),sum(r["p"][BASE]<.5 for r in home))>=40 else (0.,)
    offsets=(-.15,0.,.15) if len(home)>=150 else (0.,)
    return [(a,b,v,o,h) for a,b,v,o,h in product(SLOPES,SLOPES,venue,offsets,RECENCY) if abs(a-b)<=.75 and min(a+v,b+v)>0]

def scores(rows,probs,weights=None):
    w=weights or [1.]*len(rows);n=sum(w)
    return sum(a*(p-r["y"])**2 for a,p,r in zip(w,probs,rows))/n,-sum(a*math.log(p if r["y"] else 1-p) for a,p,r in zip(w,probs,rows))/n

def choose(rows,day,at):
    known=sorted((r for r in rows if r["date"]<day and r["settled"]<at and r["at"]<at),key=lambda r:(r["date"],str(r["id"])))
    days=sorted({r["date"] for r in known});check_days=set(days[-CHECK_DATES:])
    fit=[r for r in known if r["date"] not in check_days];check=[r for r in known if r["date"] in check_days]
    if len(fit)<MIN_FIT or len(days)-len(check_days)<MIN_FIT_DATES or len(check)<MIN_CHECK or len(check_days)<CHECK_DATES:return None
    v1=choose_v1(known,day,at)
    if v1 is None:raise ValueError("V1 cohort mismatch")
    latest=date.fromisoformat(max(r["date"] for r in fit))
    weights={h:[1. if h==0 else 2**(-((latest-date.fromisoformat(r["date"])).days)/h) for r in fit] for h in RECENCY}
    def predictions(rs,c):return [transform(r["p"][BASE],r["neutral"],c) for r in rs]
    def criterion(c):
        a,b,v,o,h=c
        x,ll=scores(fit,predictions(fit,c),weights[h])
        # Score on same fit cohort unweighted; recency is a candidate
        # training preference, not a different evaluation population.
        unweighted,_=scores(fit,predictions(fit,c))
        penalty=.0004*((a-1)**2+(b-1)**2)+.001*(a-b)**2+.003*(v*v+o*o)
        return .5*(x+unweighted)+penalty,ll,c
    candidates=grid(fit)
    # Choose candidate exclusively on fit. V1 check is already used to
    # choose its fallback; beating it here is a conservative nested gate.
    c=min(candidates,key=criterion)
    old=scores(check,[transform_v1(r["p"][BASE],r["neutral"],v1["temperature"],v1["listedHomeOffset"]) for r in check])
    new=scores(check,predictions(check,c))
    gate=old[0]-new[0]>=.001 and new[1]<=old[1]
    return {"config":list(c),"adjusted":gate,"v1":v1,"fitGames":len(fit),"checkGames":len(check),
       "fitThrough":max(r["date"] for r in fit),"checkFrom":min(check_days),"checkThrough":max(check_days),
       "lastSettlementAtUtc":max(r["settled"] for r in known).isoformat(),"cohortSha256":digest(known),
       "checkV1Brier":old[0],"checkV2Brier":new[0],"checkV1LogLoss":old[1],"checkV2LogLoss":new[1]}

def pair(rows,baseline,candidate):
    a,b=_metrics(rows,baseline),_metrics(rows,candidate)
    return {"games":len(rows),"dates":len({r["date"] for r in rows}),"baseline":a,"candidate":b,
       "gain":a["brier"]-b["brier"] if rows else None,"dateBlock95":ci(rows,candidate,baseline)}

def replay(rows):
    cache={};out=[]
    for r in rows:
        day=r["scheduledDay"];at=r["at"];key=(day,at)
        if key not in cache:cache[key]=choose(rows,day,at)
        a=cache[key]
        if a is None:continue
        p=r["p"][BASE];old=transform_v1(p,r["neutral"],a["v1"]["temperature"],a["v1"]["listedHomeOffset"])
        new=transform(p,r["neutral"],a["config"])
        out.append({**r,"p":{**r["p"],V1:old,V2:new if a["adjusted"] else old,RAW:new},"calibration":a})
    return out

def build(rows,first,now):
    out=replay(rows);v=pair(out,V1,V2);b=pair(out,BASE,V1);q=pair(out,BASE,V2);u=pair(out,V1,RAW)
    g=v["gain"];i=v["dateBlock95"];a,c=v["baseline"],v["candidate"]
    gate=bool(v["games"]>=150 and v["dates"]>=20 and g is not None and g>=.001 and i and i[0]>0 and c["logLoss"]<=a["logLoss"] and c["ece"]<=a["ece"]+.005)
    groups={"neutral":lambda r:r["neutral"],"listedHome":lambda r:not r["neutral"],
        "close":lambda r:max(r["p"][BASE],1-r["p"][BASE])<.65,
        "favorite":lambda r:max(r["p"][BASE],1-r["p"][BASE])>=.65}
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":now.isoformat(),"firstPicks":first,"verifiedFinals":len(rows),
       "eligibleGames":len(out),"adjustedGames":sum(r["calibration"]["adjusted"] for r in out),
       "v1VsProduction":b,"v2VsProduction":q,"v2VsV1":v,"ungatedVsV1":u,"replayReviewGate":gate,
       "segments":{k:pair([r for r in out if fn(r)],V1,V2) for k,fn in groups.items()},
       "reliability":{"production":segments(out,BASE),"v1":segments(out,V1),"v2":segments(out,V2)},
       "daily":[{"date":d,"adjusted":sum(r["calibration"]["adjusted"] for r in rs),**pair(rs,V1,V2)} for d in sorted({r["date"] for r in out}) for rs in [[r for r in out if r["date"]==d]]],
       "configCounts":[{"config":list(k),"games":v} for k,v in Counter(tuple(r["calibration"]["config"]) for r in out).most_common()],
       "policy":"Retrospective rolling-origin replay on immutable original first picks. Strict earlier actual game date, capture and independent settlement before original capture. Fit >=200 games/7 dates, separate latest four known dates >=80 games. Monotone continuous logit slopes below/above 65% favorite confidence, limited listed-home slope/offset, recency-weighted fitting options. Candidate selected on older fit only; check must improve V1 Brier by .001 and log loss nonworse, otherwise exact V1 fallback. Compare all models on same outer replay cohort; 20 dates and positive interval required for research review, not promotion. Opponent quality not included: original ratingInputs absent on some frozen picks; never reconstruct from future ratings. No prospective V2 receipts or production changes."}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    now=datetime.now(timezone.utc);rows,_,first=read_first(a.ledger,now);d=build(rows,first,now)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Regime calibration:",json.dumps({k:d[k] for k in ("verifiedFinals","eligibleGames","adjustedGames","v1VsProduction","v2VsProduction","v2VsV1","ungatedVsV1","replayReviewGate","segments","configCounts")}))
if __name__=="__main__":main()
