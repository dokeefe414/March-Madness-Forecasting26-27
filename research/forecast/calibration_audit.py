"""Read-only as-of replay and systematic probability error audit."""
from __future__ import annotations
import argparse,json
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
from .live_calibration import choose,receipt,LABEL
from .march_forward import read_first,_metrics,ci

def segments(rows,label="Production"):
    groups=defaultdict(list)
    for r in rows:
        if label not in r["p"]:continue
        p=r["p"][label];confidence=max(p,1-p)
        venue="neutral" if r["neutral"] else "listed-home"
        bucket="50–60%" if confidence<.6 else "60–75%" if confidence<.75 else "75–90%" if confidence<.9 else "90–100%"
        for key in (venue,"confidence "+bucket,venue+" / "+bucket):groups[key].append(r)
    out=[]
    for key,v in sorted(groups.items()):
        m=_metrics(v,label)
        out.append({"segment":key,**m,"dates":len({r["date"] for r in v}),
            "meanHomeProbability":sum(r["p"][label] for r in v)/len(v),"observedHomeRate":sum(r["y"] for r in v)/len(v),
            "meanFavoriteConfidence":sum(max(r["p"][label],1-r["p"][label]) for r in v)/len(v),
            "observedFavoriteWinRate":sum(.5 if r["p"][label]==.5 else int((r["p"][label]>.5)==bool(r["y"])) for r in v)/len(v)})
    return out

def report(ledger,now=None):
    now=now or datetime.now(timezone.utc)
    rows,coverage,first=read_first(ledger,now)
    replay=[];cache={};adjusted=0;verified_receipts=0
    for r in rows:
        day=r["scheduledDay"];key=(day,r["at"])
        if key not in cache:cache[key]=choose(rows,day,r["at"])
        params=cache[key]
        actual=(r["research"] or {}).get("liveCalibration")
        if params is None:
            if actual:raise ValueError("Frozen calibration without known cohort")
            continue
        reconstructed=receipt(params,r["p"]["Production"],r["neutral"],day,r["sourceStamp"])
        if actual:
            if actual!=reconstructed:raise ValueError("Frozen calibration does not match independent as-of replay")
            verified_receipts+=1
        adjusted+=params["status"]=="adjusted"
        replay.append({**r,"p":{**r["p"],"Calibration replay":reconstructed["homeWinProbability"]},"params":params})
    a,b=_metrics(replay,"Production"),_metrics(replay,"Calibration replay")
    matched=[r for r in rows if LABEL in r["p"]]
    pairs=[]
    for label in sorted(coverage):
        if label=="Production":continue
        cohort=[r for r in rows if label in r["p"]]
        x,y=_metrics(cohort,"Production"),_metrics(cohort,label)
        pairs.append({"model":label,"games":len(cohort),"dates":len({r["date"] for r in cohort}),
                      "baseline":x,"candidate":y,"gain":x["brier"]-y["brier"] if cohort else None,"dateBlockGain95":ci(cohort,label)})
    return {"schemaVersion":1,"modelVersion":"live-calibration-audit-v1","generatedAtUtc":now.isoformat(),"automaticPromotion":False,
        "firstPicks":first,"verifiedFinals":len(rows),"production":_metrics(rows,"Production"),"segments":segments(rows),
        "replay":{"eligibleGames":len(replay),"dates":len({r["date"] for r in replay}),"adjustedGames":adjusted,
                  "baseline":a,"candidate":b,"gain":a["brier"]-b["brier"] if replay else None,"dateBlockGain95":ci(replay,"Calibration replay"),
                  "segments":segments(replay,"Calibration replay"),"daily":[{"date":d,"games":len(v),"adjusted":sum(r["params"]["status"]=="adjusted" for r in v),
                     "baseline":_metrics(v,"Production"),"candidate":_metrics(v,"Calibration replay")} for d in sorted({r["date"] for r in replay}) for v in [[r for r in replay if r["date"]==d]]]},
        "prospective":{"firstPicks":coverage.get(LABEL,0),"verified":len(matched),"reproducedReceipts":verified_receipts,"baseline":_metrics(matched,"Production"),"candidate":_metrics(matched,LABEL)},
        "pairedModels":pairs,"policy":"Replay is retrospective on frozen original predictions, not newly archived prospective evidence. Training requires earlier game dates and settlement before original capture; older fit dates and latest four known validation dates are disjoint. Candidate gate uses Brier and log loss; identity fallback. Venue is source listed-home vs neutral, not verified arena advantage. No promotion; prospective first picks are separately counted."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=report(a.ledger);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Calibration audit:",json.dumps({"verifiedFinals":d["verifiedFinals"],"production":d["production"],"replay":{k:v for k,v in d["replay"].items() if k not in ("daily","segments")},"prospective":d["prospective"],"segments":[x for x in d["segments"] if " / " not in x["segment"]],"pairedModels":[{"model":x["model"],"games":x["games"],"dates":x["dates"],"gain":x["gain"]} for x in d["pairedModels"]]}))
if __name__=="__main__":main()
