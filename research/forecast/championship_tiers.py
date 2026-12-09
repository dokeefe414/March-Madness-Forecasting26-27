"""Stage-matched empirical contender tiers, not individual title odds."""
from __future__ import annotations
import argparse,json,math
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from .championship_contenders import historical,champion,DEVELOP,HOLDOUT
from .championship_efficiency import historical_pairs
from .elo_v3_box_historical import download_detailed,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .elo_v2_historical import read_games
from .history import load_games
from .io import read_team_names
from .download import download_all,COMMIT,FILES

VERSION="championship-tiers-v1"
# Small, predeclared score grid. All features are monotone; no fitted team names.
WEIGHTS=((1.,0.,0.,0.,0.,0.),(.6,.2,.2,0.,0.,0.),(.4,.3,.3,0.,0.,0.),
         (.4,.15,.15,.1,.1,.1),(.25,.15,.1,.2,.2,.1),
         (.2,.1,.1,.15,.15,.3),(.1,.1,.1,.25,.25,.2),(0.,0.,0.,.25,.25,.5))
CUTS=(5,10,15,20,25,30,40,50,65,80,100,125,150,200,300,400)
TARGETS=((.60,.35),(.90,.65),(1.,.85))
def finalists(games):
    winner=champion(games)
    days=sorted({g.day_num for g in games})
    final=[g for g in games if g.day_num==days[-1]]
    semis=[g for g in games if g.day_num==days[-2]]
    ids={t for g in semis for t in (g.winner,g.loser)}
    if len(semis)!=2 or len(ids)!=4 or {g.winner for g in semis}!={final[0].winner,final[0].loser}:
        raise ValueError("Unverified Final Four bracket")
    return winner,ids

def quality(t,n):
    return 1.-(t-1)/max(1,n-1)
def features(t,n,advanced):
    e=t.get("efficiency")
    if advanced and not e:return None
    # Margin saturates at +/-30 points. Win rate and ranking are bounded;
    # efficiency ranks normalized within the actually assessed box cohort.
    q=[quality(t["rank"],n),t["winPct"],.5+max(-30.,min(30.,t["margin"]))/60]
    if advanced:
        en=t["_effCohort"]
        q.extend(quality(e[k],en) for k in ("adjOffenseRank","adjDefenseRank","adjNetRank"))
    else:q.extend((0.,0.,0.))
    return q

def ranked(teams,w,advanced):
    n=len(teams);en=sum(t.get("efficiency") is not None for t in teams.values())
    scores={}
    for tid,t in teams.items():
        x=features({**t,"_effCohort":en},n,advanced)
        if x is not None:scores[tid]=sum(a*b for a,b in zip(w,x))
    # Competition ranks: ties are not split by arbitrary ID order.
    out={};last=None
    for i,tid in enumerate(sorted(scores,key=lambda k:(-scores[k],str(k))),1):
        v=round(scores[tid],12)
        if v!=last:rank=i
        out[tid]={"rank":rank,"score":v};last=v
    return out

def season_ranks(years,w,advanced):
    return [{"season":y["season"],"championId":y["championId"],"finalFour":y["finalFour"],
             "ranks":ranked(y["teams"],w,advanced),"teamCount":len(y["teams"])} for y in years]
def loss(seasons):
    # Missing outcome teams penalized as worst rank. Equal weight to champion
    # and mean Final Four percentile; seasons weighted equally.
    total=0.
    for y in seasons:
        n=y["teamCount"];r=y["ranks"]
        def pct(t):return (r[t]["rank"]-1)/max(1,n-1) if t in r else 1.
        total+=.5*pct(y["championId"])+.5*sum(pct(t) for t in y["finalFour"])/4
    return total/len(seasons)

def capture_at(seasons,cut):
    titles=sum(y["ranks"].get(y["championId"],{}).get("rank",math.inf)<=cut for y in seasons)
    ff=sum(sum(y["ranks"].get(t,{}).get("rank",math.inf)<=cut for t in y["finalFour"]) for y in seasons)
    return titles,ff

def choose_cuts(seasons):
    # Select on development only. Denominators are all champions/semifinalists,
    # including missing features. Explicitly report any unattainable target.
    cuts=[];targets=[]
    for tc,fc in TARGETS:
        candidates=[c for c in CUTS if not cuts or c>cuts[-1]]
        if not candidates:raise ValueError("No increasing tier boundaries")
        # Leave enough distinct cuts for the remaining tiers.
        remaining=len(TARGETS)-len(cuts)-1
        candidates=[c for c in candidates if sum(v>c for v in CUTS)>=remaining]
        valid=[c for c in candidates if capture_at(seasons,c)[0]>=tc*len(seasons)-1e-12 and capture_at(seasons,c)[1]>=fc*4*len(seasons)-1e-12]
        c=min(valid) if valid else max(candidates)
        titles,ff=capture_at(seasons,c)
        cuts.append(c);targets.append({"maxRank":c,"titleTarget":tc,"finalFourTarget":fc,"targetMet":bool(valid),"titles":titles,"finalFour":ff})
    return cuts,targets

def tier(rank,cuts):
    if rank is None:return "unassessed"
    return next((str(i+1) for i,c in enumerate(cuts) if rank<=c),"4")

