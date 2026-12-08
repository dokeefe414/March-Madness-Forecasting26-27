"""Stage-matched categorical championship probability benchmark.

All assessed D-I programs form one outcome space, with one title per season.
Historical actual tournament seeds are intentionally NOT early-season inputs.
"""
from __future__ import annotations
import argparse,json,math,random
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
from .championship_contenders import historical,DEVELOP,HOLDOUT
from .championship_efficiency import historical_pairs
from .championship_path import quantile
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .history import load_games
from .io import read_team_names
from .download import download_all,COMMIT,FILES

VERSION="championship-probability-v1"
FLOORS=(.01,.05,.10)
# Prespecified development grid. Rank scale is expressed as fraction of cohort.
RANK_GRID=tuple(("rank",s,0.,0.,f) for s in (.015,.025,.04,.06,.10,.15) for f in FLOORS)
CHALLENGERS=tuple(("rating",s,a,e,f) for s in (25.,40.,60.,90.,140.) for a,e in ((0.,0.),(.5,0.),(1.,0.),(0.,1.),(.5,.5),(1.,1.)) for f in FLOORS)
UNIFORM=("uniform",1.,0.,0.,1.)
GRID=RANK_GRID+CHALLENGERS
BINS=(0.,.001,.005,.01,.025,.05,.10,.20,.40,1.00000001)
BOOT=250
def qrank(rank,n):return 1.-(rank-1)/max(1,n-1)

def distribution(teams,config):
    kind,scale,result_weight,eff_weight,floor=config
    n=len(teams)
    if n<2 or not scale>0 or not 0<floor<=1:raise ValueError("Invalid probability controls")
    if kind=="uniform":return {t:1/n for t in teams}
    if kind not in ("rank","rating"):raise ValueError("Invalid model family")
    en=sum(t.get("efficiency") is not None for t in teams.values())
    logits={}
    for tid,t in teams.items():
        rank=t["rank"];rating=t["rating"]
        if not 1<=rank<=n or not math.isfinite(rating) or not 0<=t["winPct"]<=1 or not math.isfinite(t["margin"]):raise ValueError("Invalid profile metric")
        x=-(rank-1)/max(1,n-1)/scale if kind=="rank" else (rating-1500)/scale
        # Results and efficiency are bounded, modest log-odds modifiers.
        result=(t["winPct"]+(.5+max(-30.,min(30.,t["margin"]))/60))/2
        e=t.get("efficiency")
        eq=sum(qrank(e[k],en) for k in ("adjOffenseRank","adjDefenseRank","adjNetRank"))/3 if e else qrank(rank,n)
        logits[tid]=x+result_weight*result+eff_weight*eq
    peak=max(logits.values());w={t:math.exp(v-peak) for t,v in logits.items()};total=sum(w.values())
    out={t:(1-floor)*v/total+floor/n for t,v in w.items()}
    if not math.isclose(sum(out.values()),1.,abs_tol=1e-10) or any(not 0<p<1 for p in out.values()):raise ValueError("Title mass")
    return out

def season_score(y,p):
    c=y["championId"]
    if set(p)!=set(y["teams"]) or c not in p:raise ValueError("Outcome or cohort mismatch")
    return {"season":y["season"],"champion":y["champion"],"championProbability":p[c],
       "logLoss":-math.log(p[c]),"brier":1.-2*p[c]+sum(v*v for v in p.values()),
       "championRank":1+sum(v>p[c]+1e-14 for v in p.values())}
