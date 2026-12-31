"""Formal manual promotion review; immutable originals, no production changes."""
from __future__ import annotations
import argparse,json,math
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from .march_forward import read_first,_metrics,ci
from .ledger_time import stamp

VERSION="state-space-promotion-review-v1"
FIXED="State-space"
ADAPTIVE="Adaptive state-space"
BASE="Production"
# Lock the candidate and future test boundary before collecting new captures.
# 2026-12-08 00:00 Eastern; already captured games can never become fresh.
FRESH_START=datetime(2026,12,8,5,tzinfo=timezone.utc)
MIN_GAMES=150
MIN_DATES=20
INCREMENT_START=datetime(2027,1,1,5,tzinfo=timezone.utc)
INCREMENT_END=datetime(2027,3,1,5,tzinfo=timezone.utc)
INCREMENT_CLOSE=datetime(2027,3,8,5,tzinfo=timezone.utc)

def pair(rows,candidate=ADAPTIVE,baseline=BASE):
    cohort=[r for r in rows if candidate in r["p"] and baseline in r["p"]]
    a,b=_metrics(cohort,baseline),_metrics(cohort,candidate)
    return {"games":len(cohort),"dates":len({r["date"] for r in cohort}),
            "baseline":a,"candidate":b,
            "gain":a["brier"]-b["brier"] if cohort else None,
            "interval95":ci(cohort,candidate,baseline),
            "winnerDisagreements":sum((r["p"][baseline]-.5)*(r["p"][candidate]-.5)<0 for r in cohort)}

def sensitivity(rows, baseline=BASE):
    by_date=sorted({r["date"] for r in rows})
    per_day=[{"date":d,**pair([r for r in rows if r["date"]==d], baseline=baseline)} for d in by_date]
    deltas=[(r["p"][baseline]-r["y"])**2-(r["p"][ADAPTIVE]-r["y"])**2 for r in rows]
    n=len(rows);total=sum(deltas)
    date_sums=Counter();date_n=Counter();team_sums=Counter();team_n=Counter()
    for r,d in zip(rows,deltas):
        date_sums[r["date"]]+=d;date_n[r["date"]]+=1
        for team in (r["home"],r["away"]):
            team_sums[team]+=d;team_n[team]+=1
    leave_day=[(total-date_sums[d])/(n-date_n[d]) for d in by_date if n>date_n[d]]
    leave_team=[(total-team_sums[t])/(n-team_n[t]) for t in team_n if n>team_n[t]]
    return {"positiveDates":sum(x["gain"]>0 for x in per_day),"daily":per_day,
            "minimumLeaveOneDateGain":min(leave_day,default=None),
            "minimumLeaveOneTeamGain":min(leave_team,default=None),
            "teams":len(team_n),
            "note":"Leave-one-out sensitivity is descriptive, not an independent-team confidence interval."}

def segments(rows):
    defs=[
        ("Production home favorite",lambda r:r["p"][BASE]>.5),
        ("Production away favorite",lambda r:r["p"][BASE]<.5),
        ("Production tie",lambda r:r["p"][BASE]==.5),
        ("50–60% favorite",lambda r:max(r["p"][BASE],1-r["p"][BASE])<.6),
        ("60–75% favorite",lambda r:.6<=max(r["p"][BASE],1-r["p"][BASE])<.75),
        ("75–100% favorite",lambda r:max(r["p"][BASE],1-r["p"][BASE])>=.75),
        ("Models disagree on winner",lambda r:(r["p"][BASE]-.5)*(r["p"][ADAPTIVE]-.5)<0),
    ]
    return [{"segment":name,**pair([r for r in rows if f(r)])} for name,f in defs]

def gates(p,s):
    a,b=p["baseline"],p["candidate"]
    return {"games":p["games"]>=MIN_GAMES,"dates":p["dates"]>=MIN_DATES,
            "brier":p["gain"] is not None and p["gain"]>=.002,
            "positiveDateBlockInterval":bool(p["interval95"] and p["interval95"][0]>0),
            "logLoss":p["games"]>0 and b["logLoss"]<=a["logLoss"],
            "calibration":p["games"]>0 and b["ece"]<=a["ece"]+.01,
            "leaveOneDate":s["minimumLeaveOneDateGain"] is not None and s["minimumLeaveOneDateGain"]>0,
            "leaveOneTeam":s["minimumLeaveOneTeamGain"] is not None and s["minimumLeaveOneTeamGain"]>0}

def fresh_eligible(r):
    # The original pre-tipoff capture, not just the game/settlement date,
    # must occur after the frozen boundary.
    return r["at"]>=FRESH_START and r["date"]>="2026-12-08"

