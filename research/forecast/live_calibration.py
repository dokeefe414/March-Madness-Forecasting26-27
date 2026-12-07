"""Conservative pre-capture calibration of original production probabilities.

A fixed algorithm selects a temperature/venue offset on older independently
settled first picks, then gates it on later known dates. No outcome on the
target date or after capture can enter training. Identity is the fallback.
"""
from __future__ import annotations
import hashlib,json,math
from datetime import datetime
from collections import defaultdict
VERSION="live-calibration-v1"
CONFIG_ID="production-calibration-grid-v1"
LABEL="Production probability calibration"
TEMPS=(.7,.85,1.,1.15,1.3,1.5)
OFFSETS=(-.2,-.1,0.,.1,.2)
MIN_FIT=200
MIN_FIT_DATES=7
MIN_CHECK=80
CHECK_DATES=4

def stamp(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("Missing timezone")
    return t

def transform(p,neutral,temp,offset):
    z=math.log(p/(1-p))/temp+(0. if neutral else offset)
    return 1/(1+math.exp(-max(-35.,min(35.,z))))

def error(rows,temp,offset):
    n=len(rows);b=ll=0.
    for r in rows:
        p=transform(r["p"]["Production"],r["neutral"],temp,offset);y=r["y"]
        b+=(p-y)**2;ll-=math.log(p if y else 1-p)
    return b/n,ll/n

def digest(rows):
    data=[[str(r["id"]),r["date"],r["settled"].isoformat(),r["p"]["Production"],r["neutral"],r["y"]] for r in rows]
    return hashlib.sha256(json.dumps(data,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def choose(rows,day,at):
    known=sorted((r for r in rows if r["date"]<day and r["settled"]<at and r["at"]<at),
                 key=lambda r:(r["date"],str(r["id"])))
    days=sorted({r["date"] for r in known})
    check_days=set(days[-CHECK_DATES:]);fit=[r for r in known if r["date"] not in check_days]
    check=[r for r in known if r["date"] in check_days]
    if len(fit)<MIN_FIT or len(days)-len(check_days)<MIN_FIT_DATES or len(check)<MIN_CHECK or len(check_days)<CHECK_DATES:return None
    # Penalize deviations; fit on old dates only. Venue offsets require
    # sufficient explicitly listed-home rows. Neutral predictions stay symmetric.
    offsets=OFFSETS if sum(not r["neutral"] for r in fit)>=150 else (0.,)
    def criterion(c):
        b,ll=error(fit,*c)
        return b+.001*(c[0]-1)**2+.002*c[1]**2,ll,abs(c[0]-1)+abs(c[1]),c
    candidates=[min(((t,0.) for t in TEMPS),key=criterion),
                min(((t,o) for t in TEMPS for o in offsets),key=criterion)]
    baseline=error(check,1.,0.)
    accepted=[]
    for c in set(candidates):
        b,ll=error(check,*c)
        if baseline[0]-b>=.001 and ll<=baseline[1]:
            accepted.append((b,ll,abs(c[0]-1)+abs(c[1]),c))
    temp,offset=min(accepted)[-1] if accepted else (1.,0.)
    candidate=error(check,temp,offset)
    return {"configId":CONFIG_ID,"temperature":temp,"listedHomeOffset":offset,
            "fitGames":len(fit),"fitDates":len(days)-len(check_days),"checkGames":len(check),"checkDates":len(check_days),
            "fitThrough":max(r["date"] for r in fit),"checkFrom":min(check_days),"checkThrough":max(check_days),
            "lastSettlementAtUtc":max(r["settled"] for r in known).isoformat(),
            "cohortSha256":digest(known),"checkBaselineBrier":baseline[0],"checkBrier":candidate[0],
            "checkBaselineLogLoss":baseline[1],"checkLogLoss":candidate[1],"status":"adjusted" if accepted else "identity"}

def receipt(params,p,neutral,day,source):
    if params is None:return None
    return {"modelVersion":VERSION,**params,"ratingRetrievedAtUtc":source,
            "cutoffExclusive":day,"neutralSite":neutral,"baseProbability":p,
            "homeWinProbability":round(transform(p,neutral,params["temperature"],params["listedHomeOffset"]),7),
            "automaticPromotion":False}

def validate(item,pred,snap):
    if (not isinstance(item,dict) or item.get("modelVersion")!=VERSION or item.get("configId")!=CONFIG_ID
        or item.get("automaticPromotion") is not False or item.get("cutoffExclusive")!=pred["scheduledEasternDate"]
        or item.get("ratingRetrievedAtUtc")!=snap["ratingRetrievedAtUtc"]):raise ValueError("Calibration provenance")
    t,o=item["temperature"],item["listedHomeOffset"]
    if t not in TEMPS or o not in OFFSETS or item["neutralSite"]!=bool(pred.get("neutralSite",False)) or type(item["neutralSite"]) is not bool:raise ValueError("Invalid calibration parameter")
    if not item["fitThrough"]<item["checkFrom"]<=item["checkThrough"]<pred["scheduledEasternDate"] or stamp(item["lastSettlementAtUtc"])>=stamp(snap["generatedAtUtc"]):raise ValueError("Calibration chronology")
    for k,m in (("fitGames",MIN_FIT),("fitDates",MIN_FIT_DATES),("checkGames",MIN_CHECK),("checkDates",CHECK_DATES)):
        if type(item.get(k)) is not int or item[k]<m:raise ValueError("Calibration sample")
    h=item.get("cohortSha256","")
    if len(h)!=64 or any(c not in "0123456789abcdef" for c in h):raise ValueError("Calibration cohort digest")
    for k in ("checkBaselineBrier","checkBrier","checkBaselineLogLoss","checkLogLoss"):
        if type(item[k]) not in (int,float) or not math.isfinite(item[k]) or item[k]<0:raise ValueError("Calibration check score")
    if item["status"]=="adjusted":
        if item["checkBaselineBrier"]-item["checkBrier"]<.001-1e-12 or item["checkLogLoss"]>item["checkBaselineLogLoss"] or (t,o)==(1.,0.):raise ValueError("Calibration gate")
    elif item["status"]!="identity" or (t,o)!=(1.,0.) or item["checkBrier"]!=item["checkBaselineBrier"] or item["checkLogLoss"]!=item["checkBaselineLogLoss"]:raise ValueError("Calibration fallback")
    p=pred["homeWinProbability"]
    q=item["homeWinProbability"]
    if item["baseProbability"]!=p or not 0<q<1 or abs(transform(p,item["neutralSite"],t,o)-q)>1e-7:raise ValueError("Calibration probability arithmetic")
