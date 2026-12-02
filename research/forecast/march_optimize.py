"""Fit on 2025 only; test one selected configuration on 2026, no 2027 outcomes.

Because 2026 was inspected in earlier research, this is a chronological
development check rather than a never-seen confirmatory test. Only genuine
future first-published forecasts can establish prospective performance.
"""
from __future__ import annotations
import argparse,json
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
from .march_holdouts import historical_records,historical_boxes,fixtures,priors_for,compare
from .march_score_v2 import VERSION,GRID,DEFAULT,TunedScore,config_id,probability,blend_probability
from .elo_v3 import replay,metrics
from .march_strength import replay as prior_replay
from .march_identity import CROSSWALK_URL
from .live import SOURCE_URL,fetch_csv
from .reference import TEAM_URL
from .efficiency import BOX_URL

def inputs(fetch,year,cross):
    records,a=historical_records(fetch(SOURCE_URL.replace("2027",str(year))),
        fetch(TEAM_URL.replace("2027",str(year))),cross,year)
    if not records:raise ValueError("Missing eligible historical identity cohort")
    boxes,b=historical_boxes(fetch(BOX_URL.replace("2027",str(year))),records,year)
    if b["coverage"]<.7:raise ValueError("Insufficient matched boxes")
    return records,boxes,{"identity":a,"boxes":b}

def carry_rows(records,boxes,year,history):
    games,pairs=fixtures(records,year,boxes)
    prior=priors_for(history,year,.55)
    if not prior:raise ValueError("Missing previous complete season")
    return {r["contestId"]:r for r in replay(games,priors=prior,paired_boxes=pairs,stats_variant="fourFactors")["rows"]}

def replay_grid(records,boxes,year,carry,settings):
    # Shared score states for different sigma/blend settings. Freeze the day
    # before any updates; output orientation is lower numeric ESPN ID wins.
    states={(s,m):TunedScore(s,m) for s,m,_,_ in settings}
    by=defaultdict(list)
    for g in records:by[g["date"]].append(g)
    rows=[]
    for day,batch in sorted(by.items()):
        for g in batch:
            h,a=g["home"],g["away"];key=str(g["id"]);c=carry[key]
            direct=int(h)<int(a)
            expected=int((g["homeScore"]>g["awayScore"])==direct)
            if c["y"]!=expected:raise ValueError("Carryover result orientation mismatch")
            results={k:state.predict(h,a,True) for k,state in states.items()}
            if any(p is None for p in results.values()):continue
            row={"season":year,"day":c["day"],"y":c["y"],"carry":c["elo3"],"candidates":{}}
            for config in settings:
                s,m,scale,w=config;p=results[(s,m)]
                # Recompute at the requested scale rather than calibrating
                # on any result of this date.
                if scale!=1.:
                    p=states[(s,m)].predict(h,a,True,scale)
                q=p["scoreProbability"] if direct else 1-p["scoreProbability"]
                candidate=blend_probability(q,c["elo3"],w)
                marginerr=abs(p["margin"]-(g["homeScore"]-g["awayScore"]))
                totalerr=abs(p["total"]-(g["homeScore"]+g["awayScore"]))
                row["candidates"][config_id(config)]={"p":candidate,"marginError":marginerr,"totalError":totalerr,
                    "marginCovered":int(marginerr<=1.645*p["marginSigma"]),
                    "totalCovered":int(totalerr<=1.645*p["totalSigma"])}
            rows.append(row)
        for state in states.values():state.update_day(batch,boxes)
    return rows

def extract(rows,config):
    k=config_id(config)
    return [{"season":r["season"],"day":r["day"],"y":r["y"],"p":r["candidates"][k]["p"],"carry":r["carry"],
             **{f:r["candidates"][k][f] for f in ("marginError","totalError","marginCovered","totalCovered")}}
            for r in rows]

def summarize(rows,config):
    items=extract(rows,config)
    return {"config":list(config),"configId":config_id(config),**metrics(items,"p"),
            **{k:sum(r[k] for r in items)/len(items) if items else None
               for k in ("marginError","totalError","marginCovered","totalCovered")}}

def choose(rows):
    if len(rows)<3000:raise ValueError("Insufficient development season")
    leaderboard=[summarize(rows,c) for c in GRID]
    leaderboard.sort(key=lambda r:(r["brier"],r["logLoss"],r["configId"]))
    return tuple(leaderboard[0]["config"]),leaderboard

def check(rows,selected):
    opt,default=extract(rows,selected),extract(rows,DEFAULT)
    if len(opt)!=len(default):raise ValueError("Score comparison cohort mismatch")
    joint=[{**a,"default":b["p"]} for a,b in zip(opt,default)]
    a,b=summarize(rows,DEFAULT),summarize(rows,selected)
    comp=compare(joint,"p","default")
    # Research release gate, NOT promotion. A slightly worse 2026 model
    # must not be presented as a validated optimization.
    eligible=bool(len(joint)>=3000 and b["brier"]<=a["brier"] and
        b["logLoss"]<=a["logLoss"]+.002 and b["ece"]<=a["ece"]+.01)
    return {"default":a,"selected":b,"carryover":metrics(joint,"carry"),"comparison":comp,
            "prospectiveEligible":eligible}

def build(fetch=fetch_csv):
    cross=fetch(CROSSWALK_URL);history={};audits={}
    warm,_,a=inputs(fetch,2024,cross);audits[2024]=a
    _,history[2024]=prior_replay(warm,{},(24.,40.,350.,12.,0.,0.))
    r,b,a=inputs(fetch,2025,cross);audits[2025]=a
    c=carry_rows(r,b,2025,history)
    development=replay_grid(r,b,2025,c,GRID)
    selected,leaderboard=choose(development)
    _,history[2025]=prior_replay(r,{},(24.,40.,350.,12.,0.,0.))
    r,b,a=inputs(fetch,2026,cross);audits[2026]=a
    c=carry_rows(r,b,2026,history)
    # 2026 only evaluates the selected configuration and locked control.
    check_rows=replay_grid(r,b,2026,c,tuple(dict.fromkeys((selected,DEFAULT))))
    validation=check(check_rows,selected)
    return {"schemaVersion":1,"status":"ready","modelVersion":VERSION,
            "generatedAtUtc":datetime.now(timezone.utc).isoformat(),"selectionSeason":2025,"checkSeason":2026,
            "gridSize":len(GRID),"selectedConfig":list(selected),"configId":config_id(selected),
            "developmentGames":len(development),"developmentTop10":leaderboard[:10],
            "developmentDefault":summarize(development,DEFAULT),"validation":validation,
            "prospectiveEligible":validation["prospectiveEligible"],"automaticPromotion":False,
            "sourceAudit":audits,"policy":"2024 warmup; 2025-only grid selection; 2026 chronological development check previously explored in earlier research. Neutral venue assumption. 2027 untouched. Config must be pinned before first-published validation; not evidence of live improvement."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    report=build()
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("Score optimization:",json.dumps({k:report[k] for k in ("selectedConfig","configId","gridSize","developmentGames","developmentDefault","validation","prospectiveEligible")}))
if __name__=="__main__":main()
