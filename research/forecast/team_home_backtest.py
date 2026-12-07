"""Tune partial pooling on 2017–19; separate 2021–25 checks."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from datetime import datetime,timezone
from .download import download_all,COMMIT,FILES
from .history import load_games
from .state_space_v2 import replay,BASE
from .state_space_v2_backtest import DEVELOP,HOLDOUT,WARMUP,compare,metrics
from .team_home_court import historical_replay,CONFIG,VERSION,SHRINKAGES

def build(raw):
    priors={}
    for y in WARMUP:
        if len(raw[y])<3000 or not (120<=max(g.day_num for g in raw[y])<=132 if y==2020 else max(g.day_num for g in raw[y])==132):raise ValueError("Incomplete historical season")
        _,priors[y]=replay(raw[y],BASE)
    def run(years,s,masked):
        return [r for y in years for r in historical_replay(raw[y],priors[y-1],s,masked)]
    dev=[]
    for s in SHRINKAGES:
        a,b=metrics(run(DEVELOP,s,False)),metrics(run(DEVELOP,s,True))
        dev.append({"shrinkage":s,"known":a,"masked":b,"objective":(a["brier"]+b["brier"])/2})
    chosen=min(dev,key=lambda x:(x["objective"],x["shrinkage"]))["shrinkage"]
    def evaluate(years):
        out={}
        for label,masked in (("known",False),("masked",True)):
            a,b=run(years,None,masked),run(years,chosen,masked)
            out[label]=compare(a,b)
            for venue in ("home","neutral"):
                out[label+venue.title()]=compare([r for r in a if r["venue"]==venue],[r for r in b if r["venue"]==venue])
        return out
    h=evaluate(HOLDOUT);by=[{"season":y,**evaluate((y,))} for y in HOLDOUT]
    def passes(k):
        x=h[k];return x["gain"]>=.0005 and x["dateBlock95"] and x["dateBlock95"][0]>0 and x["candidate"]["logLoss"]<=x["baseline"]["logLoss"] and x["candidate"]["ece"]<=x["baseline"]["ece"]+.005
    gate=bool(all(passes(k) for k in ("knownHome","maskedHome")) and all(h[k]["gain"]>=0 for k in ("known","masked")) and all(h[k]["gain"]>=-.001 for k in ("knownNeutral","maskedNeutral")) and sum(x["maskedHome"]["gain"]>0 for x in by)>=4)
    return {"schemaVersion":1,"modelVersion":VERSION,"status":"ready","generatedAtUtc":datetime.now(timezone.utc).isoformat(),"automaticPromotion":False,
        "config":list(CONFIG),"developmentSeasons":list(DEVELOP),"holdoutSeasons":list(HOLDOUT),"development":dev,"selectedShrinkage":chosen,"holdout":h,"bySeason":by,"historicalGate":gate,
        "source":{"compactCommit":COMMIT,"regularSha":FILES["MRegularSeasonCompactResults.csv"]},
        "policy":"Exploratory incremental comparison with pinned State-Space 2.0, same previously examined seasons. Prior-day opponent-adjusted residuals, clipped and shrunk toward 75 Elo. Known venue or deterministic approximately half-masked training; target venue known. Effects are listed-home team estimates, not causal arena effects. No promotion."}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    download_all(a.data_dir);d=build(load_games(a.data_dir/"MRegularSeasonCompactResults.csv"))
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Team home court result:",json.dumps({k:d[k] for k in ("selectedShrinkage","historicalGate","holdout","bySeason")}))
    print("Team home court publication:",json.dumps(d,separators=(",",":")))
if __name__=="__main__":main()
