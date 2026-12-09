"""Evidence-gated unified championship ranking. Index is not a probability."""
from __future__ import annotations
import argparse,json,math,random
from collections import defaultdict,Counter
from datetime import datetime,timezone,date
from pathlib import Path
from .championship_contenders import historical,DEVELOP,HOLDOUT,envelope,profile
from .championship_efficiency import historical_pairs
from .championship_tiers import finalists,loss,summarize,capture_at
from .championship_dna import library,vectors,neighbors,rank_scores
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .history import load_games
from .io import read_team_names
from .download import download_all,COMMIT,FILES

VERSION="championship-confidence-v1"
KEYS=("power","results","efficiency","historicalFit","dna","recentForm")
# Small predefined convex grid; score-only included as an explicit null.
GRID=((1.,0.,0.,0.,0.,0.),(.7,.3,0.,0.,0.,0.),(.7,0.,.3,0.,0.,0.),
      (.7,0.,0.,.3,0.,0.),(.7,0.,0.,0.,.3,0.),(.7,0.,0.,0.,0.,.3),
      (.5,.1,.2,.1,.05,.05),(.4,.1,.25,.1,.1,.05),
      (.4,.15,.15,.1,.1,.1),(.5,0.,.25,0.,.25,0.),(.4,0.,.3,0.,.2,.1))
BASE=GRID[0]

def quality(r,n):return 1.-(r-1)/max(1,n-1)
def qualities(scores,lower=False):
    ranks=rank_scores({k:v if lower else -v for k,v in scores.items()})
    return {k:quality(v["rank"],len(ranks)) for k,v in ranks.items()}

def recent(records):
    """Last five games, including any ties on the boundary date."""
    rows=defaultdict(list)
    for d,h,a,hs,as_ in records:
        rows[h].append((d,hs-as_));rows[a].append((d,as_-hs))
    result={}
    for t,v in rows.items():
        v.sort(reverse=True)
        cutoff=v[min(4,len(v)-1)][0];p=[m for d,m in v if d>=cutoff]
        result[t]={"games":len(p),"margin":sum(p)/len(p)}
    return result

def fit_score(t,rule,erule):
    r,w,m=rule
    hits=[t["rank"]<=r,t["winPct"]>=w-1e-12,t["margin"]>=m-1e-12]
    e=t.get("efficiency")
    if e and erule:hits.extend(e[k]<=v for k,v in erule.items())
    return sum(hits)/len(hits)

def feature_rows(teams,refs,form):
    """Reference seasons exclude target outcomes. All-team cohort preserved."""
    n=len(teams)
    power={t:quality(v["rank"],n) for t,v in teams.items()}
    wins=qualities({t:v["winPct"] for t,v in teams.items()})
    margins=qualities({t:v["margin"] for t,v in teams.items()})
    eff={t:v["efficiency"] for t,v in teams.items() if v.get("efficiency")}
    en=len(eff)
    keys=("adjOffenseRank","adjDefenseRank","adjNetRank")
    effq={t:sum(quality(v[k],en) for k in keys)/3 for t,v in eff.items()}
    champs=[y["teams"][y["championId"]] for y in refs]
    covered=[v["efficiency"] for v in champs if v.get("efficiency")]
    erule={k:max(v[k] for v in covered) for k in (*keys,"scheduleNetRank")} if covered else None
    rule=envelope(refs)
    # Base and advanced analogs each ranked within their observed cohort.
    dna={}
    for adv in (False,True):
        vs=vectors(teams,adv);lib=library(refs,adv)
        if not lib:continue
        w=(1.,)* (6 if adv else 3)
        dist={t:sum(d for d,_ in neighbors(v,lib,w)[:3])/min(3,len(lib)) for t,v in vs.items()}
        dna.update(qualities(dist,True))
    rq=qualities({t:form[t]["margin"] for t in teams if t in form})
    return {t:{"values":[power[t],(wins[t]+margins[t])/2,effq.get(t,power[t]),fit_score(v,rule,erule),
               dna.get(t,power[t]),rq.get(t,power[t])],"boxFallback":t not in eff,"recentGames":form.get(t,{}).get("games",0),
               "recentMargin":form.get(t,{}).get("margin")} for t,v in teams.items()}

def ranked(features,w):
    score={t:sum(a*b for a,b in zip(v["values"],w)) for t,v in features.items()}
    return {t:{"rank":r["rank"],"score":score[t]} for t,r in rank_scores({t:-v for t,v in score.items()}).items()}

def outcome(y,features,w):
    return {"season":y["season"],"championId":y["championId"],"finalFour":y["finalFour"],
       "teamCount":len(y["teams"]),"ranks":ranked(features,w)}

