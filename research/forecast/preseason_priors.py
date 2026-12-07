"""Season-boundary skill priors for frozen matchup context. Research only.

No current-season scores, future games, rosters, transfers or recruiting data
are used in constructing preseason estimates. Stable Kaggle IDs only.
"""
from __future__ import annotations
import argparse,json,math
from collections import Counter,defaultdict
from datetime import datetime,timezone
from itertools import product
from pathlib import Path
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .state_space_v2 import Filter,Skill,BASE,INITIAL_SD,historical_row,replay
from .state_space_v2_backtest import compare,metrics
from .matchup_context import CONFIG,TRAIN,SELECT,TEST,season_rows
from .matchup_context_shadow import correction

VERSION="preseason-skill-priors-v1"
DEVELOP=(*TRAIN,*SELECT)
# Previous-season versus three-year, strength and deviation cap. Uncertainty
# policy adds one alternative with explicit historical reliability shrinkage.
GRID=tuple(product((1,3),(.55,.85,1.15),(160.,320.),(False,True)))
BASE_CONFIG=(1,.55,160.,False)
WEIGHTS=(.65,.25,.10)
EARLY_GAMES=5

def clamp(x,a,b):return max(a,min(b,x))

def history_for(raw,years):
    history={}
    for year in sorted(set(years)):
        games=raw.get(year,[])
        if not games or len(games)<3000 or max(g.day_num for g in games)<(120 if year==2020 else 132):
            raise ValueError("Incomplete prior season "+str(year))
        _,ratings=replay(games,BASE)
        count=Counter(t for g in games for t in (g.winner,g.loser))
        history[year]={t:{"rating":v,"games":count[t]} for t,v in ratings.items()}
    return history

def initial_state(history,year,team,config):
    lag_count,strength,cap,reliable=config
    # Require latest historical season; older-only program identities are not
    # assumed continuous. Unknown teams start at league mean and default SD.
    latest=history.get(year-1,{}).get(team)
    if not latest:return 1500.,INITIAL_SD,False
    values=[]
    for lag in range(1,lag_count+1):
        item=history.get(year-lag,{}).get(team)
        if not item:continue
        w=WEIGHTS[lag-1]
        if reliable:
            w*=min(1.,item["games"]/25.)
        if w:values.append((w,clamp(item["rating"]-1500.,-cap,cap),item["games"]))
    if not values:return 1500.,INITIAL_SD,False
    den=sum(w for w,_,_ in values)
    delta=sum(w*v for w,v,_ in values)/den
    sd=INITIAL_SD
    if reliable:
        # Observable prior stability proxy; NOT a roster-continuity metric.
        # Low latest-season coverage or inconsistent historical ratings
        # shrink the mean and permit faster current-season adaptation.
        stability=math.sqrt(sum(w*(v-delta)**2 for w,v,_ in values)/den)
        support=min(1.,latest["games"]/25.)
        delta*=support/(1.+stability/180.)
        sd=clamp(125.+.45*stability+75.*(1.-support),125.,225.)
    return 1500.+strength*delta,sd,True

class PriorFilter(Filter):
    def __init__(self,history,year,config):
        if config not in GRID:raise ValueError("Unapproved prior configuration")
        super().__init__(CONFIG)
        self.history=history;self.year=year;self.prior_config=config
    def state(self,t):
        if t not in self.states:
            mean,sd,known=initial_state(self.history,self.year,t,self.prior_config)
            self.states[t]=Skill(mean,sd**2)
        return self.states[t]

def replay_year(games,pairs,history,year,config):
    if any(g.season!=year for g in games):raise ValueError("Cross-season replay")
    # Baseline uses the original Filter unchanged. Alternative initialization
    # changes only state at first appearance; daily update and features fixed.
    prev={t:v["rating"] for t,v in history[year-1].items()}
    model=None if config==BASE_CONFIG else PriorFilter(history,year,config)
    source=season_rows(games,pairs,prev,True,initial_filter=model)
    by_id={r["id"]:r for r in source}
    groups=defaultdict(list);count=Counter();out=[]
    first=min(g.day_num for g in games)
    for g in games:groups[g.day_num].append(g)
    for day,batch in sorted(groups.items()):
        for g in sorted(batch,key=lambda x:x.contest_id):
            h,a,_,venue=historical_row(g);r=by_id[g.contest_id]
            hp,ap=initial_state(history,year,h,config),initial_state(history,year,a,config)
            out.append({**r,"p":correction(r["p"],r["x"],venue=="neutral")[-1],
                        "homeGames":count[h],"awayGames":count[a],
                        "bothPriors":hp[2] and ap[2],"first30Days":day-first<30})
        for g in batch:count[g.winner]+=1;count[g.loser]+=1
    return out

