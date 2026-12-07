"""Versioned, frozen first-pick March model competition. No historical backfill."""
from __future__ import annotations
import argparse,json,math,random
from collections import defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
from .march_strength import metrics
from .march_score_v2 import validate_receipt
from .march_readiness import readiness
from .march_responsive_shadow import LABEL as RESPONSIVE_LABEL,validate_receipt as validate_responsive
from .live_calibration import LABEL as CALIBRATION_LABEL,validate as validate_calibration
from .state_space_v2_shadow import LABEL as SS2_LABEL,HOME_LABEL,validate as validate_ss2
from .matchup_context_shadow import LABEL as CONTEXT_LABEL,CONTROL_LABEL as CONTEXT_CONTROL,validate as validate_context
OPTIMIZED_LABEL="Optimized possession score + carryover"

VERSION="march-forward-shadow-v1"
MODELS={"elo2":"Elo 2.0 verified-prior shadow","efficiency":"Elo 3.0 efficiency only",
        "factors":"Elo 3.0 native Four Factors","carryover":"Elo 3.0 factors + verified prior",
        "score":"Possession score distribution","adaptive":"Adaptive March ensemble"}
LEGACY={"baselineHomeWinProbability":"Original Elo","elo3HomeWinProbability":"Elo 3.0 original shadow",
        "challengerHomeWinProbability":"Online logistic","stateSpaceHomeWinProbability":"State-space",
        "adaptiveStateSpaceHomeWinProbability":"Adaptive state-space",
        "opponentAdjustedHomeWinProbability":"Opponent-adjusted","ensembleHomeWinProbability":"Original ensemble"}

