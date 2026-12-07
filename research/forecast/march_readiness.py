"""Read-only prospective cohort accounting, including later-only captures.

Never substitute a later prediction for an event's earliest frozen pick.
Use the verified original settlement rows supplied by march_forward; a
listed past start alone is not evidence of a completed game.
"""
from collections import Counter,defaultdict
from datetime import datetime,timedelta
import json
import math

def readiness(ledger,now,rows,comparisons,labels,validate,parse_time):
    records=defaultdict(list)
    for path in sorted((ledger/"snapshots").glob("*.json")):
        snap=json.loads(path.read_text())
        created=parse_time(snap["generatedAtUtc"])
        if created>now:continue
        for pred in snap["predictions"]:
            eid=str(pred["eventId"])
            start=parse_time(pred["scheduledStartUtc"])
            if parse_time(snap["ratingRetrievedAtUtc"])>created or created+timedelta(minutes=15)>=start:
                raise ValueError("Invalid capture in readiness audit")
            item=pred.get("marchResearch")
            available={}
            if item is not None:
                validate(item,pred,snap)
                available={labels[k]:None for k in item["probabilities"]}
                for field in ("optimizedScore","responsiveElo","liveCalibration","stateSpaceV2","teamHomeCourt","matchupContext"):
                    if item.get(field):
                        available[labels[field]]=item[field]["configId"]
            records[eid].append((created,snap["snapshotId"],start,pred["scheduledEasternDate"],available))
    settled={r["id"]:r for r in rows}
    results=[]
    for c in comparisons:
        label=c["model"]
        if label not in labels.values():continue
        firsts=[];later_only=[];repeat=0;recent=0;first_config=Counter();paired_config=Counter()
        for eid,events in records.items():
            ordered=sorted(events,key=lambda e:(e[0],e[1]))
            first=ordered[0];available=[e for e in ordered if label in e[4]]
            repeat+=max(0,len(available)-(1 if label in first[4] else 0))
            recent+=sum(1 for e in available if e[0]>=now-timedelta(hours=24))
            if not available:continue
            if label not in first[4]:
                later_only.append(eid);continue
            firsts.append((eid,first))
            config=first[4][label]
            if config:first_config[config]+=1
            if eid in settled and label in settled[eid]["p"] and config:
                paired_config[config]+=1
        counts=Counter();days=set();verified_days=set()
        for eid,(created,_,start,day,_) in firsts:
            days.add(day)
            if eid in settled and label in settled[eid]["p"]:
                counts["verified"]+=1;verified_days.add(settled[eid]["date"])
            elif start>now:counts["upcoming"]+=1
            elif start+timedelta(hours=5)>now:counts["recentStart"]+=1
            elif start+timedelta(hours=48)>now:counts["awaitingVerification"]+=1
            else:counts["delayedVerification"]+=1
        if len(firsts)!=c["firstPicks"] or counts["verified"]!=c["pairedGames"] or len(verified_days)!=c["pairedDates"]:
            raise ValueError("Readiness disagrees with first-pick performance cohort")
        gain=c.get("brierGain");interval=c.get("dateBlockGain95")
        prod,model=c["production"],c["candidate"]
        has_pairs=counts["verified"]>0
        gates={
            "games":counts["verified"]>=150,
            "dates":len(verified_days)>=20,
            "brier":gain is not None and gain>=.002,
            "confidence":bool(interval and interval[0]>0),
            "calibration":has_pairs and model["ece"]<=prod["ece"]+.01,
            "logLoss":has_pairs and model["logLoss"]<=prod["logLoss"],
            "singleConfig":len(first_config)<=1,
        }
        eligible=all(gates.values())
        # Multiple optimized configs must not produce pooled promotion evidence.
        if not gates["singleConfig"]:c["reviewEligible"]=False
        if not firsts:status="no-eligible-first-picks"
        elif not counts["verified"]:status="awaiting-independent-finals"
        elif not gates["games"] or not gates["dates"]:status="collecting-sample"
        elif eligible:status="manual-review-eligible"
        else:status="performance-or-provenance-gate-not-met"
        results.append({"model":label,"status":status,"firstPicks":len(firsts),
            "firstPickDates":len(days),"verified":counts["verified"],
            "verifiedDates":len(verified_days),"upcoming":counts["upcoming"],
            "recentStart":counts["recentStart"],"awaitingVerification":counts["awaitingVerification"],
            "delayedVerification":counts["delayedVerification"],"laterOnlyEvents":len(later_only),
            "nonFirstCaptureRows":repeat,"captureRowsLast24h":recent,
            "firstCaptureUtc":min((t[1][0].isoformat() for t in firsts),default=None),
            "latestCaptureUtc":max((t[1][0].isoformat() for t in firsts),default=None),
            "remainingGames":max(0,150-counts["verified"]),"remainingDates":max(0,20-len(verified_days)),
            "firstPickConfigs":dict(first_config),"verifiedConfigs":dict(paired_config),
            "gates":gates,"manualReviewEligible":eligible,"autoPromoted":False})
    return {"schemaVersion":1,"generatedAtUtc":now.isoformat(),"models":results,
        "policy":"Only the earliest pretipoff capture is eligible. Later-only events and repeated rows are excluded from first-pick scores. Past start is not a final. Unverified results remain unresolved. Mixed optimized configuration fingerprints cannot pass manual review."}
