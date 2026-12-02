"""Test responsive Elo against neutral and verified-prior Elo 3.0 controls.

2025 selects a fixed configuration; 2026 checks it chronologically.
These are retrospective development seasons, already explored elsewhere.
Current rankings are a labeled comparison, not a production replacement.
"""
from __future__ import annotations
import argparse,json,math
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from .elo_v3 import replay,metrics
from .elo_v3_shadow import Elo3Pregame
from .march_holdouts import historical_records,historical_boxes,fixtures,priors_for,compare
from .march_strength import replay as prior_replay
from .march_identity import CROSSWALK_URL
from .live import SOURCE_URL,fetch_csv
from .reference import TEAM_URL
from .efficiency import BOX_URL

GRID=tuple((k,m,cap,prior) for k in (24.,36.,48.) for m in (.2,.5)
           for cap in (48.,72.) for prior in (.55,)) # fixed verified-prior weight
VERSION="elo3-responsive-v1"
DISPLAY_CONFIG=(24.,.5,72.,.55)

def cohort(records,boxes,year,history,configs):
    games,pairs=fixtures(records,year,boxes)
    priors=priors_for(history,year,.55)
    if not priors:raise ValueError("Prior season unavailable")
    reports={"neutral":replay(games,paired_boxes=pairs),
             "priorAware":replay(games,priors=priors,paired_boxes=pairs)}
    for cfg in configs:
        reports[str(cfg)]=replay(games,priors=priors_for(history,year,cfg[3]),paired_boxes=pairs,response=cfg[:3])
    by={k:{r["contestId"]:r for r in v["rows"]} for k,v in reports.items()}
    rows=[]
    for key,r in by["neutral"].items():
        item={"season":year,"day":r["day"],"y":r["y"]}
        for k,idx in by.items():
            v=idx[key]
            if v["day"]!=r["day"] or v["y"]!=r["y"]:raise ValueError("Mismatched cohort")
            item[k]=v["elo3"]
        rows.append(item)
    return rows

def result(rows,config):
    return {"config":list(config),**metrics(rows,str(config))}

def build(fetch=fetch_csv):
    history={};data={};proof={}
    cross=fetch(CROSSWALK_URL)
    for year in (2024,2025,2026):
        records,a=historical_records(fetch(SOURCE_URL.replace("2027",str(year))),
                                     fetch(TEAM_URL.replace("2027",str(year))),cross,year)
        if not records:raise ValueError("Incomplete historical identities")
        boxes,b=historical_boxes(fetch(BOX_URL.replace("2027",str(year))),records,year)
        if b["coverage"]<.70:raise ValueError("Incomplete historical native boxes")
        proof[str(year)]={"identity":a,"boxes":b}
        data[year]=(records,boxes)
    _,history[2024]=prior_replay(data[2024][0],{},(24.,40.,350.,12.,0.,0.))
    dev=cohort(*data[2025],2025,history,GRID)
    ranking=sorted((result(dev,c) for c in GRID),key=lambda x:(x["brier"],x["logLoss"],x["config"]))
    cfg=tuple(ranking[0]["config"])
    _,history[2025]=prior_replay(data[2025][0],{},(24.,40.,350.,12.,0.,0.))
    check=cohort(*data[2026],2026,history,(cfg,))
    p=compare(check,str(cfg),"priorAware");n=compare(check,str(cfg),"neutral")
    a,b=p["baselineMetrics"],p["candidateMetrics"]
    # Require improvement over BOTH controls, not just a weak neutral prior.
    eligible=bool(len(check)>=3500 and p["brierGain"]>=.001 and n["brierGain"]>=.002
                  and p["dateBlockGain95"] and p["dateBlockGain95"][0]>0
                  and b["logLoss"]<=a["logLoss"] and b["ece"]<=a["ece"]+.01)
    return {"schemaVersion":1,"modelVersion":VERSION,"status":"ready","generatedAtUtc":datetime.now(timezone.utc).isoformat(),
            "gridSize":len(GRID),"selectionSeason":2025,"checkSeason":2026,"selectedConfig":list(cfg),
            "development":ranking,"developmentGames":len(dev),"checkGames":len(check),"neutralComparison":n,"priorComparison":p,
            "researchEligible":eligible,"automaticPromotion":False,"sourceAudit":proof,
            "policy":"2025 selection, 2026 previously explored chronological check; neutral historical venues. No team-specific tuning. Current rankings are comparison-only, never automatic promotion."}

