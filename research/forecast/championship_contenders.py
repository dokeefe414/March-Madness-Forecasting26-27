"""Stage-matched men's NCAA championship historical screen, not title odds.

Current and historical profiles use the same D-I-only score-based model,
masked training venue and elapsed regular-season days. No cross-ID join.
"""
from __future__ import annotations
import argparse,json,math
from collections import defaultdict,Counter
from datetime import date,datetime,timezone
from itertools import product
from pathlib import Path
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .history import load_games
from .io import read_team_names
from .core import Game
from .state_space_v2 import BASE,replay
from .championship_efficiency import adjusted_profiles, historical_pairs, current_pairs, efficiency_screen
from .championship_checklist import add_checklists, reconstruct_timeline, compact, prefix_inputs

VERSION="champion-profile-v1"
DEVELOP=tuple(range(2003,2013))
HOLDOUT=tuple(y for y in range(2013,2026) if y!=2020)
MIN_STAGE=21
MIN_GAMES=4
# Predeclared coarse rule space. Rank is within the comparable active cohort.
GRID=tuple(product((10,15,20,25,35,50,75,100,150,400),(.0,.5,.6,.65,.7,.75,.8),(None,0.,3.,5.,8.,10.,12.)))
def profile(games):
    if not games:raise ValueError("Empty profile sample")
    n=Counter();w=Counter();margin=Counter()
    for g in games:
        n[g.winner]+=1;n[g.loser]+=1;w[g.winner]+=1
        # Raw mean point margin intentionally not called adjusted efficiency.
        margin[g.winner]+=g.winner_score-g.loser_score
        margin[g.loser]-=g.winner_score-g.loser_score
    _,power=replay(games,BASE,masked=True)
    eligible={t:v for t,v in power.items() if n[t]>=MIN_GAMES}
    # Tie-inclusive competition rank, never arbitrary order at boundary.
    ordered=sorted(eligible,key=lambda t:(-eligible[t],t))
    ranks={};previous=None
    for i,t in enumerate(ordered,1):
        if eligible[t]!=previous:rank=i
        ranks[t]=rank;previous=eligible[t]
    return {t:{"rank":ranks[t],"rating":eligible[t],"games":n[t],"wins":w[t],"losses":n[t]-w[t],
               "winPct":w[t]/n[t],"margin":margin[t]/n[t]} for t in ordered}

def champion(games):
    if not games:raise ValueError("Missing tournament results")
    year=games[0].season
    expected=66 if year==2021 else 64 if 2003<=year<=2010 else 67
    if len(games)!=expected or any(g.season!=year for g in games):raise ValueError(f"Incomplete tournament results {year}: {len(games)} of {expected}")
    last=max(g.day_num for g in games);final=[g for g in games if g.day_num==last]
    if len(final)!=1 or last<=132:raise ValueError("Missing unique championship final")
    return final[0].winner

def passes(t,rule):
    rank,wp,margin=rule
    return t["rank"]<=rank and t["winPct"]>=wp-1e-12 and (margin is None or t["margin"]>=margin-1e-12)
def reasons(t,rule):
    rank,wp,margin=rule
    return ([f"Power rank {t['rank']} outside top {rank}"] if t["rank"]>rank else [])+([f"Win rate below {100*wp:.1f}%"] if t["winPct"]<wp-1e-12 else [])+([f"Average margin below {margin:g} points"] if margin is not None and t["margin"]<margin-1e-12 else [])

def historical(raw,tournaments,names,elapsed,boxes=None):
    years={}
    for y in (*DEVELOP,*HOLDOUT):
        games=raw.get(y,[])
        if len(games)<3000 or max(g.day_num for g in games)!=132:raise ValueError("Incomplete regular season "+str(y))
        winner=champion(tournaments.get(y,[]))
        start=min(g.day_num for g in games);cut=min(start+elapsed,132)
        prefix=[g for g in games if g.day_num<=cut]
        teams=profile(prefix)
        if boxes is not None:
            adjusted=adjusted_profiles(prefix,boxes[y],teams)
            for t,v in teams.items():v["efficiency"]=adjusted.get(t)
        if winner not in teams or len(teams)<200:raise ValueError("Champion or cohort not eligible at matched stage "+str(y))
        years[y]={"season":y,"championId":winner,"champion":names[winner],"cutoffDay":cut,"teams":teams}
    return years