def season_ci(gains):
    rng=random.Random(20271208);n=len(gains)
    samples=sorted(sum(gains[rng.randrange(n)] for _ in range(n))/n for _ in range(1000))
    return [samples[25],samples[974]]

def fit(dev,hold,forms):
    # Leave each development season out of its reference library. Later
    # seasons never tune reference rules, distance, weights or selection.
    d=[(y,feature_rows(y["teams"],[v for v in dev if v["season"]!=y["season"]],forms[y["season"]])) for y in dev]
    h=[(y,feature_rows(y["teams"],dev,forms[y["season"]])) for y in hold]
    def evaluate(rows,w):return [outcome(y,f,w) for y,f in rows]
    trials=[{"weights":list(w),"loss":loss(evaluate(d,w))} for w in GRID]
    best=min(trials,key=lambda v:(v["loss"],GRID.index(tuple(v["weights"]))))
    w=tuple(best["weights"]);base=evaluate(h,BASE);candidate=evaluate(h,w)
    gains=[loss([a])-loss([c]) for a,c in zip(base,candidate)]
    ci=season_ci(gains);gain=loss(base)-loss(candidate)
    gate=bool(w!=BASE and gain>=.001 and ci[0]>0 and sum(v>0 for v in gains)>=7 and capture_at(candidate,50)[0]>=capture_at(base,50)[0])
    return {"developmentGrid":trials,"selectedWeights":list(w),"effectiveWeights":list(w if gate else BASE),"historicalGate":gate,
            "rankLossGain":gain,"seasonBlock95":ci,"positiveSeasons":sum(v>0 for v in gains),
            "holdoutControl":summarize(base,[10,25,50]),"holdoutCandidate":summarize(candidate,[10,25,50]),
            "bySeason":[{"season":y["season"],"gain":v} for y,v in zip(hold,gains)]}

def historical_forms(raw,years):
    return {y:recent((g.day_num,g.winner,g.loser,g.winner_score,g.loser_score) for g in raw[y] if g.day_num<=v["cutoffDay"]) for y,v in years.items()}

def current_form(ratings,source,p):
    stamp=p["stage"]["retrievedAtUtc"];day=p["stage"]["asOf"]
    if ratings.get("mode")!="current" or ratings.get("season")!=2027 or ratings.get("retrievedAtUtc")!=stamp or ratings.get("lastGameDate")!=day or source.get("season")!=2027 or source.get("retrievedAtUtc")!=stamp:raise ValueError("Recent source mismatch")
    names={t["name"]:t for t in ratings["teams"]};di={n:t["teamId"] for n,t in names.items() if t.get("divisionIConfirmed") is True}
    if len(names)!=len(ratings["teams"]) or len(set(di.values()))!=len(di):raise ValueError("Ambiguous team identity")
    if any(di.get(t["team"])!=t["teamId"] for t in p["teams"]):raise ValueError("Profile identity")
    games=source["games"]
    if len(games)!=ratings["regularSeasonGames"] or len({str(g["id"]) for g in games})!=len(games) or max(g["date"] for g in games)!=day:raise ValueError("Recent coverage")
    rows=[]
    for g in games:
        h,a=g["home"],g["away"];hs,as_=g["homeScore"],g["awayScore"]
        if h not in names or a not in names or h==a or g["date"]>day or type(hs) is not int or type(as_) is not int or min(hs,as_)<=0 or hs==as_:raise ValueError("Bad source game")
        if h in di and a in di:rows.append((g["date"],di[h],di[a],hs,as_))
    if len(rows)!=p["stage"]["diGames"]:raise ValueError("D-I coverage mismatch")
    return recent(rows)

def context(path,version,stamp,day):
    if path is None or not path.exists():return {}
    d=json.loads(path.read_text())
    if d.get("modelVersion")!=version or d.get("automaticPromotion") is not False or d.get("sourceRetrievedAtUtc")!=stamp or d.get("asOf")!=day:return {}
    return {t["teamId"]:t for t in d["teams"]}