def early(r):return min(r["homeGames"],r["awayGames"])<EARLY_GAMES
def paired(a,b):
    if len(a)!=len(b) or any(x["id"]!=y["id"] for x,y in zip(a,b)):raise ValueError("Mismatched prior game IDs")
    return compare(a,b)
def subset(a,b,fn):
    return paired([r for r in a if fn(r)],[r for r in b if fn(r)])
def summaries(a,b):
    return {"overall":paired(a,b),"early":subset(a,b,early),
            "established":subset(a,b,lambda r:not early(r)),
            "first30Days":subset(a,b,lambda r:r["first30Days"]),
            "bothPriors":subset(a,b,lambda r:r["bothPriors"]),
            "missingPrior":subset(a,b,lambda r:not r["bothPriors"]),
            "neutral":subset(a,b,lambda r:r["venue"]=="neutral"),
            "listedHome":subset(a,b,lambda r:r["venue"]=="home")}

def evaluate(raw,pairs,coverage):
    years=(*DEVELOP,*TEST)
    for y in years:
        if len(raw.get(y,[]))<3000 or max(g.day_num for g in raw[y])<132:raise ValueError("Incomplete target season")
        if coverage["coverageBySeason"][str(y)]["coverage"]<.90:raise ValueError("Insufficient source box coverage")
    history=history_for(raw,(y-lag for y in years for lag in (1,2,3)))
    def collect(ys,c):return [r for y in ys for r in replay_year(raw[y],pairs[y],history,y,c)]
    dev=[]
    for c in GRID:
        rows=collect(DEVELOP,c);a=metrics(rows);b=metrics([r for r in rows if early(r)])
        dev.append({"config":list(c),"overall":a,"early":b,"objective":.65*b["brier"]+.35*a["brier"]})
    # Selection predeclared on early and all-game Brier, with deterministic
    # ties preferring the exact original control, then less complex prior.
    best=min(dev,key=lambda r:(r["objective"],tuple(r["config"])!=BASE_CONFIG,r["config"][-1],r["config"][:3]))
    chosen=tuple(best["config"])
    simpler=min((r for r in dev if not r["config"][-1]),key=lambda r:(r["objective"],tuple(r["config"])!=BASE_CONFIG,r["config"][:3]))
    simple=tuple(simpler["config"])
    a,b,c=collect(TEST,BASE_CONFIG),collect(TEST,chosen),collect(TEST,simple)
    summary=summaries(a,b)
    by=[{"season":y,**summaries([r for r in a if r["season"]==y],[r for r in b if r["season"]==y])} for y in TEST]
    x,z=summary["early"],summary["overall"]
    gate=bool(chosen!=BASE_CONFIG and x["gain"]>=.002 and x["dateBlock95"] and x["dateBlock95"][0]>0
        and z["gain"]>=0 and z["candidate"]["logLoss"]<=z["baseline"]["logLoss"]
        and z["candidate"]["ece"]<=z["baseline"]["ece"]+.005
        and summary["established"]["gain"]>=-.0005
        and sum(v["early"]["gain"]>0 for v in by)>=4)
    return {"schemaVersion":1,"modelVersion":VERSION,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
            "automaticPromotion":False,"historicalGate":gate,"developmentSeasons":list(DEVELOP),"holdoutSeasons":list(TEST),
            "baselineConfig":list(BASE_CONFIG),"selectedConfig":list(chosen),"simpleConfig":list(simple),
            "development":dev,"holdout":summary,"bySeason":by,"reliabilityAblation":summaries(c,b),
            "source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
            "boxCoverage":coverage,"policy":"Prior seasons only; stable historical Kaggle IDs. Same frozen masked matchup coefficients, current-season dynamics and box profiles. No roster, injury, transfer, recruiting or verified live team joins. Historical seasons previously explored, not blind prospective data. Early means either team has fewer than five earlier games; first30Days is a separate calendar cohort. Reliability is a past-score stability proxy, not personnel continuity. No active model or archive changes."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir)
    raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    pairs,coverage=parse_detail(download_detailed(),raw,(*DEVELOP,*TEST))
    d=evaluate(raw,pairs,coverage)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Preseason prior result:",json.dumps({k:d[k] for k in ("baselineConfig","selectedConfig","simpleConfig","historicalGate","holdout","reliabilityAblation")}))
if __name__=="__main__":main()