def incremental_confirmation(eligible, now):
    """Score once after the registered cutoff, using receipts known by that instant."""
    sample = [r for r in eligible if FIXED in r["p"] and r.get("listedHome") is True
              and INCREMENT_START <= r["at"] < INCREMENT_END and "2027-01-01" <= r["date"] < "2027-03-01"
              and r["settled"] <= min(now, INCREMENT_CLOSE)]
    comparison = checks = None
    status = "scheduled" if now < INCREMENT_START else "collecting"
    if now >= INCREMENT_CLOSE:
        comparison = pair(sample, ADAPTIVE, FIXED)
        checks = gates(comparison, sensitivity(sample, FIXED))
        if checks["games"] and checks["dates"]:
            status = "passed" if all(checks.values()) else "did-not-pass"
        else:
            status = "insufficient-evidence"
    return {"status": status, "captureStartUtc": INCREMENT_START.isoformat(),
            "captureEndExclusiveUtc": INCREMENT_END.isoformat(), "settlementDeadlineUtc": INCREMENT_CLOSE.isoformat(),
            "games": len(sample), "dates": len({r["date"] for r in sample}),
            "comparison": comparison, "gates": checks}


def evaluate(rows,coverage,first,now):
    available=[r for r in rows if ADAPTIVE in r["p"]]
    eligible=[r for r in available if not r["neutral"]]
    old=[r for r in eligible if not fresh_eligible(r)]
    fresh=[r for r in eligible if fresh_eligible(r)]
    fresh_common = [r for r in fresh if FIXED in r["p"]]
    historical=pair(old);hs=sensitivity(old);hg=gates(historical,hs)
    new=pair(fresh);ns=sensitivity(fresh);ng=gates(new,ns)
    common=[r for r in old if FIXED in r["p"]]
    fixed=pair(common,FIXED);adaptive=pair(common)
    adaptation=pair(common,ADAPTIVE,FIXED)
    days=sorted({r["date"] for r in old});split=set(days[:len(days)//2])
    phases=[{"period":"earlier half",**pair([r for r in old if r["date"] in split])},
            {"period":"later half",**pair([r for r in old if r["date"] not in split])}]
    return {"schemaVersion":1,"modelVersion":VERSION,"generatedAtUtc":now.isoformat(),
            "candidate":ADAPTIVE,"scope":"listed-home-only","freshCaptureStartUtc":FRESH_START.isoformat(),
            "verifiedFinals":len(rows),"immutableFirstPicks":first,"candidateFirstPicks":coverage.get(ADAPTIVE,0),
            "availability":{"listedHomeVerified":sum(not r["neutral"] for r in rows),"listedHomeMatched":len(eligible),
                           "neutralVerified":sum(r["neutral"] for r in rows),"neutralMatched":sum(r["neutral"] for r in available)},
            "historicalReview":{"comparison":historical,"gates":hg,"allPassed":all(hg.values()),"sensitivity":hs,
                                "segments":segments(old),"chronologicalHalves":phases,
                                "fixedControl":fixed,"adaptiveSameCohort":adaptive,"adaptiveVsFixed":adaptation},
            "incrementalConfirmation":incremental_confirmation(eligible, now),
            "freshConfirmation":{"fixedControl":pair(fresh_common, FIXED),
                                "adaptiveSameCohort":pair(fresh_common), "adaptiveVsFixed":pair(fresh_common, ADAPTIVE, FIXED),
                                "comparison":new,"gates":ng,"allPassed":all(ng.values()),"sensitivity":ns,
                                "remainingGames":max(0,MIN_GAMES-new["games"]),"remainingDates":max(0,MIN_DATES-new["dates"])},
            "manualReviewEligible":all(hg.values()) and all(ng.values()),"automaticPromotion":False,
            "policy":"Historical review uses previously inspected archived first picks; candidate chosen after observing this cohort. Fresh confirmation is predeclared and includes only original captures on/after December 8 Eastern, listed-home games with frozen adaptive predictions and independent finals. Neutral games are excluded; missing forecasts are not backfilled. Date blocks do not eliminate all dependence. Fixed state-space is a matched control; improvement over production does not establish adaptive-specific benefit. No live selector change; manual review only."}

def report(ledger,now=None):
    now=now or datetime.now(timezone.utc)
    rows,coverage,first=read_first(ledger,now)
    return evaluate(rows,coverage,first,now)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"));p.add_argument("--out",type=Path,required=True);p.add_argument("--as-of",type=stamp,help="Inclusive archive cutoff with timezone");a=p.parse_args()
    d=report(a.ledger,a.as_of);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    h=d["historicalReview"]
    print("State-space promotion review:",json.dumps({"historical":h["comparison"],"gates":h["gates"],"availability":d["availability"],
        "fixedControl":h["fixedControl"],"adaptiveVsFixed":h["adaptiveVsFixed"],"segments":h["segments"],"halves":h["chronologicalHalves"],
        "sensitivity":{k:v for k,v in h["sensitivity"].items() if k!="daily"},"fresh":d["freshConfirmation"]["comparison"],"manualReviewEligible":d["manualReviewEligible"]}))
if __name__=="__main__":main()