def stamp(v):
    t=datetime.fromisoformat(v.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("Naive source time")
    return t

def valid(p):
    return type(p) in (int,float) and math.isfinite(p) and 0<p<1

def validate_research(item,pred,snap):
    if not isinstance(item,dict) or item.get("modelVersion")!=VERSION:
        raise ValueError("Invalid March shadow version")
    day=pred["scheduledEasternDate"]
    if item.get("ratingRetrievedAtUtc")!=snap["ratingRetrievedAtUtc"] or item.get("cutoffExclusive")!=day:
        raise ValueError("March shadow source mismatch")
    trained=item.get("trainedThroughDate")
    if trained is not None and (not isinstance(trained,str) or trained>=day):
        raise ValueError("March shadow same-date leakage")
    if item.get("automaticPromotion") is not False:
        raise ValueError("March shadow cannot promote")
    for k in ("sourceGames","pairedBoxGames","fourFactorGames","priorTeams"):
        if type(item.get(k)) is not int or item[k]<0:raise ValueError("Invalid source count")
    if not item["fourFactorGames"]<=item["pairedBoxGames"]<=item["sourceGames"]:
        raise ValueError("March source counts disagree")
    p=item.get("probabilities")
    if not isinstance(p,dict) or not p or any(k not in MODELS or not valid(v) for k,v in p.items()):
        raise ValueError("Invalid frozen March probability")
    prior_at=item.get("priorGeneratedAtUtc")
    if item["priorTeams"] and (not prior_at or stamp(prior_at)>stamp(snap["generatedAtUtc"])):
        raise ValueError("March prior timestamp mismatch")
    if not item["priorTeams"] and "carryover" in p:
        raise ValueError("Unverified prior forecast")
    score=item.get("score")
    if (score is None)!=("score" not in p):raise ValueError("Missing score receipt")
    if score:
        for k in ("home","away","margin","total","pace","marginSigma","totalSigma"):
            v=score.get(k)
            if type(v) not in (int,float) or not math.isfinite(v):raise ValueError("Invalid score value")
        if not (0<score["home"]<200 and 0<score["away"]<200 and 30<=score["pace"]<=180
                and score["marginSigma"]>0 and score["totalSigma"]>0
                and abs(score["home"]-score["away"]-score["margin"])<.11
                and abs(score["home"]+score["away"]-score["total"])<.11):
            raise ValueError("Invalid score arithmetic")
    blend=item.get("ensemble")
    if "adaptive" in p:
        if not blend or not isinstance(blend.get("weights"),dict):raise ValueError("Missing ensemble receipt")
        w=blend["weights"]
        if any(type(v) not in (float,int) or not math.isfinite(v) or v<0 for v in w.values()) or abs(sum(w.values())-1)>1e-5 or w.get("production",0)<.6-1e-6:
            raise ValueError("Unapproved ensemble weights")
        for k in w:
            if k!="production" and (k not in p or k=="adaptive"):raise ValueError("Unavailable ensemble expert")
        if abs(sum(v*(pred["homeWinProbability"] if k=="production" else p[k]) for k,v in w.items())-p["adaptive"])>2e-6:
            raise ValueError("Frozen ensemble does not reproduce")
        latest=blend.get("lastSettlementAtUtc")
        if latest and stamp(latest)>=stamp(snap["generatedAtUtc"]):
            raise ValueError("Ensemble used future settlement")

    if item.get("optimizedScore") is not None:
        validate_receipt(item["optimizedScore"],item,pred,snap)
    if item.get("responsiveElo") is not None:
        validate_responsive(item["responsiveElo"],item,pred,snap)
    if item.get("liveCalibration") is not None:
        validate_calibration(item["liveCalibration"],pred,snap)
    if item.get("matchupContext") is not None:
        validate_context(item["matchupContext"],pred,snap,item)
    for field,team in (("stateSpaceV2",False),("teamHomeCourt",True)):
        if item.get(field) is not None:validate_ss2(item[field],pred,snap,item,team)


def read_first(ledger,now=None):
    now=now or datetime.now(timezone.utc)
    first={}
    for path in sorted((ledger/"snapshots").glob("*.json")):
        snap=json.loads(path.read_text())
        created=stamp(snap["generatedAtUtc"])
        if created>now:continue
        for pred in snap["predictions"]:
            eid=str(pred["eventId"])
            key=(created,snap["snapshotId"])
            if eid not in first or key<first[eid][0]:
                first[eid]=(key,snap,pred)
    finals={}
    for path in sorted((ledger/"settlements").glob("*.json")):
        group=json.loads(path.read_text())
        at=stamp(group["generatedAtUtc"])
        if at>now:continue
        for row in group["results"]:
            if row.get("espnFinalVerified") is not True:continue
            k=row["predictionKey"]
            if k in finals and finals[k][1]!=row:raise ValueError("Conflicting independent settlement")
            if k not in finals or at<finals[k][0]:finals[k]=(at,row)
    rows=[]; coverage=defaultdict(int)
    for eid,((created,_),snap,pred) in first.items():
        start=stamp(pred["scheduledStartUtc"])
        if stamp(snap["ratingRetrievedAtUtc"])>created or created+timedelta(minutes=15)>=start:
            raise ValueError("Invalid original capture")
        probabilities={"Production":pred["homeWinProbability"]}
        if not valid(probabilities["Production"]):raise ValueError("Missing production pick")
        for field,label in LEGACY.items():
            if valid(pred.get(field)):probabilities[label]=pred[field]
        item=pred.get("marchResearch")
        if item:
            validate_research(item,pred,snap)
            probabilities.update({MODELS[k]:v for k,v in item["probabilities"].items()})
            if item.get("optimizedScore") is not None:
                probabilities[OPTIMIZED_LABEL]=item["optimizedScore"]["homeWinProbability"]
            if item.get("responsiveElo") is not None:
                probabilities[RESPONSIVE_LABEL]=item["responsiveElo"]["homeWinProbability"]
            if item.get("liveCalibration") is not None:
                probabilities[CALIBRATION_LABEL]=item["liveCalibration"]["homeWinProbability"]
            if item.get("matchupContext") is not None:
                probabilities[CONTEXT_LABEL]=item["matchupContext"]["homeWinProbability"]
                probabilities[CONTEXT_CONTROL]=item["matchupContext"]["controlProbability"]
            for field,label in (("stateSpaceV2",SS2_LABEL),("teamHomeCourt",HOME_LABEL)):
                if item.get(field) is not None:probabilities[label]=item[field]["homeWinProbability"]
        for key in probabilities:coverage[key]+=1
        receipt=finals.get(snap["snapshotId"]+":"+eid)
        if not receipt:continue
        settled,row=receipt
        if settled<start or str(row["eventId"])!=eid or (row["home"],row["away"])!=(pred["home"],pred["away"]):
            raise ValueError("Wrong original settlement")
        h,a=row["homeScore"],row["awayScore"]
        y=int(h>a)
        if min(h,a)<=0 or h==a or y!=row["observedHome"]:raise ValueError("Invalid verified final")
        rows.append({"id":eid,"date":row["actualResultDate"],"at":created,"settled":settled,
                     "home":pred["home"],"away":pred["away"],"scheduledDay":pred["scheduledEasternDate"],"sourceStamp":snap["ratingRetrievedAtUtc"],"neutral":pred.get("neutralSite") is True,
                     "y":y,"h":h,"a":a,"p":probabilities,"research":item})
    return sorted(rows,key=lambda r:(r["date"],r["id"])),dict(coverage),len(first)


def learned_ensemble(rows,day,at,production,experts,neutral):
    """Only matched prior first-pick results known when this forecast is captured."""
    keys=tuple(k for k in ("factors","carryover","score") if k in experts)
    known=[r for r in rows if r["date"]<day and r["settled"]<at and
           all(MODELS[k] in r["p"] for k in keys)]
    local=[r for r in known if r["neutral"]==neutral]
    train=local if len(local)>=100 and len({r["date"] for r in local})>=12 else known
    days=len({r["date"] for r in train})
    weights={"production":1.}
    if keys and len(train)>=100 and days>=12:
        skill={k:1/max(.05,sum((r["p"][MODELS[k]]-r["y"])**2 for r in train)/len(train))**3 for k in keys}
        norm={k:v/sum(skill.values()) for k,v in skill.items()}
        def error(w):
            return sum(((1-w)*r["p"]["Production"]+w*sum(norm[k]*r["p"][MODELS[k]] for k in keys)-r["y"])**2 for r in train)/len(train)
        options=[w for w in (0.,.1,.2,.3,.4) if w==0 or error(0)-error(w)>=.002]
        w=min(options,key=lambda w:error(w)+.001*w*w)
        weights={"production":1-w,**{k:w*v for k,v in norm.items()}}
    return sum(w*(production if k=="production" else experts[k]) for k,w in weights.items()),{
        "weights":weights,"trainingGames":len(train),"trainingDates":days,
        "lastSettlementAtUtc":max((r["settled"].isoformat() for r in train),default=None),
        "regime":"venue" if train is local else "global"}


def _metrics(rows,label):
    return metrics([{"date":r["date"],"y":r["y"],"p":r["p"][label]} for r in rows],"p")

def ci(rows,label,baseline="Production"):
    by=defaultdict(list)
    for r in rows:by[r["date"]].append((r["p"][baseline]-r["y"])**2-(r["p"][label]-r["y"])**2)
    if len(rows)<40 or len(by)<6:return None
    blocks=list(by.values());rng=random.Random(202703)
    draws=[]
    for _ in range(600):
        sampled=[blocks[rng.randrange(len(blocks))] for _ in blocks]
        draws.append(sum(sum(b) for b in sampled)/sum(len(b) for b in sampled))
    draws.sort()
    return [round(draws[15],6),round(draws[584],6)]

def score_metrics(rows):
    scored=[r for r in rows if (r["research"] or {}).get("score")]
    if not scored:return {"games":0,"marginMAE":None,"totalMAE":None,"homeMAE":None,"awayMAE":None,"margin90Coverage":None,"total90Coverage":None}
    errors=[]
    for r in scored:
        s=r["research"]["score"]
        me=abs(s["margin"]-(r["h"]-r["a"]));te=abs(s["total"]-(r["h"]+r["a"]))
        errors.append((me,te,abs(s["home"]-r["h"]),abs(s["away"]-r["a"]),int(me<=1.645*s["marginSigma"]),int(te<=1.645*s["totalSigma"])))
    return {"games":len(scored),**{k:sum(e[i] for e in errors)/len(errors) for i,k in enumerate(("marginMAE","totalMAE","homeMAE","awayMAE","margin90Coverage","total90Coverage"))}}

def context_comparison(rows):
    """Incremental value beyond the EXACT frozen masked control, not just production."""
    cohort=[r for r in rows if CONTEXT_LABEL in r["p"] and CONTEXT_CONTROL in r["p"]]
    def summarize(sample):
        a,b=_metrics(sample,CONTEXT_CONTROL),_metrics(sample,CONTEXT_LABEL)
        return {"pairedGames":len(sample),"pairedDates":len({r["date"] for r in sample}),
            "control":a,"candidate":b,"brierGain":a["brier"]-b["brier"] if sample else None,
            "dateBlock95":ci(sample,CONTEXT_LABEL,CONTEXT_CONTROL)}
    result=summarize(cohort)
    gain=result["brierGain"];interval=result["dateBlock95"]
    a,b=result["control"],result["candidate"]
    gates={"games":len(cohort)>=150,"dates":result["pairedDates"]>=20,
        "incrementalBrier":gain is not None and gain>=.001,
        "incrementalConfidence":bool(interval and interval[0]>0),
        "incrementalLogLoss":bool(cohort and b["logLoss"]<=a["logLoss"]),
        "incrementalCalibration":bool(cohort and b["ece"]<=a["ece"]+.005)}
    result["gates"]=gates;result["incrementalReviewEligible"]=all(gates.values())
    result["segments"]={k:summarize([r for r in cohort if fn(r)]) for k,fn in (
        ("listedHome",lambda r:not r["neutral"]),("neutral",lambda r:r["neutral"]),
        ("closeControl",lambda r:max(r["p"][CONTEXT_CONTROL],1-r["p"][CONTEXT_CONTROL])<.65),
        ("favoriteControl",lambda r:max(r["p"][CONTEXT_CONTROL],1-r["p"][CONTEXT_CONTROL])>=.65))}
    return result

def report(ledger,now=None):
    now=now or datetime.now(timezone.utc)
    rows,coverage,first=read_first(ledger,now)
    comparisons=[]
    labels=[*LEGACY.values(),*MODELS.values(),OPTIMIZED_LABEL,RESPONSIVE_LABEL,CALIBRATION_LABEL,SS2_LABEL,HOME_LABEL,CONTEXT_LABEL,CONTEXT_CONTROL]
    for label in labels:
        paired=[r for r in rows if label in r["p"]]
        a,b=_metrics(paired,"Production"),_metrics(paired,label)
        gain=a["brier"]-b["brier"] if paired else None
        interval=ci(paired,label);days=len({r["date"] for r in paired})
        disagreements=sum((r["p"]["Production"]>.5)!=(r["p"][label]>.5) for r in paired)
        comparisons.append({"model":label,"firstPicks":coverage.get(label,0),"pairedGames":len(paired),"pairedDates":days,
            "production":a,"candidate":b,"brierGain":gain,"dateBlockGain95":interval,"winnerDisagreements":disagreements,
            "reviewEligible":bool(len(paired)>=150 and days>=20 and gain is not None and gain>=.002 and interval and interval[0]>0
               and b["ece"]<=a["ece"]+.01 and b["logLoss"]<=a["logLoss"]),
            "autoPromoted":False})
    collection=readiness(ledger,now,rows,comparisons,{**MODELS,"optimizedScore":OPTIMIZED_LABEL,"responsiveElo":RESPONSIVE_LABEL,"liveCalibration":CALIBRATION_LABEL,"stateSpaceV2":SS2_LABEL,"teamHomeCourt":HOME_LABEL,"matchupContext":CONTEXT_LABEL},validate_research,stamp)
    # A genuine common cohort, not a leaderboard mixing different games.
    common=[r for r in rows if all(MODELS[k] in r["p"] for k in ("efficiency","factors","score"))]
    common_labels=["Production",MODELS["efficiency"],MODELS["factors"],MODELS["score"]]
    per_date=[]
    for day in sorted({r["date"] for r in rows}):
        daily=[r for r in rows if r["date"]==day]
        per_date.append({"date":day,"production":_metrics(daily,"Production"),"models":{
            label:_metrics([r for r in daily if label in r["p"]],label) for label in labels}})
    ablation=[r for r in common if MODELS["factors"] in r["p"] and MODELS["efficiency"] in r["p"]]
    # Include all eligible paired factor/efficiency rows, even without score projections.
    ablation=[r for r in rows if MODELS["factors"] in r["p"] and MODELS["efficiency"] in r["p"]]
    e,f=_metrics(ablation,MODELS["efficiency"]),_metrics(ablation,MODELS["factors"])
    optimized=[r for r in rows if OPTIMIZED_LABEL in r["p"] and MODELS["score"] in r["p"]]
    opt_metrics=_metrics(optimized,OPTIMIZED_LABEL);original_score_metrics=_metrics(optimized,MODELS["score"])
    # Match each control on the exact same originally published events.
    responsive_comparisons=[]
    for baseline in ("Production",LEGACY["elo3HomeWinProbability"],MODELS["carryover"],MODELS["score"],OPTIMIZED_LABEL):
        matched=[r for r in rows if RESPONSIVE_LABEL in r["p"] and baseline in r["p"]]
        a,b=_metrics(matched,baseline),_metrics(matched,RESPONSIVE_LABEL)
        responsive_comparisons.append({"baseline":baseline,"pairedGames":len(matched),"pairedDates":len({r["date"] for r in matched}),"baselineMetrics":a,"candidateMetrics":b,"brierGain":a["brier"]-b["brier"] if matched else None,"dateBlockGain95":ci(matched,RESPONSIVE_LABEL,baseline),"winnerDisagreements":sum((r["p"][baseline]>.5)!=(r["p"][RESPONSIVE_LABEL]>.5) for r in matched)})
    context=context_comparison(rows)
    # Generic readiness against production is necessary, not sufficient.
    # A separate gate proves that the added matchup features themselves earn the improvement.
    for c in comparisons:
        if c["model"]==CONTEXT_LABEL:c["reviewEligible"]=c["reviewEligible"] and context["incrementalReviewEligible"]
        if c["model"]==CONTEXT_CONTROL:c["reviewEligible"]=False  # diagnostic control, not a candidate
    for c in collection["models"]:
        if c["model"]==CONTEXT_LABEL:
            c["gates"]["incrementalControl"]=context["incrementalReviewEligible"]
            if not context["incrementalReviewEligible"]:
                c["manualReviewEligible"]=False
                if c["status"]=="manual-review-eligible":c["status"]="incremental-control-gate-not-met"
    return {"matchupContextComparison":context,"schemaVersion":1,"generatedAtUtc":now.isoformat(),"modelVersion":VERSION,"immutableFirstPicks":first,
        "verifiedFinals":len(rows),"comparisons":comparisons,"collectionReadiness":collection,"responsiveComparisons":responsive_comparisons,"commonCohort":{"games":len(common),"models":{k:_metrics(common,k) for k in common_labels}},
        "fourFactorAblation":{"games":len(ablation),"efficiency":e,"factors":f,"brierGain":e["brier"]-f["brier"] if ablation else None},
        "scores":score_metrics(rows),"optimizedScoreComparison":{"pairedGames":len(optimized),"optimized":opt_metrics,"original":original_score_metrics,"brierGain":original_score_metrics["brier"]-opt_metrics["brier"] if optimized else None},"daily":per_date[-35:],"automaticPromotion":False,
        "policy":"Only original earliest pretipoff snapshot and exact independently verified settlement. Paired rows compare with the production probability on the same games. Common cohort is explicit. Date-block intervals descriptive; no auto promotion."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--boxes",type=Path)
    p.add_argument("--priors",type=Path)
    a=p.parse_args()
    result=report(a.ledger)
    for key,path in (("boxCoverage",a.boxes),("historicalIdentity",a.priors)):
        if path and path.exists():
            raw=json.loads(path.read_text())
            result[key]=({k:raw.get(k) for k in ("acceptedScoreGames","pairedGameBoxes","completeFourFactorGames","nativeFactorAudit","retrievedAtUtc")}
                         if key=="boxCoverage" else {k:raw.get(k) for k in ("verifiedPriorTeams","currentUniqueEspnTeams","seasons","policy","ratingRetrievedAtUtc")})
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("March forward report:",result["verifiedFinals"],"verified first picks;",result["fourFactorAblation"]["games"],"factor ablations")
    print("March collection readiness:",json.dumps(result["collectionReadiness"]))

if __name__=="__main__":main()
