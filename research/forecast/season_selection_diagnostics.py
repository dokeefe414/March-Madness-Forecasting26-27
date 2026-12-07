"""Exploratory decomposition of remaining-season selection error.

Uses the same historical realized-schedule cohort already examined in
season_backtest. NOT fresh confirmatory evidence or a 2027 promotion gate.
"""
from __future__ import annotations
import argparse,json,math,random
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from .history import load_games
from .selection_backtest import YEARS,FEATURES,features,features_from_power,labeled,conferences,seeds,fit,linear,constrained_probabilities,score,CONFERENCE_SHA
from .learned_field import verified_training_files,gumbel
from .season_backtest import START,END,DEVELOP,HOLDOUT,prepare,simulate_day,conference_champion
from .download import COMMIT,FILES

VERSION="season-selection-diagnostics-v1"
WEIGHTS=(0.,.25,.5,.75,1.)
RUNS=128
INDICES=tuple(range(len(FEATURES)))

def blend(a,b,weight):
    if len(a)!=len(b) or not 0<=weight<=1:raise ValueError("Invalid blend")
    p=[(1-weight)*x+weight*y for x,y in zip(a,b)]
    if any(not math.isfinite(x) or not 0<=x<=1 for x in p) or abs(sum(p)-68)>1e-6:
        raise ValueError("Invalid field probability mass")
    return p

def metrics(rows,probs,seed_preds):
    m=score(rows,probs,seed_preds)
    return {k:m[k] for k in ("brier","logLoss","ece","topFieldHits","seedMAE","seedWithinOne")}

def paired_buckets(rows,early,models):
    out=[]
    for lo,hi in ((0,.1),(.1,.3),(.3,.7),(.7,.9),(.9,1.000001)):
        ix=[i for i,p in enumerate(early) if lo<=p<hi]
        if not ix:continue
        ys=[rows[i]["y"] for i in ix]
        out.append({"lower":lo,"upper":min(1.,hi),"teams":len(ix),"actualSelected":sum(ys),
                    "models":{k:{"meanProbability":sum(p[i] for i in ix)/len(ix),
                                 "brier":sum((p[i]-rows[i]["y"])**2 for i in ix)/len(ix)} for k,p in models.items()}})
    return out

def evaluate(ctx,actual_games,runs=RUNS,seed=42):
    if type(runs) is not int or not 16<=runs<=512:raise ValueError("Invalid run count")
    rows=ctx["rows"];ids=[r["id"] for r in rows];member=ctx["membership"]
    early_model=ctx["early"];late=ctx["late"]
    early=constrained_probabilities([linear(early_model["selection"],r) for r in rows],68)
    early_seed=[linear(early_model["seed"],r) for r in rows]
    late_sum=Counter();logit_sum=Counter();seed_sum=Counter();bid=Counter()
    observed=ctx["observed"];groups=ctx["groups"];batches=ctx["batches"]
    league_base=defaultdict(lambda:[0,0])
    def add_league(g,stand):
        if member[g.winner]==member[g.loser]:
            stand[g.winner][0]+=1;stand[g.winner][1]+=1;stand[g.loser][1]+=1
    for g in observed:add_league(g,league_base)
    # Frozen strength selected in the earlier development experiment.
    # Separate RNG streams mean the bid draws cannot alter simulated games.
    games_rng=random.Random(seed);bids_rng=random.Random(seed+1000000)
    for _ in range(runs):
        strength={t:ctx["initial"][t]+55.*games_rng.gauss(0,1) for t in sorted(ids)}
        compact=dict(ctx["initial"]);future=[]
        for batch in batches:future.extend(simulate_day(batch,strength,compact,games_rng,0.,1.))
        state={r["id"]:r for r in features_from_power(observed+future,member,compact)}
        logits=[linear(late["selection"],state[t]) for t in ids]
        probs=constrained_probabilities(logits,68)
        for t,l,p in zip(ids,logits,probs):
            late_sum[t]+=p;logit_sum[t]+=l
            seed_sum[t]+=max(1.,min(16.,linear(late["seed"],state[t])))
        stand=defaultdict(lambda:[0,0],{t:list(v) for t,v in league_base.items()})
        for g in future:add_league(g,stand)
        aq={conference_champion(groups[g],strength,stand,bids_rng) for g in sorted(groups)}
        by=dict(zip(ids,logits))
        al=set(sorted((t for t in ids if t not in aq),key=lambda t:(-(by[t]+gumbel(bids_rng)),t))[:68-len(aq)])
        if len(aq|al)!=68 or aq&al:raise ValueError("Invalid bid field")
        for t in aq|al:bid[t]+=1
    direct=[late_sum[t]/runs for t in ids]
    mean_logit=constrained_probabilities([logit_sum[t]/runs for t in ids],68)
    proxy=[bid[t]/runs for t in ids]
    seeds_pred=[seed_sum[t]/runs for t in ids]
    for p in (early,direct,mean_logit,proxy):
        if abs(sum(p)-68)>1e-6:raise ValueError("Field mass")
    # Oracle uses actual later scores only here, after all forecasts.
    oracle_state={r["id"]:r for r in features(actual_games,member,END)}
    oracle=constrained_probabilities([linear(late["selection"],oracle_state[t]) for t in ids],68)
    oracle_seed=[linear(late["seed"],oracle_state[t]) for t in ids]
    probs={"early":early,"simulatedResume":direct,"meanLogit":mean_logit,"bidProxy":proxy,"oracleActualResume":oracle}
    models={k:metrics(rows,p,early_seed if k=="early" else oracle_seed if k=="oracleActualResume" else seeds_pred) for k,p in probs.items()}
    # Smooth empirical bid frequencies only for log loss, matching old study.
    smooth=[(bid[t]+.5)/(runs+1) for t in ids]
    models["bidProxy"]["logLoss"]=-sum(r["y"]*math.log(p)+(1-r["y"])*math.log1p(-p) for r,p in zip(rows,smooth))/len(rows)
    blends={}
    for w in WEIGHTS:
        pp=blend(early,direct,w);ss=[(1-w)*a+w*b for a,b in zip(early_seed,seeds_pred)]
        blends[str(w)]=metrics(rows,pp,ss)
    return {"season":ctx["year"],"teams":len(ids),"remainingGames":sum(map(len,batches)),"models":models,"blends":blends,
            "buckets":paired_buckets(rows,early,probs)}