def current(ratings,games,boxes,priors,original,report):
    core=Elo3Pregame(ratings,games,boxes)
    if (priors.get("ratingRetrievedAtUtc")!=core.stamp or original.get("retrievedAtUtc")!=core.stamp
        or original.get("model")!="elo3" or report.get("modelVersion")!=VERSION):
        raise ValueError("Responsive source mismatch")
    cfg=tuple(report["selectedConfig"])
    if cfg not in GRID:raise ValueError("Unapproved responsive configuration")
    sources={t["name"]:t for t in ratings["teams"]}
    ids=Counter(str(t.get("espnSourceTeamId") or "") for t in sources.values())
    initial={}
    for i,name in core.names.items():
        t=sources[name];entry=priors.get("priors",{}).get(name)
        sid=str(t.get("espnSourceTeamId") or "")
        if entry and sid and ids[sid]==1 and entry["espnTeamId"]==sid:
            v=entry["rating"]
            if type(v) not in (int,float) or not math.isfinite(v) or not 1412<=v<=1588:raise ValueError("Invalid verified prior")
            initial[i]=v
    if len(initial)<300:raise ValueError("Insufficient verified current priors")
    estimate=replay(core.fixtures,priors=initial,paired_boxes=core.pairs,response=cfg[:3])
    prior_only=replay(core.fixtures,priors=initial,paired_boxes=core.pairs)
    original_by={r["teamId"]:r for r in original["teams"]}
    if len(original_by)!=len(sources):raise ValueError("Original team coverage mismatch")
    rows=[]
    for i,name in core.names.items():
        s=sources[name];old=original_by[s["teamId"]]
        if old["name"]!=name:raise ValueError("Original team identity mismatch")
        components=estimate["ratingComponents"][i]
        rows.append({"teamId":s["teamId"],"name":name,"rating":round(components["power"],2),
            "components":components,"originalRank":old["rank"],"originalRating":old["rating"],
            "priorAwareRating":round(prior_only["powerRatings"][i],2),"verifiedPrior":i in initial,
            "wins":s["wins"],"losses":s["losses"],"divisionIConfirmed":s.get("divisionIConfirmed") is True,
            "adjustedNet100":s.get("adjNet100"),"opponentAverageEloAtGame":s.get("opponentAverageEloAtGame")})
    rows.sort(key=lambda r:(-r["rating"],r["name"]))
    for i,r in enumerate(rows,1):r["rank"]=i;r["rankChange"]=r["originalRank"]-i
    if len(rows)!=len(sources):raise ValueError("Incomplete ranking")
    return {"schemaVersion":1,"modelVersion":VERSION,"season":2027,"retrievedAtUtc":core.stamp,
            "lastGameDate":ratings["lastGameDate"],"sourceGames":len(core.fixtures),
            "pairedBoxes":len(core.pairs),"verifiedPriors":len(initial),"teams":rows,
            "historicalResearchEligible":report["researchEligible"] is True and cfg==DISPLAY_CONFIG,"selectedConfig":list(cfg),
            "automaticPromotion":False,"policy":"Historically checked display candidate only, pinned configuration; old Elo 3.0 remains available and production probabilities unchanged. Current source home/away designations are not independent venue truth."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    for name in ("ratings","games","boxes","priors","original","current-out","report"):
        p.add_argument("--"+name,type=Path)
    a=p.parse_args()
    result=json.loads(a.report.read_text()) if a.report else build()
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("Responsive Elo historical:",json.dumps({k:result[k] for k in ("selectedConfig","developmentGames","checkGames","neutralComparison","priorComparison","researchEligible")}))
    if a.current_out:
        if not all((a.ratings,a.games,a.boxes,a.priors,a.original)):raise ValueError("All current source artifacts required")
        cur=current(*[json.loads(x.read_text()) for x in (a.ratings,a.games,a.boxes,a.priors,a.original)],result)
        a.current_out.parent.mkdir(parents=True,exist_ok=True);a.current_out.write_text(json.dumps(cur,indent=2,allow_nan=False)+"\n")
        print("Responsive Elo current:",json.dumps([{k:t[k] for k in ("name","rank","originalRank","rating","originalRating")} for t in cur["teams"] if t["name"] in ("Illinois","Duke","Pittsburgh","Texas St.") or t["rank"]<=5]))
if __name__=="__main__":main()