def average(rows,k):return sum(r[k] for r in rows)/len(rows)
def evaluate(years,config):
    rows=[];bins=[{"lower":a,"upper":min(b,1.),"teamSeasons":0,"expectedTitles":0.,"observedTitles":0} for a,b in zip(BINS,BINS[1:])]
    for y in years:
        p=distribution(y["teams"],config);rows.append(season_score(y,p))
        for tid,v in p.items():
            i=next(i for i,(a,b) in enumerate(zip(BINS,BINS[1:])) if a<=v<b)
            z=bins[i];z["teamSeasons"]+=1;z["expectedTitles"]+=v;z["observedTitles"]+=int(tid==y["championId"])
    for z in bins:
        n=z["teamSeasons"];z["meanProbability"]=z["expectedTitles"]/n if n else None;z["observedFrequency"]=z["observedTitles"]/n if n else None
    return {"seasons":len(rows),"logLoss":average(rows,"logLoss"),"brier":average(rows,"brier"),
       "top10Titles":sum(r["championRank"]<=10 for r in rows),"top25Titles":sum(r["championRank"]<=25 for r in rows),
       "top50Titles":sum(r["championRank"]<=50 for r in rows),"bySeason":rows,"reliability":bins}

def config_json(c):return {"family":c[0],"scale":c[1],"resultWeight":c[2],"efficiencyWeight":c[3],"uniformFloor":c[4]}
def choose(grid,losses,indices):
    return min(grid,key=lambda c:(sum(losses[c][i] for i in indices)/len(indices),grid.index(c)))
def fit(dev,hold,current):
    # Selection uses only development champion log scores. No holdout tuning.
    losses={c:[season_score(y,distribution(y["teams"],c))["logLoss"] for y in dev] for c in GRID}
    idx=list(range(len(dev)));control=choose(RANK_GRID,losses,idx);candidate=choose(CHALLENGERS,losses,idx)
    a,b=evaluate(hold,control),evaluate(hold,candidate)
    gains=[x["logLoss"]-y["logLoss"] for x,y in zip(a["bySeason"],b["bySeason"])]
    rng=random.Random(20271208);n=len(gains)
    boot=[sum(gains[rng.randrange(n)] for _ in range(n))/n for _ in range(2000)]
    interval=[quantile(boot,.025),quantile(boot,.975)]
    gain=a["logLoss"]-b["logLoss"]
    gate=bool(gain>=.02 and interval[0]>0 and b["brier"]<=a["brier"] and sum(g>0 for g in gains)>=7)
    chosen=candidate if gate else control
    # Re-select within the chosen model family on resampled DEVELOPMENT
    # seasons; this is parameter-selection sensitivity, not future uncertainty.
    # It is conditional on the already chosen family, not a confidence interval.
    family=CHALLENGERS if gate else RANK_GRID
    samples=defaultdict(list);cache={};rng=random.Random(20271209)
    for _ in range(BOOT):
        c=choose(family,losses,[rng.randrange(len(dev)) for _ in dev])
        if c not in cache:cache[c]=distribution(current,c)
        for t,p in cache[c].items():samples[t].append(p)
    p=distribution(current,chosen);cp=distribution(current,candidate);rp=distribution(current,control)
    model={"selectedControl":config_json(control),"selectedChallenger":config_json(candidate),"effective":config_json(chosen),
       "historicalGate":gate,"logLossGain":gain,"seasonBlock95":interval,"positiveSeasons":sum(g>0 for g in gains),
       "developmentTrials":[{"config":config_json(c),"logLoss":sum(v)/len(v)} for c,v in losses.items()],
       "holdoutUniform":evaluate(hold,UNIFORM),"holdoutControl":a,"holdoutChallenger":b,
       "bySeason":[{"season":y["season"],"gain":g} for y,g in zip(hold,gains)],"developmentResamples":BOOT}
    return model,{t:{"probability":v,"rankControlProbability":rp[t],"challengerProbability":cp[t],
        "parameterP10":quantile(samples[t],.1),"parameterP90":quantile(samples[t],.9)} for t,v in p.items()}

def path_context(path,profile):
    if path is None or not path.exists():return {}
    d=json.loads(path.read_text())
    if d.get("modelVersion")!="championship-path-v1" or d.get("official") is not False or d.get("automaticPromotion") is not False or d.get("sourceRetrievedAtUtc")!=profile["stage"]["retrievedAtUtc"] or d.get("asOf")!=profile["stage"]["asOf"]:return {}
    return {t["teamId"]:t for t in d["teams"]}

