"""Stage-matched champion analogs with development-only reference library.

Similarity is a descriptive distance, not a win or championship probability.
"""
from __future__ import annotations
import argparse,json,math
from datetime import datetime,timezone
from pathlib import Path
from .championship_contenders import historical,DEVELOP,HOLDOUT
from .championship_tiers import finalists,loss,summarize
from .championship_efficiency import historical_pairs
from .elo_v3_box_historical import download_detailed,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .elo_v2_historical import read_games
from .history import load_games
from .io import read_team_names
from .download import download_all,COMMIT,FILES

VERSION="championship-dna-v1"
KEYS=("powerRankFraction","winPct","margin","offenseRankFraction","defenseRankFraction","netRankFraction")
SCALES=(.10,.15,15.,.15,.15,.15)
BASE_WEIGHTS=((1.,1.,1.),(3.,1.,1.),(1.,1.,3.))
ADV_WEIGHTS=((1.,1.,1.,1.,1.,1.),(3.,1.,1.,1.,1.,1.),(1.,1.,1.,2.,2.,3.),(1.,1.,2.,1.,1.,1.))
def vector(t,n,en,advanced):
    e=t.get("efficiency")
    if advanced and not e:return None
    v=[(t["rank"]-1)/max(1,n-1),t["winPct"],t["margin"]]
    if advanced:v.extend((e[k]-1)/max(1,en-1) for k in ("adjOffenseRank","adjDefenseRank","adjNetRank"))
    return v

def vectors(teams,advanced):
    n=len(teams);en=sum(t.get("efficiency") is not None for t in teams.values())
    return {tid:v for tid,t in teams.items() if (v:=vector(t,n,en,advanced)) is not None}

def distance(a,b,w):
    if len(a)!=len(b) or len(a)!=len(w) or not sum(w)>0:raise ValueError("Incompatible DNA vectors")
    return math.sqrt(sum(k*((x-y)/s)**2 for x,y,s,k in zip(a,b,SCALES,w))/sum(w))

def library(years,advanced):
    refs=[]
    for y in years:
        v=vectors(y["teams"],advanced)
        t=y["championId"]
        if t in v:refs.append({"season":y["season"],"team":y["champion"],"vector":v[t],"rank":y["teams"][t]["rank"]})
    return refs

def neighbors(v,refs,w):
    return sorted(((distance(v,r["vector"],w),r) for r in refs),key=lambda x:(x[0],x[1]["season"]))

def rank_scores(scores):
    result={};last=None
    for i,t in enumerate(sorted(scores,key=lambda t:(round(scores[t],12),str(t))),1):
        value=round(scores[t],12)
        if value!=last:rank=i
        result[t]={"rank":rank,"distance":value};last=value
    return result

def rank_year(y,refs,w,k,advanced,blend):
    # Blend ordinal similarity and original power rank on identical eligible
    # cohort. Smaller is better; no team identity or target outcome used.
    vs=vectors(y["teams"],advanced)
    d={t:sum(x[0] for x in neighbors(v,refs,w)[:k])/min(k,len(refs)) for t,v in vs.items()}
    dr=rank_scores(d);pr=rank_scores({t:y["teams"][t]["rank"] for t in vs})
    ranks=rank_scores({t:(1-blend)*pr[t]["rank"]+blend*dr[t]["rank"] for t in vs})
    return {"season":y["season"],"championId":y["championId"],"finalFour":y["finalFour"],"teamCount":len(y["teams"]),"ranks":ranks}

def fit(dev,hold,advanced):
    weights=ADV_WEIGHTS if advanced else BASE_WEIGHTS
    trials=[]
    # Leave one development season out of its own reference library. Holdout
    # seasons are never used to pick weights, k or blend.
    for w in weights:
        for k in (1,3):
            for blend in (0.,.25,.5,.75,1.):
                rows=[rank_year(y,library([z for z in dev if z["season"]!=y["season"]],advanced),w,k,advanced,blend) for y in dev]
                trials.append({"weights":list(w),"neighbors":k,"blend":blend,"loss":loss(rows)})
    best=min(trials,key=lambda x:(x["loss"],x["blend"],x["neighbors"],x["weights"]))
    refs=library(dev,advanced)
    w,k,blend=best["weights"],best["neighbors"],best["blend"]
    held=[rank_year(y,refs,w,k,advanced,blend) for y in hold]
    ctrl=[rank_year(y,refs,w,k,advanced,0.) for y in hold]
    pure=[rank_year(y,refs,w,k,advanced,1.) for y in hold]
    # Report only observed outcome capture and rank loss; no probability.
    return {"selected":best,"developmentGrid":trials,"developmentReferenceCount":len(refs),
            "holdout":summarize(held,[10,25,50]),"rankOnly":summarize(ctrl,[10,25,50]),"pureSimilarity":summarize(pure,[10,25,50])}

