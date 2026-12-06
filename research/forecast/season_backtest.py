"""Historical, out-of-time remaining-season simulation research.

Uses realized schedules, not archived as-of schedules. Day 115 proxy end
deliberately excludes the final 17 days; no actual tournament bracket is
provided to the simulator. Compact-score strength, not full responsive Elo.
"""
from __future__ import annotations
import argparse,json,math,random
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from .core import Game,matchup_probability
from .game_aware_elo import margin_multiplier
from .history import load_games
from .download import COMMIT,FILES
from .selection_backtest import CONFERENCE_SHA
from .selection_backtest import (YEARS,FEATURES,FIELD,features,features_from_power,
    conferences,seeds,labeled,fit,linear,constrained_probabilities,score)
from .learned_field import verified_training_files,gumbel
from .field_scenarios import seed_order,play_bracket
from .remaining_season import conference_champion

VERSION="remaining-season-backtest-v1"
START=35
END=115
DEVELOP=(2017,2018,2019)
HOLDOUT=(2021,2022,2023,2024,2025)
# name, strength update K, persistent strength SD, temperature
CONFIGS=(("frozen",0.,55.,1.),("default",18.,55.,1.),
         ("lowShock",18.,25.,1.),("cooler",18.,55.,.85),
         ("fast",36.,55.,1.))
HOME=55.
INDICES=tuple(range(len(FEATURES)))

def schedule(games):
    """Strip scores/winner orientation before simulating."""
    batches=defaultdict(list)
    for g in games:
        if not START<g.day_num<=END:continue
        if g.winner_location=="H":h,a,neutral=g.winner,g.loser,False
        elif g.winner_location=="A":h,a,neutral=g.loser,g.winner,False
        else:h,a=sorted((g.winner,g.loser));neutral=True
        batches[g.day_num].append((g.day_num,h,a,neutral))
    return [sorted(batches[d]) for d in sorted(batches)]

def historical_slots(aq,al,scores):
    """Synthetic 68-team field, four play-in games; no actual seeds."""
    def split(ids):
        order=sorted(ids,key=lambda i:(-scores[i],i))
        if len(order)<4:raise ValueError("Too few entrants in bid category")
        return [(t,) for t in order[:-4]]+[tuple(order[i:i+2]) for i in range(len(order)-4,len(order),2)]
    slots=split(aq)+split(al)
    slots.sort(key=lambda ts:(-sum(scores[t] for t in ts)/len(ts),ts))
    if len(slots)!=64 or sum(len(s)==2 for s in slots)!=4 or len({t for ts in slots for t in ts})!=68:
        raise ValueError("Invalid historical scenario field")
    regions={r:{} for r in "WXYZ"}
    for k,slot in enumerate(slots):
        s=k//4+1;j=k%4
        regions["WXYZ"[j if s%2 else 3-j]][s]=slot
    return regions

def simulate_day(batch,strength,compact,rng,k,temp):
    ds=defaultdict(float);dc=defaultdict(float);out=[]
    for d,h,a,n in batch:
        advantage=0. if n else HOME
        gap=strength[h]-strength[a]+advantage
        u=max(1e-12,min(1-1e-12,rng.random()))
        raw=(gap+400*temp*math.log10(u/(1-u)))/12.
        margin=max(-65,min(65,round(raw))) or (1 if raw>=0 else -1)
        w,l=(h,a) if margin>0 else (a,h);m=abs(margin)
        expected=matchup_probability(strength[w]/temp,strength[l]/temp,(advantage if w==h else -advantage)/temp)
        delta=k*margin_multiplier(m)*(1-expected)
        ds[w]+=delta;ds[l]-=delta
        compact_delta=24*margin_multiplier(m)*(1-matchup_probability(compact[w],compact[l]))
        dc[w]+=compact_delta;dc[l]-=compact_delta
        out.append(Game(2027,d,w,l,70+m,70,"N"))
    for t,v in ds.items():strength[t]+=v
    for t,v in dc.items():compact[t]+=v
    return out

def prepare(year,raw,members,truth,training):
    gs=raw[year];member=members[year];actual=truth[year]
    observed=[g for g in gs if g.day_num<=START]
    rows=labeled(features(observed,member,START),actual)
    batches=schedule(gs)
    if not batches or len(actual)!=68:raise ValueError("Incomplete historical cohort")
    true_wins=Counter(g.winner for g in gs if START<g.day_num<=END)
    team_games=Counter(t for b in batches for _,h,a,_ in b for t in (h,a))
    initial={r["id"]:r["power"] for r in rows}
    groups=defaultdict(list)
    for t,g in member.items():
        if g!="ind":groups[g].append(t)
    if not 28<=len(groups)<=33:raise ValueError("Unexpected conference proxy count")
    return {"year":year,"observed":observed,"batches":batches,"membership":member,"rows":rows,
        "initial":initial,"groups":dict(groups),"actual":actual,"trueWins":true_wins,"teamGames":team_games,
        "early":training["early"],"late":training["late"]}

