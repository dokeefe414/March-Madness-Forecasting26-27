"""Simulate source-verified remaining games and evolving selection resumes.

Experimental scenario model, never updates real game archives or ratings.
Selection-day historical fit, simulated complete score-only feature state,
responsive strength used only as a starting point for simulated games.
"""
from __future__ import annotations
import argparse,json,math,random
from collections import Counter,defaultdict
from datetime import date
from pathlib import Path
from .core import Game,matchup_probability
from .game_aware_elo import margin_multiplier
from .field_scenarios import prepare,seed_order,bracket_slots,play_bracket,CONFIG
from .selection_backtest import features,features_from_power,linear
from .learned_field import ORIGIN,SELECTION_DAY,train,verified_training_files,gumbel,YEARS
from .season_schedule import VERSION as SCHEDULE_VERSION

VERSION="remaining-season-v1"
RUNS=1000
SEED=20270314
HOME=55.
UPDATE_K=18.
def game_margin(gap,u):
    u=max(1e-12,min(1-1e-12,u))
    # Logistic latent margin has the same sign probability as Elo.
    raw=(gap+400*math.log10(u/(1-u)))/12.
    return max(-65,min(65,round(raw))) or (1 if raw>=0 else -1)

def update_day(fixtures,strength,compact,rng):
    """All games draw from start-of-day state; apply updates after the batch."""
    ds=defaultdict(float);dc=defaultdict(float);out=[]
    for day,h,a,neutral,eid in fixtures:
        gap=strength[h]-strength[a]+(0 if neutral else HOME)
        margin=game_margin(gap,rng.random())
        w,l=(h,a) if margin>0 else (a,h)
        m=abs(margin)
        # Approximate zero-sum responsive update; not full possession Elo 3.1.
        delta=UPDATE_K*margin_multiplier(m)*(1-matchup_probability(strength[w],strength[l],0 if neutral else HOME if w==h else -HOME))
        ds[w]+=delta;ds[l]-=delta
        # Identical neutral compact-score Elo dynamics to historical features.
        d=24*margin_multiplier(m)*(1-matchup_probability(compact[w],compact[l]))
        dc[w]+=d;dc[l]-=d
        out.append(Game(2027,day,w,l,70+m,70,"N",eid))
    for t,v in ds.items():strength[t]+=v
    for t,v in dc.items():compact[t]+=v
    return out

def conference_champion(members,strength,standings,rng):
    # Standings use observed + simulated verified league fixtures only.
    def order(t):
        w,n=standings[t]
        return (-(w/n if n else .5),-strength[t],t)
    ordered=sorted(members,key=order)
    if len(ordered)==1:return ordered[0]
    size=1<<(len(ordered)-1).bit_length()
    current=[ordered[i-1] if i<=len(ordered) else None for i in seed_order(size)]
    while len(current)>1:
        out=[]
        for a,b in zip(current[::2],current[1::2]):
            if a is None or b is None:out.append(a if b is None else b);continue
            out.append(a if rng.random()<matchup_probability(strength[a],strength[b]) else b)
        current=out
    return current[0]

def setup(ratings,games,power,schedule):
    teams,groups,_=prepare(ratings,games,power)
    if (schedule.get("modelVersion")!=SCHEDULE_VERSION or schedule.get("status")!="ready" or schedule.get("season")!=2027
        or schedule.get("retrievedAtUtc")!=ratings["retrievedAtUtc"] or schedule.get("lastGameDate")!=ratings["lastGameDate"]
        or schedule.get("candidateCount")!=len(teams) or schedule.get("fractionMeetingMinimum",0)<.8 or schedule.get("dateCoverage",0)<.95):
        raise ValueError("Remaining schedule unavailable or stale")
    ids=sorted(teams);index={t:i+1 for i,t in enumerate(ids)};reverse={v:k for k,v in index.items()}
    membership={index[t]:teams[t]["conferenceGroupId"] for t in ids}
    leagues={g:[index[t] for t in ts] for g,ts in groups.items()}
    names={t["name"]:t["teamId"] for t in ratings["teams"]}
    observed=[];observed_pairs=set();cutoff=(date.fromisoformat(ratings["lastGameDate"])-ORIGIN).days
    for g in games["games"]:
        h,a=names[g["home"]],names[g["away"]]
        d=(date.fromisoformat(g["date"])-ORIGIN).days
        if h not in index or a not in index or d<0:continue
        h,a=index[h],index[a];hs,as_=g["homeScore"],g["awayScore"]
        w,l=(h,a) if hs>as_ else (a,h)
        observed.append(Game(2027,d,w,l,max(hs,as_),min(hs,as_),"N",str(g["id"])))
        observed_pairs.add((d,*sorted((h,a))))
    initial={r["id"]:r["power"] for r in features(observed,membership,cutoff)}
    batches=defaultdict(list);seen=set();pairs=set();counts=Counter()
    first=date.fromisoformat(schedule["firstDate"]);last=date.fromisoformat(schedule["lastDate"])
    if first<=date.fromisoformat(ratings["lastGameDate"]) or last>=SELECTION_DAY:raise ValueError("Invalid schedule window")
    for r in schedule["fixtures"]:
        d=(date.fromisoformat(r["date"])-ORIGIN).days
        if r["homeId"] not in index or r["awayId"] not in index:raise ValueError("Unknown future team")
        h,a=index[r["homeId"]],index[r["awayId"]];key=(d,*sorted((h,a)))
        if (not r["eventId"] or r["eventId"] in seen or key in pairs or key in observed_pairs or h==a
            or not cutoff<d<132 or not first<=date.fromisoformat(r["date"])<=last or type(r["neutral"]) is not bool):
            raise ValueError("Invalid or duplicate future fixture")
        seen.add(r["eventId"]);pairs.add(key);counts[h]+=1;counts[a]+=1
        batches[d].append((d,h,a,r["neutral"],r["eventId"]))
    if len(seen)!=schedule["fixtureCount"] or not seen:raise ValueError("Fixture count mismatch")
    return teams,reverse,membership,leagues,observed,initial,[sorted(batches[d]) for d in sorted(batches)],counts

