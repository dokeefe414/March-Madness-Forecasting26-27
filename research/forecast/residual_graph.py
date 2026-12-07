"""Opponent-linked residual calibration of a frozen pregame model.

Fit only previously observed games within the season. A model's own earlier
pregame probabilities are the offsets, not end-of-season ratings. Historical
research only; no current forecast or archived pick is written.
"""
from __future__ import annotations
import argparse,json,math
from collections import defaultdict
from datetime import datetime,timezone
from itertools import product
from pathlib import Path
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .state_space_v2 import historical_row,BASE,replay
from .state_space_v2_backtest import compare,metrics
from .matchup_context import season_rows,TRAIN,SELECT,TEST,logistic,logit
from .matchup_context_shadow import correction

VERSION="opponent-residual-graph-v1"
# Ridge precision in logit units and elapsed-day half-life. None is no decay.
GRID=tuple(product((2.,6.,12.),(28.,56.,None)))
BLENDS=(0.,.25,.5,.75,1.)
DEVELOP=(*TRAIN,*SELECT)
SWEEPS=8
MAX_BIAS=.85

def clamp(v,lo=-MAX_BIAS,hi=MAX_BIAS):return max(lo,min(hi,v))
def weight(age,half_life):return 1. if half_life is None else 2**(-age/half_life)

def solve(history,day,penalty,half_life,warm=None):
    """Penalized offset logistic paired-comparison graph.

    Maximize sum w*(y*eta-log(1+exp(eta))) - penalty/2*sum b_t^2,
    eta=logit(frozen p)+b_home-b_away.
    Damped deterministic coordinate Newton sweeps; ridge anchors disconnected
    components. The independent approximation drops off-diagonal coupling.
    """
    adjacency=defaultdict(list);grad=defaultdict(float);info=defaultdict(float)
    for d,h,a,p,y in history:
        if d>=day:raise ValueError("Non-prior graph edge")
        w=weight(day-d,half_life);offset=logit(p)
        adjacency[h].append((a,offset,y,w))
        adjacency[a].append((h,-offset,1-y,w))
        e=w*(y-p);v=w*p*(1-p)
        grad[h]+=e;grad[a]-=e;info[h]+=v;info[a]+=v
    # No current-game information; each vertex sees exactly prior edges.
    independent={t:clamp(grad[t]/(penalty+info[t])) for t in adjacency}
    b={t:clamp((warm or {}).get(t,0.)) for t in adjacency}
    for _ in range(SWEEPS):
        change=0.
        for t,edges in sorted(adjacency.items()):
            g=-penalty*b[t];curvature=penalty
            for o,offset,y,w in edges:
                p=logistic(offset+b[t]-b[o])
                g+=w*(y-p);curvature+=w*p*(1-p)
            new=clamp(b[t]+.75*g/curvature)
            change=max(change,abs(new-b[t]));b[t]=new
        if change<1e-6:break
    return independent,b

def predictions(p,h,a,bias,weight_=1.):
    candidate=logistic(logit(p)+bias.get(h,0.)-bias.get(a,0.))
    return (1-weight_)*p+weight_*candidate

def replay_rows(games,pairs,priors):
    contexts={r["id"]:r for r in season_rows(games,pairs,priors,True)}
    groups=defaultdict(list);history=[];counts=defaultdict(int);out=[]
    warms={c:{} for c in GRID}
    for g in games:groups[g.day_num].append(g)
    for day,batch in sorted(groups.items()):
        fits={}
        for cfg in GRID:
            i,b=solve(history,day,*cfg,warms[cfg]);warms[cfg]=b
            fits[cfg]=(i,b)
        updates=[]
        for g in sorted(batch,key=lambda g:g.contest_id):
            h,a,margin,venue=historical_row(g);r=contexts[g.contest_id]
            p=correction(r["p"],r["x"],venue=="neutral")[-1];y=int(margin>0)
            row={"id":g.contest_id,"season":g.season,"day":day,"venue":venue,"y":y,"p":p,
                 "home":h,"away":a,"homeGames":counts[h],"awayGames":counts[a],
                 "boxEligible":r["boxEligible"],"independent":{},"graph":{}}
            for cfg,(i,b) in fits.items():
                # Cold-start corrections withheld when either side has <3
                # observed outcomes. All configurations share exact cohort.
                eligible=min(counts[h],counts[a])>=3
                row["independent"][cfg]=predictions(p,h,a,i) if eligible else p
                row["graph"][cfg]=predictions(p,h,a,b) if eligible else p
            out.append(row);updates.append((day,h,a,p,y))
        # Frozen before any same-day results enter the graph.
        for d,h,a,p,y in updates:counts[h]+=1;counts[a]+=1
        history.extend(updates)
    return out

def model_probability(r,kind,cfg,w):
    if kind=="baseline":return r["p"]
    return (1-w)*r["p"]+w*r[kind][cfg]

