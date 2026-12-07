"""Source-matched current state-space preview; not archived forecasts."""
from __future__ import annotations
import argparse,json,math
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from .state_space_v2 import live_fit,GRID,VERSION
from .state_space_v2_backtest import DEVELOP,HOLDOUT
from .march_forward import read_first,stamp
from .download import COMMIT,FILES

def build(ratings,games,prior,report,rows,now):
    source=ratings.get("retrievedAtUtc")
    if (ratings.get("season")!=2027 or ratings.get("mode")!="current" or not source
        or games.get("season")!=2027 or games.get("retrievedAtUtc")!=source or stamp(source)>now
        or len(games["games"])!=ratings["regularSeasonGames"]):raise ValueError("Source mismatch")
    if (report.get("modelVersion")!=VERSION or report.get("historicalGate") is not True
        or report.get("automaticPromotion") is not False or report.get("developmentSeasons")!=list(DEVELOP)
        or report.get("holdoutSeasons")!=list(HOLDOUT) or tuple(report["selectedConfig"]) not in GRID
        or report.get("source")!={"compactCommit":COMMIT,"regularSha":FILES["MRegularSeasonCompactResults.csv"]}):
        raise ValueError("Historical configuration gate not met")
    cfg=tuple(report["selectedConfig"])
    names={t["name"]:t for t in ratings["teams"]}
    if len(names)!=len(ratings["teams"]) or len({t["teamId"] for t in names.values()})!=len(names):raise ValueError("Ambiguous team identities")
    records=games["games"]
    if len({str(g["id"]) for g in records})!=len(records) or max(g["date"] for g in records)!=ratings["lastGameDate"] or any(g["home"] not in names or g["away"] not in names or g["home"]==g["away"] for g in records):raise ValueError("Game coverage mismatch")
    priors={}
    if cfg[3]:
        if (prior.get("season")!=2027 or prior.get("ratingRetrievedAtUtc")!=source or stamp(prior["generatedAtUtc"])>now):
            raise ValueError("Current prior source mismatch")
        counts=Counter(str(t.get("espnSourceTeamId") or "") for t in names.values())
        for name,p in prior["priors"].items():
            t=names.get(name,{})
            ident=str(t.get("espnSourceTeamId") or "")
            if ident.isdecimal() and counts[ident]==1 and ident==p["espnTeamId"] and 1412<=p["rating"]<=1588:
                # Existing crosswalk prior has already been shrunk by .55.
                priors[name]=1500+(p["rating"]-1500)/.55
        if len(priors)<300:raise ValueError("Insufficient verified prior coverage")
    day=now.astimezone(ZoneInfo("America/New_York")).date().isoformat()
    model,counts,through=live_fit(records,priors,rows,day,now,cfg)
    if not through or through>=day:raise ValueError("No prior-date games")
    out=[]
    for name,t in names.items():
        if name not in model.states:continue
        s=model.states[name]
        out.append({"teamId":t["teamId"],"name":name,"mean":s.mean,"sd":math.sqrt(s.variance),"games":s.games,"priorVerified":name in priors})
    return {"schemaVersion":1,"modelVersion":VERSION,"status":"ready","season":2027,"automaticPromotion":False,
        "ratingRetrievedAtUtc":source,"lastGameDate":ratings["lastGameDate"],"generatedAtUtc":now.isoformat(),
        "cutoffExclusive":day,"trainedThroughDate":through,"sourceGames":sum(counts.values()),"venueCounts":counts,
        "priorTeams":len(priors),"config":list(cfg),"teams":sorted(out,key=lambda t:(-t["mean"],t["name"])),
        "policy":"Current source-matched research snapshot, not archived pretipoff forecasts. Training venue matches prior independently settled score/date/team receipts, using frozen ESPN scheduled designation; unknown remains unknown with extra observation noise. Historical prior scale differs from current verified ESPN prior construction. No production changes."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("ratings","games","prior","report","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"));a=p.parse_args()
    now=datetime.now(timezone.utc)
    d=build(*(json.loads(x.read_text()) for x in (a.ratings,a.games,a.prior,a.report)),read_first(a.ledger,now)[0],now)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Venue state-space current:",json.dumps({k:d[k] for k in ("config","sourceGames","venueCounts","priorTeams","trainedThroughDate")}))
if __name__=="__main__":main()
