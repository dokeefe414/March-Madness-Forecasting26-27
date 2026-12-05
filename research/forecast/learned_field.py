"""Historical selection transfer to 2027, research only.

Learned whole-field logits and conditional seed estimates use identical
score-only features in history and live. The 76-slot intercept adjustment,
AQ/at-large scenario and responsive game outcomes are not committee calibration.
"""
from __future__ import annotations
import argparse,json,math,random,urllib.request
from collections import Counter
from datetime import date
from pathlib import Path
from .core import Game
from .download import download_all,git_blob_sha,FILES,COMMIT
from .history import load_games
from .selection_backtest import (YEARS,TEST,FEATURES,FIELD,CONFERENCE_URL,CONFERENCE_SHA,
    conferences,seeds,features,labeled,fit,linear,constrained_probabilities,score)
from .field_scenarios import prepare,knockout,bracket_slots,play_bracket,CONFIG

VERSION="learned-field-transfer-v1"
SELECTION_DAY=date(2027,3,14)
ORIGIN=date.fromordinal(SELECTION_DAY.toordinal()-132)
INDICES=tuple(range(len(FEATURES)))
RUNS=4000
RANDOM_SEED=20270314

def verified_training_files(folder):
    download_all(folder)
    path=folder/"MTeamConferences.csv"
    if not path.exists() or git_blob_sha(path.read_bytes())!=CONFERENCE_SHA:
        with urllib.request.urlopen(CONFERENCE_URL,timeout=90) as stream:content=stream.read()
        if git_blob_sha(content)!=CONFERENCE_SHA:raise ValueError("Historical conference hash mismatch")
        path.write_bytes(content)

def train(folder,cutoff):
    if type(cutoff) is not int or not 10<=cutoff<=132:raise ValueError("Unsupported historical cutoff")
    for key in ("MRegularSeasonCompactResults.csv","MNCAATourneySeeds.csv"):
        if git_blob_sha((folder/key).read_bytes())!=FILES[key]:raise ValueError("Training source digest mismatch")
    if git_blob_sha((folder/"MTeamConferences.csv").read_bytes())!=CONFERENCE_SHA:
        raise ValueError("Historical conference digest mismatch")
    raw=load_games(folder/"MRegularSeasonCompactResults.csv")
    membership=conferences(folder/"MTeamConferences.csv")
    truth=seeds(folder/"MNCAATourneySeeds.csv")
    data={}
    for y in YEARS:
        if max(g.day_num for g in raw[y])!=132:raise ValueError("Incomplete historical season")
        data[y]=labeled(features(raw[y],membership[y],cutoff),truth[y])
    return fit_horizon(data,cutoff)

def fit_horizon(data,cutoff):
    """Fit six prior-year-only evaluation folds, then all history for transfer."""
    folds=[];residuals=[]
    for year in TEST:
        earlier=[r for y in YEARS if y<year for r in data[y]]
        test=data[year];metrics={}
        for name,idx in (("powerOnly",(0,)),("learned",INDICES)):
            m=fit(earlier,idx);s=fit(earlier,idx,True)
            probs=constrained_probabilities([linear(m,r) for r in test],FIELD)
            pred=[max(1.,min(16.,linear(s,r))) for r in test]
            metrics[name]=score(test,probs,pred)
            if name=="learned":
                residuals.extend(r["seed"]-v for r,v in zip(test,pred) if r["y"])
        folds.append({"season":year,"trainedThrough":max(y for y in YEARS if y<year),"models":metrics})
    gains=[f["models"]["powerOnly"]["brier"]-f["models"]["learned"]["brier"] for f in folds]
    macro=lambda name,k:sum(f["models"][name][k] for f in folds)/len(folds)
    baseline={k:macro("powerOnly",k) for k in ("topFieldHits","brier","logLoss","ece","seedMAE","seedWithinOne")}
    learned={k:macro("learned",k) for k in baseline}
    gate=bool(learned["brier"]<baseline["brier"] and learned["logLoss"]<baseline["logLoss"]
              and sum(g>0 for g in gains)>=4 and learned["seedMAE"]<baseline["seedMAE"])
    all_rows=[r for y in YEARS for r in data[y]]
    return {"cutoffDay":cutoff,"trainingSeasons":list(YEARS),"trainingRows":len(all_rows),
            "selection":fit(all_rows,INDICES),"seed":fit(all_rows,INDICES,True),
            "seedResiduals":residuals,"folds":folds,"powerOnly":baseline,"learned":learned,
            "positiveSeasons":sum(g>0 for g in gains),"researchGate":gate,
            "source":{"compactCommit":COMMIT,"regularSha":FILES["MRegularSeasonCompactResults.csv"],
                      "seedsSha":FILES["MNCAATourneySeeds.csv"],"conferenceSha":CONFERENCE_SHA}}