def build(p,raw,tournaments,names,detail,path=None):
    if p.get("modelVersion")!="champion-profile-v1" or p.get("season")!=2027 or p.get("automaticPromotion") is not False:raise ValueError("Wrong profile")
    if p["source"]!={"commit":COMMIT,"regularBlob":FILES["MRegularSeasonCompactResults.csv"],"tournamentBlob":FILES["MNCAATourneyCompactResults.csv"]}:raise ValueError("Historical source mismatch")
    pairs,_=historical_pairs(detail,raw,(*DEVELOP,*HOLDOUT))
    years=historical(raw,tournaments,names,p["stage"]["elapsedDays"],pairs)
    dev=[years[y] for y in DEVELOP];hold=[years[y] for y in HOLDOUT]
    teams={t["teamId"]:t for t in p["teams"]}
    if len(teams)!=len(p["teams"]) or len(teams)!=p["stage"]["eligibleTeams"]:raise ValueError("Team cohort mismatch")
    model,probs=fit(dev,hold,teams);context=path_context(path,p)
    rows=[]
    for tid,t in teams.items():
        pa=context.get(tid)
        if pa and pa["team"]!=t["team"]:raise ValueError("Path identity mismatch")
        rows.append({"teamId":tid,"team":t["team"],"conference":t.get("conference"),"powerRank":t["rank"],
           "historicalMatch":t.get("historicalMatch"),"boxFallback":not bool(t.get("efficiency")),**probs[tid],
           "conditionalBracket":None if pa is None else {"seed":pa["seed"],"title":pa["title"]["illustrative"],"alternativeMean":pa["title"]["alternativeMean"],"drawP10":pa["title"]["alternativeP10"],"drawP90":pa["title"]["alternativeP90"]}})
    rows.sort(key=lambda t:(-t["probability"],t["team"]))
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"season":2027,"asOf":p["stage"]["asOf"],"sourceRetrievedAtUtc":p["stage"]["retrievedAtUtc"],"elapsedDays":p["stage"]["elapsedDays"],
      "generatedAtUtc":datetime.now(timezone.utc).isoformat(),"source":{**p["source"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
      "developmentSeasons":list(DEVELOP),"holdoutSeasons":list(HOLDOUT),"cohortTeams":len(rows),"unassessedDiTeams":p["stage"]["insufficientGames"],"model":model,"teams":rows,
      "policy":"Research title probabilities normalized to one among assessed D-I programs, conditional on the actual champion belonging to this cohort; no known tournament field, seeds or future results used. Rank softmax plus uniform floor is the development-selected control; rating/result/efficiency challenger selected by categorical champion log loss on 2003–12 only. Compare on 2013–25 excluding 2020: one champion per season, categorical Brier (sum across teams), log score, reliability bins and season bootstrap. Challenger gate requires gain >=.02, positive lower interval, nonworse Brier and >=7/12 improving seasons. Floor prevents zero odds; box missing uses power percentile fallback. Development-resample ranges reflect parameter-selection sensitivity only, not outcome or full uncertainty. Small, previously examined holdout sample cannot establish reliable prospective calibration. 2013 Louisville on-court title later vacated. Separate exact synthetic bracket estimates conditional on fixed field and strengths are displayed for context, never blended or treated as comparable calibration. No production changes."}

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("--profile",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a.add_argument("--path",type=Path);a.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p=a.parse_args()
    download_all(p.data_dir);raw,_=read_games((p.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    d=build(json.loads(p.profile.read_text()),raw,load_games(p.data_dir/"MNCAATourneyCompactResults.csv"),read_team_names(p.data_dir),download_detailed(),p.path)
    p.out.parent.mkdir(parents=True,exist_ok=True);p.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Championship probabilities:",json.dumps({"asOf":d["asOf"],"cohortTeams":d["cohortTeams"],"model":{k:v for k,v in d["model"].items() if k!="developmentTrials"},"top10":[{k:t[k] for k in ("team","probability","parameterP10","parameterP90","challengerProbability")} for t in d["teams"][:10]]}))
if __name__=="__main__":main()