def describe(t,v,refs,w):
    result=[]
    for d,r in neighbors(v,refs,w)[:3]:
        differences=[{"metric":key,"current":x,"historical":y,"scaledDifference":(x-y)/s} for key,x,y,s in zip(KEYS,v,r["vector"],SCALES)]
        result.append({"season":r["season"],"team":r["team"],"distance":d,"historicalPowerRank":r["rank"],"differences":differences})
    return result

def build(profile,raw,tournaments,names,detail):
    if profile.get("modelVersion")!="champion-profile-v1" or profile.get("season")!=2027 or profile.get("automaticPromotion") is not False:raise ValueError("Wrong profile")
    if profile["source"]!={"commit":COMMIT,"regularBlob":FILES["MRegularSeasonCompactResults.csv"],"tournamentBlob":FILES["MNCAATourneyCompactResults.csv"]}:raise ValueError("Historical source mismatch")
    pairs,_=historical_pairs(detail,raw,(*DEVELOP,*HOLDOUT))
    ys=historical(raw,tournaments,names,profile["stage"]["elapsedDays"],pairs)
    for year,y in ys.items():
        c,ff=finalists(tournaments[year])
        if c!=y["championId"] or not ff<=set(y["teams"]):raise ValueError("Outcome identity mismatch")
        y["finalFour"]=ff
    dev=[ys[y] for y in DEVELOP];hold=[ys[y] for y in HOLDOUT]
    teams={t["teamId"]:t for t in profile["teams"]}
    if len(teams)!=len(profile["teams"]):raise ValueError("Duplicate teams")
    models={};rows={tid:{"teamId":tid,"team":t["team"],"profileRank":t["rank"]} for tid,t in teams.items()}
    for key,adv in (("base",False),("advanced",True)):
        model=fit(dev,hold,adv);models[key]=model
        refs=library(dev+hold,adv);training=library(dev,adv)
        model["descriptiveReferenceCount"]=len(refs)
        w=model["selected"]["weights"];k=model["selected"]["neighbors"];blend=model["selected"]["blend"]
        vs=vectors(teams,adv)
        dr=rank_scores({tid:sum(d for d,_ in neighbors(v,training,w)[:k])/min(k,len(training)) for tid,v in vs.items()})
        pr=rank_scores({tid:teams[tid]["rank"] for tid in vs})
        combined=rank_scores({tid:(1-blend)*pr[tid]["rank"]+blend*dr[tid]["rank"] for tid in vs})
        for tid,row in rows.items():
            row[key]=None if tid not in vs else {"similarityRank":dr[tid]["rank"],"developmentDistance":dr[tid]["distance"],"combinedRank":combined[tid]["rank"],"analogs":describe(teams[tid],vs[tid],refs,w)}
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"sourceRetrievedAtUtc":profile["stage"]["retrievedAtUtc"],"asOf":profile["stage"]["asOf"],"elapsedDays":profile["stage"]["elapsedDays"],"source":{**profile["source"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
      "developmentSeasons":list(DEVELOP),"holdoutSeasons":list(HOLDOUT),"models":models,"teams":sorted(rows.values(),key=lambda t:t["profileRank"]),
      "generatedAtUtc":datetime.now(timezone.utc).isoformat(),"policy":"Weighted RMS distance on within-cohort rank fractions, win rate and raw margin; scales fixed before testing. Smaller is closer, not a probability. Development leave-one-season-out selects weights, one/three neighbors and rank blend using champion/Final Four percentile loss. Holdouts reference ONLY 2003–12 champions. Current descriptive nearest-three analogs use all covered 2003–25 champions, separately from development-only similarity/combined ranks. 2013 Louisville on-court title later vacated; missing boxes unassessed. Results include D-I teams outside tournament field. No bracket, roster or seed inference; no production change. Only 12 previously explored holdout seasons."}
def main():
    p=argparse.ArgumentParser();p.add_argument("--profile",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir)
    raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    d=build(json.loads(a.profile.read_text()),raw,load_games(a.data_dir/"MNCAATourneyCompactResults.csv"),read_team_names(a.data_dir),download_detailed())
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Championship DNA:",json.dumps({k:{v:m[v] for v in ("selected","holdout","rankOnly","pureSimilarity","descriptiveReferenceCount")} for k,m in d["models"].items()}|{"topTeams":[{"team":t["team"],"advanced":t["advanced"]} for t in d["teams"][:10]]}))
if __name__=="__main__":main()
