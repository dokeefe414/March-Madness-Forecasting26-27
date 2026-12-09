"""Explainable rule checks and retrospective stage-matched weekly replay.

Earlier snapshots are reconstructed from the current source, never claimed to
have been published or known at that date. No forecast archive writes.
"""
from __future__ import annotations
from datetime import date,timedelta

METRICS=(
 ("rank","Power rank","maxRank","rank","max"),
 ("winPct","D-I winning percentage","minWinPct","percent","min"),
 ("margin","Average scoring margin","minMargin","points","min"),
 ("adjOffenseRank","Adjusted offensive efficiency","adjOffenseRank","rank","max"),
 ("adjDefenseRank","Adjusted defensive efficiency","adjDefenseRank","rank","max"),
 ("adjNetRank","Adjusted net efficiency","adjNetRank","rank","max"),
 ("scheduleNetRank","Schedule strength proxy","scheduleNetRank","rank","max"),
)
MODES=("historical","development","advancedHistorical","advancedDevelopment")
def checklist(team,rule,eff_rule=None):
    checks=[]
    for i,(key,label,rkey,unit,direction) in enumerate(METRICS):
        if i>=3 and eff_rule is None:continue
        threshold=(rule if i<3 else eff_rule).get(rkey)
        if threshold is None:continue  # no active requirement, not a free pass
        value=(team if i<3 else (team.get("efficiency") or {})).get(key)
        gap=None if value is None else (threshold-value if direction=="max" else value-threshold)
        status="unassessed" if gap is None else "pass" if gap>=-1e-12 else "fail"
        checks.append({"key":key,"label":label,"unit":unit,"direction":direction,"value":value,"threshold":threshold,"gap":gap,"status":status})
    counts={k:sum(x["status"]==k for x in checks) for k in ("pass","fail","unassessed")}
    # Match the screen: absent efficiency is unassessed, even if base fails.
    state="unassessed" if counts["unassessed"] else "outside" if counts["fail"] else "matches"
    return {"status":state,"passed":counts["pass"],"failed":counts["fail"],"unassessed":counts["unassessed"],"total":len(checks),"checks":checks}
def add_checklists(teams,historical,development,efficiency):
    ready=bool(efficiency and efficiency.get("status")=="ready")
    for t in teams:
        c={"historical":checklist(t,historical),"development":checklist(t,development)}
        if ready:
            c["advancedHistorical"]=checklist(t,historical,efficiency["historicalRule"])
            c["advancedDevelopment"]=checklist(t,development,efficiency["developmentRule"])
        t["checklists"]=c

def compact(report):
    stage=report["stage"];eff=report.get("efficiency")
    teams={}
    for t in report["teams"]:
        teams[t["teamId"]]={"rank":t["rank"],"games":t["games"],"wins":t["wins"],"losses":t["losses"],
          "winPct":t["winPct"],"margin":t["margin"],"checks":{mode:{k:v[k] for k in ("status","passed","failed","unassessed","total")}|
          {"metrics":{m["key"]:{"value":m["value"],"status":m["status"]} for m in v["checks"]}} for mode,v in t["checklists"].items()}}
    return {"date":stage["asOf"],"elapsedDays":stage["elapsedDays"],"eligibleTeams":stage["eligibleTeams"],
      "historicalRule":report["historicalRule"],"developmentRule":report["developmentRule"],
      "advancedHistoricalRule":eff.get("historicalRule") if eff else None,"advancedDevelopmentRule":eff.get("developmentRule") if eff else None,
      "counts":{mode:sum(t["checks"].get(mode,{}).get("status")=="matches" for t in teams.values()) if any(mode in t["checks"] for t in teams.values()) else None for mode in MODES},
      "teams":teams}
def prefix_inputs(ratings,source,boxes,cutoff):
    games=[g for g in source["games"] if g["date"]<=cutoff]
    if not games:return None
    end=max(g["date"] for g in games)
    prefix_ratings={**ratings,"lastGameDate":end,"regularSeasonGames":len(games)}
    prefix_source={**source,"games":games}
    prefix_boxes=None if boxes is None else {**boxes,"acceptedScoreGames":len(games),"games":[b for b in boxes["games"] if b["date"]<=end]}
    return prefix_ratings,prefix_source,prefix_boxes
def reconstruct_timeline(raw,tournaments,names,ratings,source,boxes,pairs,coverage,latest,current,historical,evaluate_stage,min_stage):
    start=date.fromisoformat(latest["stage"]["firstDiGameDate"]);end=date.fromisoformat(latest["stage"]["asOf"])
    span=(end-start).days
    # Weekly checkpoints (day 21,28,35...) plus current day. No fabricated
    # intervening days, no season-end or latest thresholds applied backwards.
    days=list(range(min_stage,span,7))[-18:]
    checkpoints=[];omitted=[];seen=set()
    for offset in days:
        target=(start+timedelta(days=offset)).isoformat()
        inputs=prefix_inputs(ratings,source,boxes,target)
        if not inputs:omitted.append({"date":target,"reason":"No scored source games"});continue
        ts,stage=current(*inputs)
        if stage["asOf"] in seen or stage["asOf"]==latest["stage"]["asOf"]:continue
        if stage["elapsedDays"]<min_stage:
            omitted.append({"date":target,"reason":"Too few elapsed days"});continue
        try:
            ys=historical(raw,tournaments,names,stage["elapsedDays"],pairs)
        except ValueError as exc:
            # Historical champion may have fewer than four games that early.
            # Retain the reason rather than claim all champions represented.
            omitted.append({"date":target,"reason":str(exc)});continue
        report=evaluate_stage(ts,stage,ys,coverage,pairs is not None)
        checkpoints.append(compact(report));seen.add(stage["asOf"])
    checkpoints.append(compact(latest))
    return {"schemaVersion":1,"mode":"retrospective-weekly-stage-replay","sourceRetrievedAtUtc":ratings["retrievedAtUtc"],
      "checkpoints":checkpoints,"omitted":omitted,
      "policy":"Weekly checkpoints reconstructed from the current accepted score/box source and current verified D-I identity list. At each date, recompute power, record, efficiency and historical thresholds using only games through that stage. No current-season future results enter the earlier calculations, but later data corrections or membership knowledge may affect reconstruction. These are not immutable contemporaneously published contender snapshots. Changes may be caused by team performance OR moving historical thresholds; missing evidence is not failure."}