def evaluate_simulation(ctx,config,runs,seed,champion):
    if type(runs) is not int or not 16<=runs<=512:raise ValueError("Invalid simulation count")
    name,k,sd,temp=config
    ids=sorted(ctx["initial"]);member=ctx["membership"]
    sums=Counter();selection=Counter();titles=Counter();seed_sums=Counter();win_dist={t:[] for t in ids}
    rng=random.Random(seed)
    observed=ctx["observed"];groups=ctx["groups"];batches=ctx["batches"]
    league_base=defaultdict(lambda:[0,0])
    def add_league(g,stand):
        if member[g.winner]==member[g.loser]:
            stand[g.winner][0]+=1;stand[g.winner][1]+=1;stand[g.loser][1]+=1
    for g in observed:add_league(g,league_base)
    for _ in range(runs):
        # One persistent latent shock per team. Compact features maintain
        # their own unshocked state, with the historically identical update.
        strength={t:ctx["initial"][t]+sd*rng.gauss(0,1) for t in ids}
        compact=dict(ctx["initial"]);future=[]
        for batch in batches:future.extend(simulate_day(batch,strength,compact,rng,k,temp))
        wins=Counter(g.winner for g in future)
        stand=defaultdict(lambda:[0,0],{t:list(v) for t,v in league_base.items()})
        for g in future:add_league(g,stand)
        rows={r["id"]:r for r in features_from_power(observed+future,member,compact)}
        logits={t:linear(ctx["late"]["selection"],rows[t]) for t in ids}
        estimate={t:max(1.,min(16.,linear(ctx["late"]["seed"],rows[t]))) for t in ids}
        aq={conference_champion(groups[g],strength,stand,rng) for g in sorted(groups)}
        al=set(sorted((t for t in ids if t not in aq),key=lambda t:(-(logits[t]+gumbel(rng)),t))[:68-len(aq)])
        if len(aq|al)!=68 or aq&al:raise ValueError("Field mass")
        # Historical seed estimate supplies ordering. No test-year seed labels,
        # and no residual distribution estimated from test-year labels.
        slots=historical_slots(aq,al,{t:-estimate[t]+1e-5*logits[t] for t in aq|al})
        title,_=play_bracket(slots,strength,rng,temp)
        titles[title]+=1
        for t in aq|al:selection[t]+=1
        for t in ids:
            sums[t]+=wins[t];win_dist[t].append(wins[t]);seed_sums[t]+=estimate[t]
    total_games=sum(map(len,batches))
    if sum(sums.values())!=runs*total_games or sum(selection.values())!=68*runs or sum(titles.values())!=runs:
        raise ValueError("Win, field or title mass")
    rows=ctx["rows"];probs=[selection[r["id"]]/runs for r in rows]
    # Finite-run zero/one frequencies are smoothed for log loss only.
    metrics=score(rows,probs,[seed_sums[r["id"]]/runs for r in rows])
    smooth=[(selection[r["id"]]+.5)/(runs+1) for r in rows]
    metrics["logLoss"]=-sum(r["y"]*math.log(p)+(1-r["y"])*math.log1p(-p) for r,p in zip(rows,smooth))/len(rows)
    metrics.pop("calibration")
    errors=[sums[t]/runs-ctx["trueWins"][t] for t in ids]
    covered=0
    for t in ids:
        dist=sorted(win_dist[t])
        covered+=dist[int(.1*(runs-1))]<=ctx["trueWins"][t]<=dist[int(.9*(runs-1))]
    # Champion label is consulted ONLY after simulation.
    if champion not in ids:raise ValueError("Unmatched historical champion")
    return {"config":name,"runs":runs,"remainingGames":total_games,"teams":len(ids),"conferenceProxies":len(groups),
        **metrics,"remainingWinMAE":sum(map(abs,errors))/len(ids),
        "remainingWinRMSE":math.sqrt(sum(x*x for x in errors)/len(ids)),
        "win80Coverage":covered/len(ids),"actualChampionTitleFrequency":titles[champion]/runs,
        "championSmoothedLogLoss":-math.log((titles[champion]+.5)/(runs+.5*len(ids))),
        "actualChampionTitleRank":1+sum(v>titles[champion] for v in titles.values())}

def early_baseline(ctx):
    rows=ctx["rows"];m=ctx["early"]
    p=constrained_probabilities([linear(m["selection"],r) for r in rows],68)
    stats=score(rows,p,[linear(m["seed"],r) for r in rows]);stats.pop("calibration")
    return stats

def aggregate(rows):
    keys=("brier","logLoss","ece","topFieldHits","seedMAE","seedWithinOne")
    if "remainingWinMAE" in rows[0]:keys+=("remainingWinMAE","remainingWinRMSE","win80Coverage","actualChampionTitleFrequency","championSmoothedLogLoss","actualChampionTitleRank")
    return {k:sum(r[k] for r in rows)/len(rows) for k in keys}

def championship_label(year,games,truth):
    # The pinned 2021 data has 66 played games (one unplayed game).
    # Still require the full selection labels and a unique final.
    expected=66 if year==2021 else 67
    if len(games)!=expected or len(truth)!=68:
        raise ValueError(f"Incomplete tournament label {year}: {len(games)} games")
    if any(g.winner not in truth or g.loser not in truth for g in games):
        raise ValueError("Tournament team missing from seed labels")
    finals=[g for g in games if g.day_num==max(x.day_num for x in games)]
    if len(finals)!=1 or finals[0].day_num<150:
        raise ValueError("Ambiguous title game")
    return finals[0].winner