def summarize(seasons,cuts):
    buckets={k:{"teamSeasons":0,"titles":0,"finalFour":0} for k in ("1","2","3","4","unassessed")}
    details=[]
    for y in seasons:
        r=y["ranks"];n=len(r)
        for t,v in r.items():buckets[tier(v["rank"],cuts)]["teamSeasons"]+=1
        buckets["unassessed"]["teamSeasons"]+=y["teamCount"]-n
        ct=tier(r.get(y["championId"],{}).get("rank"),cuts)
        buckets[ct]["titles"]+=1
        counts=Counter(tier(r.get(t,{}).get("rank"),cuts) for t in y["finalFour"])
        for k,v in counts.items():buckets[k]["finalFour"]+=v
        details.append({"season":y["season"],"championTier":ct,"championRank":r.get(y["championId"],{}).get("rank"),"finalFourByTier":dict(counts),"assessedTeams":n,"teamCount":y["teamCount"]})
    for k,v in buckets.items():
        n=v["teamSeasons"]
        v["titleFrequency"]=v["titles"]/n if n else None
        v["finalFourFrequency"]=v["finalFour"]/n if n else None
    cumulative=[{"maxTier":i+1,"maxRank":c,"titlesCaptured":capture_at(seasons,c)[0],"finalFourCaptured":capture_at(seasons,c)[1]} for i,c in enumerate(cuts)]
    return {"seasons":len(seasons),"titles":len(seasons),"finalFour":4*len(seasons),"tiers":buckets,"cumulative":cumulative,"bySeason":details,"rankLoss":loss(seasons)}

def fit(dev,hold,teams,advanced):
    grid=WEIGHTS if advanced else WEIGHTS[:3]
    # Advanced grid always assessed on same subset, including score-only
    # weights as an apples-to-apples ablation.
    trials=[(loss(season_ranks(dev,w,advanced)),w) for w in grid]
    best=min(trials,key=lambda v:(v[0],grid.index(v[1])))[1]
    d=season_ranks(dev,best,advanced);h=season_ranks(hold,best,advanced)
    cuts,targets=choose_cuts(d)
    current=ranked(teams,best,advanced)
    result={tid:{**current[tid],"tier":tier(current[tid]["rank"],cuts)} if tid in current else {"rank":None,"score":None,"tier":"unassessed"} for tid in teams}
    return {"weights":list(best),"featureOrder":["powerRank","winPct","margin","offenseRank","defenseRank","netRank"],"boundaries":cuts,
            "developmentTargets":targets,"developmentGrid":[{"weights":list(w),"rankLoss":v} for v,w in trials],
            "development":summarize(d,cuts),"holdout":summarize(h,cuts),
            "rankOnlyHoldout":summarize(season_ranks(hold,WEIGHTS[0],advanced),cuts),
            "currentCounts":dict(Counter(v["tier"] for v in result.values()))},result

def build(profile,raw,tournaments,names,detail):
    if profile.get("modelVersion")!="champion-profile-v1" or profile.get("season")!=2027 or profile.get("automaticPromotion") is not False:raise ValueError("Invalid current profile")
    if profile["source"]!={"commit":COMMIT,"regularBlob":FILES["MRegularSeasonCompactResults.csv"],"tournamentBlob":FILES["MNCAATourneyCompactResults.csv"]}:raise ValueError("Profile historical source mismatch")
    pairs,coverage=historical_pairs(detail,raw,(*DEVELOP,*HOLDOUT))
    years=historical(raw,tournaments,names,profile["stage"]["elapsedDays"],pairs)
    for y,v in years.items():
        c,ff=finalists(tournaments[y])
        if c!=v["championId"]:raise ValueError("Champion mismatch")
        # Extend cohort to count semifinalists not assessable at the stage.
        v["finalFour"]=ff
        for t in ff:
            if t not in v["teams"]:raise ValueError("Final Four team lacks base stage profile")
    dev=[years[y] for y in DEVELOP];hold=[years[y] for y in HOLDOUT]
    teams={t["teamId"]:t for t in profile["teams"]}
    if len(teams)!=len(profile["teams"]):raise ValueError("Duplicate current team IDs")
    base,br=fit(dev,hold,teams,False);advanced,ar=fit(dev,hold,teams,True)
    rows=[{"teamId":tid,"team":t["team"],"conference":t.get("conference"),"profileRank":t["rank"],"base":br[tid],"advanced":ar[tid]} for tid,t in teams.items()]
    rows.sort(key=lambda r:(r["advanced"]["rank"] or 10000,r["base"]["rank"] or 10000,r["team"]))
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"sourceRetrievedAtUtc":profile["stage"]["retrievedAtUtc"],
      "asOf":profile["stage"]["asOf"],"elapsedDays":profile["stage"]["elapsedDays"],"developmentSeasons":list(DEVELOP),"holdoutSeasons":list(HOLDOUT),
      "source":{**profile["source"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},"base":base,"advanced":advanced,"teams":rows,
      "generatedAtUtc":datetime.now(timezone.utc).isoformat(),"policy":"Four ordered historical profile tiers, not individual odds. Select monotone score weights and rank cutoffs on 2003–12 only; evaluate 2013–25 excluding 2020. Targets 60%/35%, 90%/65%, 100%/85% cumulative champion/Final Four capture in development, not guaranteed in holdout. Historical frequencies are observed team-season rates, not calibrated probabilities for 2027. Advanced missing boxes are unassessed; base remains available. All historically assessed D-I teams, not only tournament entrants; no future seed or bracket info in features. Tournament outcomes follow pinned on-court results (2013 Louisville title later vacated). 12 holdout seasons and previously explored data limit inference. Stage cutoffs can change across dates."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--profile",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir)
    raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    d=build(json.loads(a.profile.read_text()),raw,load_games(a.data_dir/"MNCAATourneyCompactResults.csv"),read_team_names(a.data_dir),download_detailed())
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Championship tiers:",json.dumps({k:{v:d[k][v] for v in ("weights","boundaries","developmentTargets","holdout","rankOnlyHoldout","currentCounts")} for k in ("base","advanced")}|{"tier1":[t["team"] for t in d["teams"] if t["advanced"]["tier"]=="1"]}))
if __name__=="__main__":main()