def build(p,ratings,source,raw,tournaments,names,detail,path=None,vulnerability=None):
    if p.get("modelVersion")!="champion-profile-v1" or p.get("season")!=2027 or p.get("automaticPromotion") is not False:raise ValueError("Wrong profile")
    if p["source"]!={"commit":COMMIT,"regularBlob":FILES["MRegularSeasonCompactResults.csv"],"tournamentBlob":FILES["MNCAATourneyCompactResults.csv"]}:raise ValueError("Historical source mismatch")
    pairs,_=historical_pairs(detail,raw,(*DEVELOP,*HOLDOUT))
    ys=historical(raw,tournaments,names,p["stage"]["elapsedDays"],pairs)
    for y,v in ys.items():
        c,ff=finalists(tournaments[y])
        if c!=v["championId"] or not ff<=set(v["teams"]):raise ValueError("Historical outcome mismatch")
        v["finalFour"]=ff
    dev=[ys[y] for y in DEVELOP];hold=[ys[y] for y in HOLDOUT]
    model=fit(dev,hold,historical_forms(raw,ys))
    teams={t["teamId"]:t for t in p["teams"]}
    if len(teams)!=len(p["teams"]):raise ValueError("Duplicate team ID")
    features=feature_rows(teams,dev,current_form(ratings,source,p))
    w=model["effectiveWeights"];cw=model["selectedWeights"];rank=ranked(features,w);candidate=ranked(features,cw)
    stamp=p["stage"]["retrievedAtUtc"];day=p["stage"]["asOf"]
    paths=context(path,"championship-path-v1",stamp,day);vulns=context(vulnerability,"championship-vulnerability-v1",stamp,day)
    rows=[]
    for tid,t in teams.items():
        a=features[tid];pa=paths.get(tid);vu=vulns.get(tid)
        if pa and pa["team"]!=t["team"]:raise ValueError("Path identity")
        if vu and vu["team"]!=t["team"]:raise ValueError("Vulnerability identity")
        rows.append({"teamId":tid,"team":t["team"],"conference":t.get("conference"),"rank":rank[tid]["rank"],"index":100*rank[tid]["score"],
          "challengerRank":candidate[tid]["rank"],"challengerIndex":100*candidate[tid]["score"],"powerRank":t["rank"],"historicalMatch":t.get("historicalMatch"),
          "advancedHistoricalMatch":t.get("advancedHistoricalMatch"),"boxFallback":a["boxFallback"],"recentGames":a["recentGames"],"recentMargin":a["recentMargin"],
          "components":[{"key":k,"quality":100*v,"weight":z,"contribution":100*v*z,"challengerWeight":cz} for k,v,z,cz in zip(KEYS,a["values"],w,cw)],
          "path":None if not pa else {"seed":pa["seed"],"region":pa["region"],"conditionalTitle":pa["title"]["illustrative"],"drawAdvantage":pa["title"]["drawAdvantage"]},
          "hardestOpponent":None if not vu or not vu["hardestOpponents"] else {k:vu["hardestOpponents"][0][k] for k in ("team","selectedWin")}})
    rows.sort(key=lambda t:(t["rank"],t["team"]))
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"asOf":day,"sourceRetrievedAtUtc":stamp,"elapsedDays":p["stage"]["elapsedDays"],
        "generatedAtUtc":datetime.now(timezone.utc).isoformat(),"source":{**p["source"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
        "developmentSeasons":list(DEVELOP),"holdoutSeasons":list(HOLDOUT),"model":model,"teams":rows,
        "contextCoverage":{"path":sum(t["path"] is not None for t in rows),"vulnerability":sum(t["hardestOpponent"] is not None for t in rows)},
        "policy":"Stage-matched 0–100 weighted index, not championship probability. Power rank, win/margin rank, adjusted efficiency ranks, fraction of development champion profile requirements met, champion similarity and recent D-I margin rank. Earlier development reference seasons exclude target via leave-one-season-out; holdout references only 2003–12. Missing efficiency uses power fallback and base DNA/profile, no forced elimination. Recent last five games includes ties on boundary date; not opponent-adjusted recent margin. Gate requires gain >=.001, positive season-bootstrap lower bound, >=7 improved holdout seasons and no loss in top-50 champion capture; otherwise display power-only control and exploratory challenger. Previously examined holdout seasons, only 12; not independent prospective proof. Path and vulnerability are matching-source context ONLY, not index inputs, because comparable historical projected brackets and matchup summaries are unavailable. No production changes."}

def main():
    a=argparse.ArgumentParser(description=__doc__)
    for k in ("profile","ratings","games","out"):a.add_argument("--"+k,type=Path,required=True)
    for k in ("path","vulnerability"):a.add_argument("--"+k,type=Path)
    a.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p=a.parse_args()
    download_all(p.data_dir);raw,_=read_games((p.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    d=build(*(json.loads(x.read_text()) for x in (p.profile,p.ratings,p.games)),raw,load_games(p.data_dir/"MNCAATourneyCompactResults.csv"),read_team_names(p.data_dir),download_detailed(),p.path,p.vulnerability)
    p.out.parent.mkdir(parents=True,exist_ok=True);p.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Championship confidence:",json.dumps({"asOf":d["asOf"],"model":d["model"],"contextCoverage":d["contextCoverage"],"top10":[{k:t[k] for k in ("team","rank","index","challengerRank","powerRank")} for t in d["teams"][:10]]}))
if __name__=="__main__":main()