def assess(years,rule):
    rows=[]
    for y in years:
        t=y["teams"][y["championId"]];n=sum(passes(v,rule) for v in y["teams"].values())
        rows.append({"season":y["season"],"champion":y["champion"],"cutoffDay":y["cutoffDay"],**t,
                     "matched":passes(t,rule),"candidateCount":n,"cohortSize":len(y["teams"]),"failedRules":reasons(t,rule)})
    return {"seasons":len(rows),"championsCaptured":sum(r["matched"] for r in rows),"averageCandidates":sum(r["candidateCount"] for r in rows)/len(rows),
            "rows":rows,"exceptions":[r for r in rows if not r["matched"]]}

def select(years):
    # Tightest average pool retaining every development champion. No
    # holdout champion or current team influences the rule.
    viable=[]
    for rule in GRID:
        if all(passes(y["teams"][y["championId"]],rule) for y in years):
            pool=sum(sum(passes(t,rule) for t in y["teams"].values()) for y in years)
            viable.append((pool,rule))
    if not viable:raise ValueError("No development rule captures all champions")
    return min(viable,key=lambda v:(v[0],v[1][0],-v[1][1],-(v[1][2] if v[1][2] is not None else -100)))[1]

def envelope(years):
    # Descriptive all-champion bounding box, not independent validation.
    c=[y["teams"][y["championId"]] for y in years]
    return max(t["rank"] for t in c),min(t["winPct"] for t in c),min(t["margin"] for t in c)
def rule_json(rule):return {"maxRank":rule[0],"minWinPct":rule[1],"minMargin":rule[2]}

def current(ratings,source,boxes=None):
    stamp=ratings.get("retrievedAtUtc");day=ratings.get("lastGameDate")
    if ratings.get("season")!=2027 or ratings.get("mode")!="current" or source.get("season")!=2027 or not stamp or source.get("retrievedAtUtc")!=stamp:raise ValueError("Unmatched current source")
    teams=ratings["teams"];names={t["name"]:t for t in teams}
    if len(names)!=len(teams) or len({t["teamId"] for t in teams})!=len(teams):raise ValueError("Ambiguous team identity")
    eligible={t["name"]:t for t in teams if t.get("divisionIConfirmed") is True}
    if len(eligible)<300:raise ValueError("Insufficient verified D-I membership")
    ids={name:i for i,name in enumerate(sorted(eligible),1)}
    records=source["games"]
    if len(records)!=ratings["regularSeasonGames"] or len({str(g["id"]) for g in records})!=len(records) or max(g["date"] for g in records)!=day:raise ValueError("Incomplete score source")
    matched=[]
    for g in records:
        h,a=g["home"],g["away"]
        if h==a or h not in names or a not in names or g["date"]>day:raise ValueError("Invalid source team/date")
        if h not in ids or a not in ids:continue
        hs,as_=g["homeScore"],g["awayScore"]
        if type(hs) is not int or type(as_) is not int or min(hs,as_)<=0 or hs==as_:raise ValueError("Invalid game scores")
        matched.append(g)
    if not matched:raise ValueError("No verified D-I games")
    start=date.fromisoformat(min(g["date"] for g in matched));end=date.fromisoformat(day)
    elapsed=(end-start).days
    games=[]
    for g in matched:
        h,a=ids[g["home"]],ids[g["away"]];hs,as_=g["homeScore"],g["awayScore"]
        games.append(Game(2027,(date.fromisoformat(g["date"])-start).days,h if hs>as_ else a,a if hs>as_ else h,max(hs,as_),min(hs,as_),"N",str(g["id"])))
    p=profile(games)
    if boxes is not None:
        adjusted=adjusted_profiles(games,current_pairs(ratings,source,boxes,ids),p)
        for t,v in p.items():v["efficiency"]=adjusted.get(t)
    rows=[{"teamId":eligible[n]["teamId"],"team":n,"conference":eligible[n].get("conference"),**p[i]} for n,i in ids.items() if i in p]
    rows.sort(key=lambda t:(t["rank"],t["team"]))
    return rows,{"firstDiGameDate":start.isoformat(),"asOf":day,"elapsedDays":elapsed,"diTeams":len(eligible),"eligibleTeams":len(rows),
                 "insufficientGames":len(eligible)-len(rows),"diGames":len(games),"excludedGames":len(records)-len(games),"retrievedAtUtc":stamp}