def macro(rows):
    return {k:sum(r[k] for r in rows)/len(rows) for k in rows[0]}

def build(folder,runs=RUNS):
    verified_training_files(folder)
    raw=load_games(folder/"MRegularSeasonCompactResults.csv")
    member=conferences(folder/"MTeamConferences.csv");truth=seeds(folder/"MNCAATourneySeeds.csv")
    data={c:{y:labeled(features(raw[y],member[y],c),truth[y]) for y in YEARS} for c in (START,END)}
    def one(y):
        training={}
        for c,label in ((START,"early"),(END,"late")):
            train=[r for t in YEARS if t<y for r in data[c][t]]
            training[label]={"selection":fit(train,INDICES),"seed":fit(train,INDICES,True)}
        ctx=prepare(y,raw,member,truth,training)
        return {**evaluate(ctx,raw[y],runs,20272000+y),"trainedThrough":max(t for t in YEARS if t<y)}
    development=[one(y) for y in DEVELOP]
    dev_blends={str(w):macro([r["blends"][str(w)] for r in development]) for w in WEIGHTS}
    selected=min(WEIGHTS,key=lambda w:(dev_blends[str(w)]["brier"],w))
    holdouts=[one(y) for y in HOLDOUT]
    names=list(holdouts[0]["models"])
    summary={n:macro([r["models"][n] for r in holdouts]) for n in names}
    chosen=macro([r["blends"][str(selected)] for r in holdouts])
    positive=sum(r["blends"][str(selected)]["brier"]<r["models"]["early"]["brier"] for r in holdouts)
    # This is descriptive: these holdouts were inspected in the previous experiment.
    gate=bool(chosen["brier"]<=summary["early"]["brier"]-.001 and chosen["logLoss"]<=summary["early"]["logLoss"]
              and chosen["ece"]<=summary["early"]["ece"]+.005 and positive>=4)
    return {"schemaVersion":1,"modelVersion":VERSION,"status":"ready","generatedAtUtc":datetime.now(timezone.utc).isoformat(),
        "startDay":START,"endDay":END,"historicalFieldSize":68,"runs":runs,"developmentSeasons":list(DEVELOP),"holdoutSeasons":list(HOLDOUT),
        "development":development,"developmentBlends":dev_blends,"selectedWeight":selected,"holdouts":holdouts,"holdoutSummary":summary,
        "selectedBlend":chosen,"positiveSeasons":positive,"exploratoryGate":gate,"automaticPromotion":False,
        "source":{"compactCommit":COMMIT,"regularSha":FILES["MRegularSeasonCompactResults.csv"],"seedSha":FILES["MNCAATourneySeeds.csv"],"conferenceSha":CONFERENCE_SHA},
        "policy":"Exploratory decomposition on already inspected 2017–2019 and 2021–2025 cohorts; not a fresh blind holdout. Realized schedules are hindsight, cutoff day 115. Frozen compact strength, not live responsive Elo. Simulated resume uses average constrained whole-field probabilities; mean-logit uses average score before normalization; bid proxy adds conference winners and noisy at-large allocation. Oracle actual resume uses future actual scores ONLY as an explanatory upper-information comparison, never as forecast or blend input. Blend chosen on development Brier; zero weight keeps early model. No 2027 transfer, no production change."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p.add_argument("--out",type=Path,required=True);p.add_argument("--runs",type=int,default=RUNS);a=p.parse_args()
    d=build(a.data_dir,a.runs);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Season selection diagnostics:",json.dumps({k:d[k] for k in ("developmentBlends","selectedWeight","holdoutSummary","selectedBlend","positiveSeasons","exploratoryGate")}))
    print("Season diagnostics publication:",json.dumps(d,separators=(",",":")))
if __name__=="__main__":main()