def build(folder,dev_runs=64,holdout_runs=128):
    verified_training_files(folder)
    raw=load_games(folder/"MRegularSeasonCompactResults.csv")
    member=conferences(folder/"MTeamConferences.csv")
    truth=seeds(folder/"MNCAATourneySeeds.csv")
    tournament=load_games(folder/"MNCAATourneyCompactResults.csv")
    data={c:{} for c in (START,END)}
    for y in YEARS:
        if max(g.day_num for g in raw[y])!=132:raise ValueError("Incomplete regular season")
        for c in data:data[c][y]=labeled(features(raw[y],member[y],c),truth[y])
    def context(y):
        training={}
        for c,label in ((START,"early"),(END,"late")):
            train=[r for t in YEARS if t<y for r in data[c][t]]
            training[label]={"selection":fit(train,INDICES),"seed":fit(train,INDICES,True)}
        return prepare(y,raw,member,truth,training)
    def champion(y):
        return championship_label(y,tournament[y],truth[y])
    dev=[]
    for y in DEVELOP:
        ctx=context(y)
        models={c[0]:evaluate_simulation(ctx,c,dev_runs,20270000+y,champion(y)) for c in CONFIGS}
        dev.append({"season":y,"trainedThrough":max(t for t in YEARS if t<y),"models":models})
    summary={c[0]:aggregate([r["models"][c[0]] for r in dev]) for c in CONFIGS}
    # Tune ONLY on development field Brier, then remaining win MAE, then name.
    selected=min(summary,key=lambda k:(summary[k]["brier"],summary[k]["remainingWinMAE"],k))
    candidates=[c for c in CONFIGS if c[0] in {"frozen","default",selected}]
    hold=[]
    for y in HOLDOUT:
        ctx=context(y)
        models={c[0]:evaluate_simulation(ctx,c,holdout_runs,20271000+y,champion(y)) for c in candidates}
        hold.append({"season":y,"trainedThrough":max(t for t in YEARS if t<y),"earlyResume":early_baseline(ctx),"models":models})
    hold_summary={c[0]:aggregate([r["models"][c[0]] for r in hold]) for c in candidates}
    early=aggregate([r["earlyResume"] for r in hold])
    s=hold_summary[selected];baseline=hold_summary["default"];fixed=hold_summary["frozen"]
    gate=bool(s["brier"]<baseline["brier"] and s["brier"]<early["brier"] and s["brier"]<fixed["brier"]
              and s["remainingWinMAE"]<=baseline["remainingWinMAE"]+.1 and s["seedMAE"]<=baseline["seedMAE"]+.1
              and sum(r["models"][selected]["brier"]<r["models"]["default"]["brier"] for r in hold)>=4)
    return {"schemaVersion":1,"modelVersion":VERSION,"status":"ready","generatedAtUtc":datetime.now(timezone.utc).isoformat(),
        "startDay":START,"endDay":END,"historicalFieldSize":68,"configs":[{"name":n,"k":k,"strengthSD":sd,"temperature":t} for n,k,sd,t in CONFIGS],
        "developmentSeasons":list(DEVELOP),"holdoutSeasons":list(HOLDOUT),"developmentRuns":dev_runs,"holdoutRuns":holdout_runs,
        "development":dev,"developmentSummary":summary,"selected":selected,"holdouts":hold,"holdoutSummary":hold_summary,
        "earlyResume":early,"researchGate":gate,"automaticPromotion":False,
        "source":{"compactCommit":COMMIT,"regularSha":FILES["MRegularSeasonCompactResults.csv"],"seedsSha":FILES["MNCAATourneySeeds.csv"],"tournamentSha":FILES["MNCAATourneyCompactResults.csv"],"conferenceSha":CONFERENCE_SHA},
        "policy":"Realized historical fixtures/venues through day 115 are hindsight schedules, not archived as-of schedules; some matchups may be contingent. Late games omitted intentionally. Compact-score strength, not full live responsive Elo. Each year's selection models use only earlier-year labels; development seasons select config, 2021–25 are separate checks (previously explored in other research). Title labels scored descriptively, never used for configuration choice. Synthetic historical 68-team field, conference proxies and no official eligibility. Simulation draws share seed but not guaranteed paired. No 2027 promotion."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p.add_argument("--out",type=Path,required=True)
    p.add_argument("--dev-runs",type=int,default=64);p.add_argument("--holdout-runs",type=int,default=128);a=p.parse_args()
    report=build(a.data_dir,a.dev_runs,a.holdout_runs)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("Season simulation backtest:",json.dumps({k:report[k] for k in ("selected","developmentSummary","holdoutSummary","earlyResume","researchGate","developmentSeasons","holdoutSeasons")}))
    # Compact reproducible publication receipt, no inferred or hand-entered metrics.
    print("Season simulation publication:",json.dumps(report,separators=(",",":")))
if __name__=="__main__":main()
