"""Chronological venue-aware state-space development and separate checks."""
from __future__ import annotations
import argparse,json,math,random,hashlib
from pathlib import Path
from collections import defaultdict
from datetime import datetime,timezone
from .download import download_all,COMMIT,FILES
from .history import load_games
from .state_space_v2 import GRID,BASE,replay,VERSION
DEVELOP=(2017,2018,2019)
HOLDOUT=(2021,2022,2023,2024,2025)
WARMUP=(2016,2017,2018,2019,2020,2021,2022,2023,2024,2025)

def metrics(rows):
    if not rows:return {"games":0,"brier":None,"logLoss":None,"accuracy":None,"ece":None}
    n=len(rows);bins=defaultdict(list)
    for r in rows:bins[min(9,int(10*r["p"]))].append(r)
    return {"games":n,"brier":sum((r["p"]-r["y"])**2 for r in rows)/n,
            "logLoss":-sum(math.log(max(1e-15,r["p"] if r["y"] else 1-r["p"])) for r in rows)/n,
            "accuracy":sum(.5 if r["p"]==.5 else int((r["p"]>.5)==bool(r["y"])) for r in rows)/n,
            "ece":sum(abs(sum(r["p"]-r["y"] for r in v)) for v in bins.values())/n}

def compare(a,b):
    if len(a)!=len(b) or any((x["season"],x["day"],x["venue"],x["y"])!=(y["season"],y["day"],y["venue"],y["y"]) for x,y in zip(a,b)):raise ValueError("Unmatched games")
    blocks=defaultdict(list)
    for x,y in zip(a,b):blocks[(x["season"],x["day"])].append((x["p"]-x["y"])**2-(y["p"]-y["y"])**2)
    ci=None
    if len(blocks)>=20:
        groups=[(sum(v),len(v)) for v in blocks.values()];rng=random.Random(20271207)
        vals=[]
        for _ in range(600):
            picks=[groups[rng.randrange(len(groups))] for _ in groups];vals.append(sum(x for x,n in picks)/sum(n for x,n in picks))
        vals.sort();ci=[vals[15],vals[584]]
    x,y=metrics(a),metrics(b)
    return {"baseline":x,"candidate":y,"gain":x["brier"]-y["brier"] if a else None,"dateBlock95":ci}

def evaluate(raw):
    # Prior uses only a complete preceding season's venue-aware skill
    # estimates on stable source team IDs. Current live prior scale differs.
    priors={}
    for year in WARMUP:
        if len(raw[year])<3000 or not (120<=max(g.day_num for g in raw[year])<=132 if year==2020 else max(g.day_num for g in raw[year])==132):raise ValueError("Incomplete historical score season")
        _,priors[year]=replay(raw[year],BASE)
    def get(y,c,masked=False,legacy=False):
        return replay(raw[y],c,priors[y-1],masked,legacy)[0]
    def combined(years,c,masked=False,legacy=False):
        return [r for y in years for r in get(y,c,masked,legacy)]
    dev=[]
    # Selection objective includes both known and fully masked training
    # venue regimes; never optimize on held-out seasons.
    for c in GRID:
        full=metrics(combined(DEVELOP,c));masked=metrics(combined(DEVELOP,c,True))
        dev.append({"config":list(c),"known":full,"masked":masked,"objective":(full["brier"]+masked["brier"])/2})
    winner=min(dev,key=lambda r:(r["objective"],r["config"]))
    c=tuple(winner["config"])
    def result(years):
        legacy=combined(years,BASE,False,True)
        fixed=combined(years,BASE)
        full=combined(years,c)
        masked=combined(years,c,True)
        masked_control=combined(years,BASE,True)
        def venue(rows,v):return [r for r in rows if r["venue"]==v]
        return {"legacyProxy":compare(legacy,full),"known":compare(fixed,full),"masked":compare(masked_control,masked),
                "knownNeutral":compare(venue(fixed,"neutral"),venue(full,"neutral")),
                "maskedNeutral":compare(venue(masked_control,"neutral"),venue(masked,"neutral")),
                "knownHome":compare(venue(fixed,"home"),venue(full,"home")),
                "maskedHome":compare(venue(masked_control,"home"),venue(masked,"home")),
                "priorBoth":sum(r["priorBoth"] for r in full)}
    hold=result(HOLDOUT)
    by=[{"season":y,**result((y,))} for y in HOLDOUT]
    def passes(k):
        x=hold[k];return x["gain"] is not None and x["gain"]>=.001 and x["dateBlock95"] and x["dateBlock95"][0]>0 and x["candidate"]["logLoss"]<=x["baseline"]["logLoss"] and x["candidate"]["ece"]<=x["baseline"]["ece"]+.01
    gate=bool(all(passes(k) for k in ("known","masked")) and all(hold[k]["gain"]>=0 for k in ("knownNeutral","maskedNeutral")) and sum(x["masked"]["gain"]>0 for x in by)>=4)
    return {"schemaVersion":1,"modelVersion":VERSION,"status":"ready","generatedAtUtc":datetime.now(timezone.utc).isoformat(),
            "developmentSeasons":list(DEVELOP),"holdoutSeasons":list(HOLDOUT),"development":dev,"selectedConfig":list(c),
            "holdout":hold,"bySeason":by,"historicalGate":gate,"automaticPromotion":False,
            "source":{"compactCommit":COMMIT,"regularSha":FILES["MRegularSeasonCompactResults.csv"]},
            "policy":"Historical WLoc is source venue truth, neutral orientation by stable team ID. Prior season only (2020 shortened regular-season data used only for 2021 prior); 2017–19 development and 2021–25 separate checks, previously explored in other research. Fully masked training tests robustness to unknown venue, known target venue remains available. Legacy proxy assumes home advantage on all observations, not exact archived state-space. Prior construction uses historical stable Kaggle IDs and differs from current ESPN prior. No prospective or production promotion."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    download_all(a.data_dir)
    d=evaluate(load_games(a.data_dir/"MRegularSeasonCompactResults.csv"))
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Venue state-space historical:",json.dumps({k:d[k] for k in ("selectedConfig","historicalGate","holdout","bySeason")}))
    print("Venue state-space publication:",json.dumps(d,separators=(",",":")))
if __name__=="__main__":main()