def current_features(ratings,games,power):
    teams,groups,_=prepare(ratings,games,power)
    end=date.fromisoformat(ratings["lastGameDate"])
    cutoff=(end-ORIGIN).days
    if not 10<=cutoff<=132:raise ValueError("Outside supported season horizon")
    ids=sorted(teams);indices={t:i for i,t in enumerate(ids,1)}
    reverse={i:t for t,i in indices.items()}
    membership={indices[t]:teams[t]["conferenceGroupId"] for t in ids}
    names={t["name"]:t["teamId"] for t in ratings["teams"]}
    fixtures=[];excluded={"unverifiedOpponent":0,"beforeDayZero":0}
    for g in games["games"]:
        h,a=names[g["home"]],names[g["away"]]
        if h not in indices or a not in indices:
            excluded["unverifiedOpponent"]+=1;continue
        d=(date.fromisoformat(g["date"])-ORIGIN).days
        if d<0:excluded["beforeDayZero"]+=1;continue
        hs,as_=g["homeScore"],g["awayScore"]
        w,l=(h,a) if hs>as_ else (a,h)
        fixtures.append(Game(2027,d,indices[w],indices[l],max(hs,as_),min(hs,as_),"N",str(g["id"])))
    if len(fixtures)<100:raise ValueError("Insufficient D-I matched current scores")
    rows={reverse[x["id"]]:x for x in features(fixtures,membership,cutoff)}
    if set(rows)!=set(teams) or len(fixtures)+sum(excluded.values())!=len(games["games"]):
        raise ValueError("Current feature cohort mismatch")
    return teams,groups,rows,cutoff,{"diFeatureGames":len(fixtures),"excluded":excluded,"origin":ORIGIN.isoformat(),
                                    "selectionDay":SELECTION_DAY.isoformat()}

def baseline_rows(baseline,ratings,ids):
    if (baseline.get("modelVersion")!="field-scenarios-v1" or baseline.get("official") is not False
        or baseline.get("season")!=2027 or baseline.get("status")!="ready"
        or baseline.get("retrievedAtUtc")!=ratings["retrievedAtUtc"]
        or baseline.get("lastGameDate")!=ratings["lastGameDate"]
        or baseline.get("sourceGames")!=ratings["regularSeasonGames"]
        or baseline.get("fieldSize")!=76 or baseline.get("automaticCount")!=32 or baseline.get("atLargeCount")!=44):
        raise ValueError("Baseline source mismatch")
    by={r["teamId"]:r for r in baseline["teams"]}
    if len(by)!=len(baseline["teams"]) or set(by)!=set(ids):raise ValueError("Baseline candidate mismatch")
    for row in by.values():
        for key in ("fieldProbability","championProbability"):
            if not 0<=row[key]<=1 or not math.isfinite(row[key]):raise ValueError("Invalid baseline probabilities")
    if abs(sum(r["fieldProbability"] for r in by.values())-76)>1e-6 or abs(sum(r["championProbability"] for r in by.values())-1)>1e-6:
        raise ValueError("Baseline probability mass mismatch")
    return by

def gumbel(rng):
    u=max(1e-15,min(1-1e-15,rng.random()))
    return -math.log(-math.log(u))

def simulate(teams,groups,logits,seed_estimates,residuals,runs=RUNS,seed=RANDOM_SEED):
    if type(runs) is not int or not 100<=runs<=20000 or not residuals or any(not math.isfinite(x) for x in residuals):
        raise ValueError("Invalid scenario settings")
    ids=sorted(teams);counts={t:Counter() for t in ids}
    rng=random.Random(seed)
    for _ in range(runs):
        strength={t:teams[t]["power"]+rng.gauss(0,CONFIG["strengthSD"]) for t in ids}
        aq={knockout(groups[g],strength,rng,CONFIG["temperature"]) for g in sorted(groups)}
        # Whole-field propensity is not an at-large conditional probability.
        # A deliberately labeled Gumbel ranking scenario allocates remaining slots.
        atlarge=set(sorted((t for t in ids if t not in aq),
                           key=lambda t:(-(logits[t]+gumbel(rng)),t))[:44])
        if len(aq)!=32 or len(atlarge)!=44 or aq&atlarge:raise ValueError("Scenario bid counts")
        # Historical out-of-fold seed residuals provide a scenario noise source,
        # not a calibrated predictive interval for an expanded field.
        score={t:-max(1.,min(16.,seed_estimates[t]+rng.choice(residuals)))+1e-5*logits[t] for t in sorted(aq|atlarge)}
        regions=bracket_slots(aq,atlarge,score)
        for t in aq:counts[t]["aq"]+=1
        for t in atlarge:counts[t]["atLarge"]+=1
        for slots in regions.values():
            for s,slot in slots.items():
                for t in slot:
                    counts[t]["seed"+str(s)]+=1
                    if len(slot)==2:counts[t]["opening"]+=1
        champ,f4=play_bracket(regions,strength,rng,CONFIG["temperature"])
        counts[champ]["champion"]+=1
        for t in f4:counts[t]["final4"]+=1
    for k,n in (("aq",32),("atLarge",44),("opening",24),("champion",1),("final4",4)):
        if sum(c[k] for c in counts.values())!=n*runs:raise ValueError("Scenario mass "+k)
    return counts