def matched(rows,kind,cfg,w,baseline="baseline",base_weight=0.):
    return compare([{**r,"p":model_probability(r,baseline,cfg,base_weight)} for r in rows],
                   [{**r,"p":model_probability(r,kind,cfg,w)} for r in rows])

def select(rows,kind):
    candidates=[]
    for cfg in GRID:
        for w in BLENDS:
            ps=[model_probability(r,kind,cfg,w) for r in rows]
            brier=sum((p-r["y"])**2 for p,r in zip(ps,rows))/len(rows)
            candidates.append({"penalty":cfg[0],"halfLife":cfg[1],"weight":w,"brier":brier,
                               "objective":brier+.00025*w*w})
    best=min(candidates,key=lambda r:(r["objective"],r["weight"],-r["penalty"],r["halfLife"] or 10000))
    return best,candidates

def evaluate(raw,pairs,coverage):
    for year in (2016,*DEVELOP,2020,*TEST):
        g=raw.get(year,[])
        if len(g)<3000 or max(x.day_num for x in g)<(120 if year==2020 else 132):raise ValueError("Incomplete season")
    for y in (*DEVELOP,*TEST):
        if coverage["coverageBySeason"][str(y)]["coverage"]<.90:raise ValueError("Insufficient historical boxes")
    priors={y:replay(raw[y],BASE)[1] for y in (2016,2017,2018,2020,2021,2022,2023,2024)}
    rows={y:replay_rows(raw[y],pairs[y],priors[y-1]) for y in (*DEVELOP,*TEST)}
    dev=[r for y in DEVELOP for r in rows[y]]
    picks={};grids={}
    for k in ("independent","graph"):picks[k],grids[k]=select(dev,k)
    def pred(r,k):
        x=picks[k];return model_probability(r,k,(x["penalty"],x["halfLife"]),x["weight"])
    def summarize(group):
        baseline=[{**r,"p":r["p"]} for r in group]
        a=[{**r,"p":pred(r,"independent")} for r in group]
        b=[{**r,"p":pred(r,"graph")} for r in group]
        return {"games":len(group),"eligible":sum(min(r["homeGames"],r["awayGames"])>=3 for r in group),
                "independentVsContext":compare(baseline,a),"graphVsContext":compare(baseline,b),
                "graphVsIndependent":compare(a,b)}
    test=[r for y in TEST for r in rows[y]]
    overall=summarize(test);by=[{"season":y,**summarize(rows[y])} for y in TEST]
    segments={k:summarize([r for r in test if fn(r)]) for k,fn in (
        ("coldStart",lambda r:min(r["homeGames"],r["awayGames"])<3),
        ("early",lambda r:3<=min(r["homeGames"],r["awayGames"])<10),
        ("established",lambda r:min(r["homeGames"],r["awayGames"])>=10),
        ("neutral",lambda r:r["venue"]=="neutral"),("listedHome",lambda r:r["venue"]=="home"),
        ("close",lambda r:max(r["p"],1-r["p"])<.65),("favorite",lambda r:max(r["p"],1-r["p"])>=.65))}
    gates={}
    for k in ("graph","independent"):
        field=k+"VsContext";x=overall[field]
        gates[k]=bool(picks[k]["weight"]>0 and x["gain"]>=.001 and x["dateBlock95"] and x["dateBlock95"][0]>0
             and x["candidate"]["logLoss"]<=x["baseline"]["logLoss"] and x["candidate"]["ece"]<=x["baseline"]["ece"]+.005
             and sum(r[field]["gain"]>0 for r in by)>=4)
    x=overall["graphVsIndependent"]
    incremental=bool(x["gain"]>=.0005 and x["dateBlock95"] and x["dateBlock95"][0]>0 and x["candidate"]["logLoss"]<=x["baseline"]["logLoss"])
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
            "developmentSeasons":list(DEVELOP),"holdoutSeasons":list(TEST),"selected":picks,"development":grids,
            "holdout":overall,"bySeason":by,"segments":segments,"gates":gates,"graphIncrementalGate":incremental,
            "historicalGate":gates["independent"] or (gates["graph"] and incremental),
            "source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
            "boxCoverage":coverage,"policy":"Historical previously explored seasons; no live first-pick evidence. Frozen masked matchup context is the offset. Each date uses only earlier same-season outcomes and their original replay probabilities. Graph ridge estimates linked team bias; independent Newton approximation controls for simpler residual correction. Zero blend allowed; three-game minimum both teams, caps and shrinkage protect small samples. No player, injury, travel or roster data. Team residuals are associations, not causal identification or proof of permanent skill. No operational model changes."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir)
    raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    pairs,coverage=parse_detail(download_detailed(),raw,(*DEVELOP,*TEST))
    d=evaluate(raw,pairs,coverage)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Residual graph:",json.dumps({k:d[k] for k in ("selected","holdout","gates","graphIncrementalGate","historicalGate")}))
if __name__=="__main__":main()