def run(ratings,games,power,schedule,learned,training,runs=RUNS,seed=SEED):
    if not 100<=runs<=4000 or type(runs) is not int:raise ValueError("Invalid run count")
    teams,rev,member,leagues,observed,initial,batches,counts=setup(ratings,games,power,schedule)
    if training["cutoffDay"]!=132 or training["researchGate"] is not True or training["trainingSeasons"]!=list(YEARS):
        raise ValueError("Selection-day historical gate")
    if (learned.get("modelVersion")!="learned-field-transfer-v1" or learned.get("retrievedAtUtc")!=ratings["retrievedAtUtc"]
        or learned.get("lastGameDate")!=ratings["lastGameDate"] or learned.get("automaticPromotion") is not False):
        raise ValueError("Stale current learned projection")
    old={t["teamId"]:t for t in learned["teams"]}
    if set(old)!=set(teams) or len(old)!=len(learned["teams"]):raise ValueError("Learned candidate mismatch")
    rng=random.Random(seed);totals={i:Counter() for i in rev};win_dist={i:[] for i in rev};power_sum=Counter()
    existing=Counter(g.winner for g in observed)
    league_base=defaultdict(lambda:[0,0])
    def add_league(g,stand):
        if member[g.winner]==member[g.loser]:
            stand[g.winner][0]+=1;stand[g.winner][1]+=1;stand[g.loser][1]+=1
    for g in observed:add_league(g,league_base)
    for _ in range(runs):
        compact=dict(initial);strength={i:teams[t]["power"]+rng.gauss(0,CONFIG["strengthSD"]) for i,t in rev.items()}
        future=[]
        for batch in batches:future.extend(update_day(batch,strength,compact,rng))
        wins=Counter(g.winner for g in future)
        stand=defaultdict(lambda:[0,0],{t:list(v) for t,v in league_base.items()})
        for g in future:add_league(g,stand)
        # Identical shared feature transform, with projected results rather than actuals.
        rows={r["id"]:r for r in features_from_power(observed+future,member,compact)}
        logits={i:linear(training["selection"],r) for i,r in rows.items()}
        aq={conference_champion(leagues[g],strength,stand,rng) for g in sorted(leagues)}
        al=set(sorted((i for i in rev if i not in aq),key=lambda i:(-(logits[i]+gumbel(rng)),i))[:44])
        if len(aq)!=32 or len(al)!=44 or aq&al:raise ValueError("Field count")
        # bracket_slots expects stable sortable identifiers; integer IDs work.
        score={i:-max(1.,min(16.,linear(training["seed"],rows[i])+rng.choice(training["seedResiduals"])))+1e-5*logits[i] for i in sorted(aq|al)}
        slots=bracket_slots(aq,al,score)
        for i in aq:totals[i]["aq"]+=1
        for i in al:totals[i]["atLarge"]+=1
        for region in slots.values():
            for s,ts in region.items():
                for i in ts:totals[i]["seed"+str(s)]+=1
        champ,f4=play_bracket(slots,strength,rng,1.)
        totals[champ]["champion"]+=1
        for i in f4:totals[i]["final4"]+=1
        for i in rev:
            win_dist[i].append(wins[i]);power_sum[i]+=strength[i]
            totals[i]["leagueWins"]+=stand[i][0];totals[i]["leagueGames"]+=stand[i][1]
    out=[]
    for i,t in rev.items():
        c=totals[i];n=c["aq"]+c["atLarge"];dist=sorted(win_dist[i])
        seed_counts=[c["seed"+str(s)] for s in range(1,17)]
        if sum(seed_counts)!=n:raise ValueError("Seed counts")
        def q(p):
            if not n:return None
            accum=0
            for s,x in enumerate(seed_counts,1):
                accum+=x
                if accum>=p*n:return s
            return 16
        out.append({"teamId":t,"name":teams[t]["name"],"conference":teams[t]["conference"],"scheduledGames":counts[i],
            "observedDIWins":existing[i],"expectedRemainingWins":sum(dist)/runs,"remainingWinsP10":dist[int(.1*(runs-1))],"remainingWinsP90":dist[int(.9*(runs-1))],
            "projectedDIWins":existing[i]+sum(dist)/runs,"projectedPower":power_sum[i]/runs,
            "projectedLeagueWins":c["leagueWins"]/runs,"projectedLeagueGames":c["leagueGames"]/runs,
            "aq":c["aq"]/runs,"atLarge":c["atLarge"]/runs,"field":n/runs,"title":c["champion"]/runs,"final4":c["final4"]/runs,
            "currentField":old[t]["scenarioField"],"currentTitle":old[t]["scenarioTitle"],"seedP10":q(.1),"seedP50":q(.5),"seedP90":q(.9)})
    for k,n in (("field",76),("aq",32),("atLarge",44),("title",1),("final4",4)):
        if abs(sum(t[k] for t in out)-n)>1e-7:raise ValueError("Probability mass "+k)
    if abs(sum(t["expectedRemainingWins"] for t in out)-schedule["fixtureCount"])>1e-7:raise ValueError("Wins mass")
    out.sort(key=lambda t:(-t["field"],-t["projectedPower"],t["name"]))
    return {"schemaVersion":1,"modelVersion":VERSION,"season":2027,"official":False,"automaticPromotion":False,"status":"ready",
        "retrievedAtUtc":ratings["retrievedAtUtc"],"lastGameDate":ratings["lastGameDate"],"sourceGames":ratings["regularSeasonGames"],
        "scheduleGeneratedAtUtc":schedule["generatedAtUtc"],"scheduleFirstDate":schedule["firstDate"],"scheduleLastDate":schedule["lastDate"],
        "fixtureCount":schedule["fixtureCount"],"candidateCount":len(out),"conferenceCount":32,"fractionMeetingMinimum":schedule["fractionMeetingMinimum"],
        "minimumFixturesPerTeam":schedule["minimumFixturesPerTeam"],"dateCoverage":schedule["dateCoverage"],"runs":runs,"seed":seed,
        "observedFeatureGames":len(observed),"historicalSelectionDay":{"powerOnly":training["powerOnly"],"learned":training["learned"],"positiveSeasons":training["positiveSeasons"],"source":training["source"]},"teams":out,
        "policy":"Experimental schedule-conditioned scenarios, not complete season or NCAA-calibrated forecasts. Named regular-season ESPN fixtures only, missing games omitted. Same-day updates frozen; logistic margins, 55 Elo home and 18 K approximate responsive evolution, fixed persistent strength SD 55. Neutral compact-score Elo is updated identically to historical features. Standings use verified league fixtures, simple win rate and strength tiebreak, not official league rules. Conference knockout proxies and whole-field-logit at-large selection are unvalidated. No future scores enter public actuals or archived predictions."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("ratings","games","power","schedule","learned","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p.add_argument("--runs",type=int,default=RUNS);a=p.parse_args()
    r,g,power,s,l=(json.loads(x.read_text()) for x in (a.ratings,a.games,a.power,a.schedule,a.learned))
    if s.get("status")!="ready":raise ValueError("Source schedule coverage gate not met")
    verified_training_files(a.data_dir);training=train(a.data_dir,132);d=run(r,g,power,s,l,training,a.runs)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Remaining season scenarios:",json.dumps({k:d[k] for k in ("fixtureCount","candidateCount","runs","fractionMeetingMinimum","observedFeatureGames")}|{"topTitle":[{k:t[k] for k in ("name","scheduledGames","expectedRemainingWins","field","title","currentTitle")} for t in sorted(d["teams"],key=lambda t:-t["title"])[:8]]}))
if __name__=="__main__":main()