def build(raw,tournaments,names,ratings,source,detail=None,boxes=None):
    if (detail is None)!=(boxes is None):raise ValueError("Paired efficiency inputs required")
    teams,stage=current(ratings,source,boxes);elapsed=stage["elapsedDays"]
    if elapsed<MIN_STAGE:raise ValueError("Stage too early for historical screen")
    pairs,coverage=historical_pairs(detail,raw,(*DEVELOP,*HOLDOUT)) if detail is not None else (None,None)
    years=historical(raw,tournaments,names,elapsed,pairs)
    report=evaluate_stage(teams,stage,years,coverage,pairs is not None)
    report["timeline"]=reconstruct_timeline(raw,tournaments,names,ratings,source,boxes,pairs,coverage,report,current,historical,evaluate_stage,MIN_STAGE)
    report["dailyComparison"]=None
    days=sorted({g["date"] for g in source["games"] if g["date"]<stage["asOf"]})
    if days:
        earlier,early_stage=current(*prefix_inputs(ratings,source,boxes,days[-1]))
        if early_stage["elapsedDays"]>=MIN_STAGE:
            try:ys=historical(raw,tournaments,names,early_stage["elapsedDays"],pairs)
            except ValueError:ys=None
            if ys is not None:report["dailyComparison"]=compact(evaluate_stage(earlier,early_stage,ys,coverage,pairs is not None))
    return report

def evaluate_stage(teams,stage,years,coverage,advanced):
    dev=[years[y] for y in DEVELOP];hold=[years[y] for y in HOLDOUT]
    learned=select(dev);all_rule=envelope(dev+hold)
    for t in teams:
        t["historicalMatch"]=passes(t,all_rule);t["developmentMatch"]=passes(t,learned)
        t["failedRules"]=reasons(t,all_rule);t["developmentFailedRules"]=reasons(t,learned)
    full=assess(dev+hold,all_rule);d=assess(dev,learned);h=assess(hold,learned)
    efficiency=efficiency_screen(dev,hold,teams,all_rule,learned,coverage) if advanced else None
    add_checklists(teams,rule_json(all_rule),rule_json(learned),efficiency)
    return {"schemaVersion":1,"modelVersion":VERSION,"season":2027,"efficiency":efficiency,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),"automaticPromotion":False,
            "stage":stage,"historicalRule":rule_json(all_rule),"developmentRule":rule_json(learned),
            "allHistory":full,"development":d,"holdout":h,"historicalMatches":sum(t["historicalMatch"] for t in teams),
            "developmentMatches":sum(t["developmentMatch"] for t in teams),"teams":teams,
            "source":{"commit":COMMIT,"regularBlob":FILES["MRegularSeasonCompactResults.csv"],"tournamentBlob":FILES["MNCAATourneyCompactResults.csv"]},
            "policy":"Historical patterns, not elimination or title probabilities. 2003–2025 excluding 2020 (no tournament); no 2026 supplemental main draw. Compare the same elapsed days since the first recorded D-I regular-season game, not March statistics. Minimum four D-I games. Current source excludes unverified division membership and non-D-I opponents; historical compact source contains historical D-I games. Neutral/masked score-only state-space ranking is a separate consistent screen, not Elo 3.0. All-history envelope is descriptive and fits all sampled champions by construction; development rule learned on 2003–12 and tested on 2013–25, with all exceptions shown. Team qualification, injuries, bracket seeds and eligibility not inferred. Current list can change every day."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--ratings",type=Path,required=True);p.add_argument("--games",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--boxes",type=Path);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir)
    raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    tournament=load_games(a.data_dir/"MNCAATourneyCompactResults.csv")
    from .elo_v3_box_historical import download_detailed
    d=build(raw,tournament,read_team_names(a.data_dir),json.loads(a.ratings.read_text()),json.loads(a.games.read_text()),download_detailed() if a.boxes else None,json.loads(a.boxes.read_text()) if a.boxes else None)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Championship contenders:",json.dumps({k:d[k] for k in ("stage","historicalRule","developmentRule","historicalMatches","developmentMatches","holdout","efficiency")}|{"contenders":[{"team":t["team"],"rank":t["rank"],"wins":t["wins"],"losses":t["losses"],"margin":t["margin"],"developmentMatch":t["developmentMatch"],"advancedHistoricalMatch":t.get("advancedHistoricalMatch"),"advancedDevelopmentMatch":t.get("advancedDevelopmentMatch")} for t in d["teams"] if t["historicalMatch"]]}))
if __name__=="__main__":main()