def build(ratings,games,power,baseline,training,runs=RUNS,seed=RANDOM_SEED):
    teams,groups,rows,cutoff,audit=current_features(ratings,games,power)
    if training["cutoffDay"]!=cutoff or training["researchGate"] is not True or training["trainingSeasons"]!=list(YEARS):
        raise ValueError("Historical exact-horizon transfer gate not met")
    ids=sorted(teams);base=baseline_rows(baseline,ratings,ids)
    logits={t:linear(training["selection"],rows[t]) for t in ids}
    estimates={t:max(1.,min(16.,linear(training["seed"],rows[t]))) for t in ids}
    p68=constrained_probabilities([logits[t] for t in ids],68)
    p76=constrained_probabilities([logits[t] for t in ids],76)
    counts=simulate(teams,groups,logits,estimates,training["seedResiduals"],runs,seed)
    out=[]
    for i,t in enumerate(ids):
        c=counts[t];n=c["aq"]+c["atLarge"]
        dist=[c["seed"+str(s)] for s in range(1,17)]
        if sum(dist)!=n:raise ValueError("Seed count mismatch")
        def q(p):
            if not n:return None
            acc=0
            for s,v in enumerate(dist,1):
                acc+=v
                if acc>=p*n:return s
            return 16
        f=n/runs;b=base[t]["fieldProbability"]
        out.append({"teamId":t,"name":teams[t]["name"],"conference":teams[t]["conference"],"conferenceGroupId":teams[t]["conferenceGroupId"],
                    "responsivePower":teams[t]["power"],"historicalScalePower":rows[t]["power"],"featureGames":rows[t]["games"],
                    "wholeField68":p68[i],"wholeField76":p76[i],"conditionalSeedEstimate":estimates[t],
                    "baselineField":b,"scenarioField":f,"fieldDifference":f-b,
                    "scenarioAQ":c["aq"]/runs,"scenarioAtLarge":c["atLarge"]/runs,"scenarioOpening":c["opening"]/runs,
                    "baselineTitle":base[t]["championProbability"],"scenarioTitle":c["champion"]/runs,"scenarioFinal4":c["final4"]/runs,
                    "seedP10":q(.1),"seedP50":q(.5),"seedP90":q(.9),"selectionCount":n})
    out.sort(key=lambda r:(-r["wholeField76"],r["name"]))
    historical={k:training[k] for k in ("cutoffDay","trainingSeasons","trainingRows","folds","powerOnly","learned","positiveSeasons","researchGate","source")}
    return {"schemaVersion":1,"modelVersion":VERSION,"status":"ready","season":2027,"official":False,"automaticPromotion":False,
            "retrievedAtUtc":ratings["retrievedAtUtc"],"lastGameDate":ratings["lastGameDate"],"sourceGames":ratings["regularSeasonGames"],
            "candidateCount":len(ids),"conferenceCount":len(groups),"historical":historical,"currentAudit":audit,
            "runs":runs,"seed":seed,"baselineRuns":baseline["config"]["runs"],"teams":out,
            "policy":"Whole-field 76-slot logistic mass is an intercept-only expansion sensitivity, not calibrated NCAA odds. Separate scenarios use learned whole-field logits as an unvalidated at-large ranking proxy after simulated conference champions. Seed order uses historical conditional seed estimates and out-of-fold residual draws, not official seeds. Responsive Elo drives game outcomes only. Baseline and challenger simulations are not paired draws; differences are descriptive. No remaining schedule, committee AQ/at-large labels, postseason eligibility certification or automatic promotion."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("ratings","games","power","baseline","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"))
    p.add_argument("--runs",type=int,default=RUNS)
    a=p.parse_args()
    r,g,power,base=(json.loads(x.read_text()) for x in (a.ratings,a.games,a.power,a.baseline))
    _,_,_,cutoff,_=current_features(r,g,power)
    verified_training_files(a.data_dir)
    fit_model=train(a.data_dir,cutoff)
    result=build(r,g,power,base,fit_model,a.runs)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("Learned field transfer:",json.dumps({"cutoff":cutoff,"trainingRows":fit_model["trainingRows"],"historical":{k:fit_model[k] for k in ("powerOnly","learned","positiveSeasons","researchGate")},"audit":result["currentAudit"],"candidates":result["candidateCount"],"runs":result["runs"],
        "topField":[{k:t[k] for k in ("name","wholeField76","baselineField","scenarioField","conditionalSeedEstimate","scenarioTitle")} for t in result["teams"][:8]],
        "topTitle":[{k:t[k] for k in ("name","scenarioTitle","baselineTitle","scenarioField")} for t in sorted(result["teams"],key=lambda t:-t["scenarioTitle"])[:8]]}))
if __name__=="__main__":main()
