"""Date-frozen score distribution ablation: shot mix and heteroscedastic residuals.

This is an analytic moment approximation, not a possession simulator. All
configurations selected on development years, no production or ledger writes.
"""
from __future__ import annotations
import argparse,json,math
from collections import defaultdict
from dataclasses import dataclass,field
from datetime import datetime,timezone
from itertools import product
from pathlib import Path
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .state_space_v2 import historical_row,BASE,replay
from .state_space_v2_backtest import compare
from .march_score_v2 import TunedScore,probability
from .matchup_context import season_rows,TRAIN,SELECT,TEST
from .matchup_context_shadow import correction

VERSION="shooting-distribution-v1"
# Convex weight on shot expectation, variance weight, global SD multiplier.
GRID=tuple(product((0.,.25,.5),(0.,.5,1.),(.85,1.,1.15)))
BASELINE=(0.,0.,1.)
DEVELOP=(*TRAIN,*SELECT)
Z90=1.6448536269514722
Z50=.6744897501960817
# Makes and attempts for 2s, 3s and free throws, per possession.
PRIOR_P=(.50,.34,.70)
PRIOR_RATE=(.54,.33,.30)

def clamp(v,lo,hi):return min(hi,max(lo,v))
def shots(box):
    f,e=box["factors"],box["extras"]
    attempts=(f["fga"]-e["fg3a"],e["fg3a"],f["fta"])
    made=(f["fgm"]-f["fg3m"],f["fg3m"],e["ftm"])
    if any(not 0<=k<=n for k,n in zip(made,attempts)):return None
    return made,attempts,box["poss"]

@dataclass
class ShotState:
    makes:list=field(default_factory=lambda:[0.,0.,0.])
    attempts:list=field(default_factory=lambda:[0.,0.,0.])
    poss:float=0.
    games:int=0
    def add(self,obs):
        made,attempts,poss=obs
        for i in range(3):self.makes[i]+=made[i];self.attempts[i]+=attempts[i]
        self.poss+=poss;self.games+=1
    def rates(self):
        # Beta posterior mean and per-possession attempt intensity shrinkage.
        p=[(m+100*q)/(n+100) for m,n,q in zip(self.makes,self.attempts,PRIOR_P)]
        rate=[(n+350*q)/(self.poss+350) for n,q in zip(self.attempts,PRIOR_RATE)]
        return p,rate

@dataclass
class Residual:
    n:int=0
    m2:float=0.
    t2:float=0.
    shot:float=0.
    def add(self,m,t,s):
        self.n+=1;self.m2+=m*m;self.t2+=t*t;self.shot+=s
    def variance(self,global_m,global_t):
        return ((self.m2+12*global_m)/(self.n+12),(self.t2+12*global_t)/(self.n+12))

def shot_moments(attack,allowed,pace):
    p,r=attack.rates();q,s=allowed.rates()
    # Opponent defense and own offense each enter with regularized offsets
    # around the reference shooting percentage/attempt intensity.
    mean=var=0.
    for k,weight in enumerate((2,3,1)):
        prob=clamp(p[k]+q[k]-PRIOR_P[k],.12,.88)
        rate=clamp(r[k]+s[k]-PRIOR_RATE[k],.05,1.15)
        n=pace*rate
        mean+=weight*n*prob
        # Conditional binomial scoring variance at expected attempt count.
        # Attempt-volume, opponent dependence and overtime are not simulated.
        var+=weight**2*n*prob*(1-prob)
    return mean,var

def season_rows(games,pairs,priors,masked=False):
    attack=defaultdict(ShotState);allowed=defaultdict(ShotState);resid=defaultdict(Residual)
    score=TunedScore();grouped=defaultdict(list);out=[];league=Residual()
    context={r["id"]:r for r in season_rows_context(games,pairs,priors,masked)}
    for g in games:grouped[g.day_num].append(g)
    for day,batch in sorted(grouped.items()):
        pending=[];box_updates=[];score_games=[];score_boxes={}
        for g in sorted(batch,key=lambda g:g.contest_id):
            h,a,margin,venue=historical_row(g)
            hs,as_=(g.winner_score,g.loser_score) if h==g.winner else (g.loser_score,g.winner_score)
            pair=pairs.get(g.contest_id)
            if pair:
                hb,ab=(pair["winner"],pair["loser"]) if h==g.winner else (pair["loser"],pair["winner"])
                hp,ap=shots(hb),shots(ab)
                if hp is not None and ap is not None:
                    box_updates.append((h,a,hp,ap))
                    score_boxes[g.contest_id]={"homeBox":hb,"awayBox":ab}
            score_games.append({"id":g.contest_id,"home":h,"away":a,"homeScore":hs,"awayScore":as_})
            base=score.predict(h,a,venue=="neutral")
            if base is None or min(attack[h].games,attack[a].games)<3:continue
            pace=base["pace"]
            hm,hv=shot_moments(attack[h],allowed[a],pace)
            am,av=shot_moments(attack[a],allowed[h],pace)
            venue_points=0. if venue=="neutral" else 1.75
            sm=hm-am+2*venue_points;st=hm+am
            # Prior residual moments of the *fixed score mean*, with
            # per-team shrinkage. No actual current-game box used in forecast.
            gv_m=(league.m2+40*15**2)/(league.n+40)
            gv_t=(league.t2+40*19**2)/(league.n+40)
            hmv,htv=resid[h].variance(gv_m,gv_t)
            amv,atv=resid[a].variance(gv_m,gv_t)
            shot_ref=(league.shot+40*100)/(league.n+40)
            ratio=clamp((hv+av)/shot_ref,.5,1.8)
            # Blend residual heterogeneity and conditional shot variance;
            # common pace effects live in empirical total residuals.
            vm=clamp((hmv+amv)/2*(.5+.5*ratio),64,1600)
            vt=clamp((htv+atv)/2*(.5+.5*ratio),64,1600)
            c=context[g.contest_id]
            p_context=correction(c["p"],c["x"],venue=="neutral")[-1] if masked else c["p"]
            row={"id":g.contest_id,"season":g.season,"day":day,"venue":venue,"y":int(margin>0),
                 "margin":margin,"total":hs+as_,"pace":pace,"baseMargin":base["margin"],"baseTotal":base["total"],
                 "baseMS":base["marginSigma"],"baseTS":base["totalSigma"],"shotMargin":sm,"shotTotal":st,
                 "adaptiveMV":vm,"adaptiveTV":vt,"stateSpace":c["p"],"context":p_context}
            out.append(row)
            # In masked training no home designation enters residual observations.
            control=score.predict(h,a,True) if masked else base
            pending.append((h,a,margin-control["margin"],hs+as_-control["total"],hv+av))
        for h,a,m,t,s in pending:
            league.add(m,t,s)
            resid[h].add(m,t,s);resid[a].add(-m,t,s)
        for h,a,hp,ap in box_updates:
            attack[h].add(hp);allowed[a].add(hp)
            attack[a].add(ap);allowed[h].add(ap)
        score.update_day(score_games,score_boxes)
    return out

# Alias keeps the score replay separate from the established context replay.
from .matchup_context import season_rows as season_rows_context

def forecast(r,config):
    w,v,scale=config
    margin=(1-w)*r["baseMargin"]+w*r["shotMargin"]
    total=(1-w)*r["baseTotal"]+w*r["shotTotal"]
    ms=scale*math.sqrt((1-v)*r["baseMS"]**2+v*r["adaptiveMV"])
    ts=scale*math.sqrt((1-v)*r["baseTS"]**2+v*r["adaptiveTV"])
    return {"margin":margin,"total":total,"marginSD":ms,"totalSD":ts,"p":probability(margin,ms)}

def crps(y,mean,sd):
    z=(y-mean)/sd
    cdf=.5*(1+math.erf(z/math.sqrt(2)))
    return sd*(z*(2*cdf-1)+2*math.exp(-z*z/2)/math.sqrt(2*math.pi)-1/math.sqrt(math.pi))

def score_metrics(rows,config):
    sums=defaultdict(float);n=len(rows)
    if not n:return {"games":0}
    for r in rows:
        p=forecast(r,config);sums["brier"]+=(p["p"]-r["y"])**2
        sums["logLoss"]-=math.log(p["p"] if r["y"] else 1-p["p"])
        for k in ("margin","total"):
            err=abs(r[k]-p[k]);sd=p[k+"SD"]
            sums[k+"MAE"]+=err;sums[k+"CRPS"]+=crps(r[k],p[k],sd)
            sums[k+"Coverage50"]+=err<=Z50*sd;sums[k+"Coverage90"]+=err<=Z90*sd
            sums[k+"Width90"]+=2*Z90*sd
    return {"games":n,**{k:v/n for k,v in sums.items()}}

def comparison(rows,c,baseline=BASELINE):
    a=[{**r,"p":forecast(r,baseline)["p"]} for r in rows]
    b=[{**r,"p":forecast(r,c)["p"]} for r in rows]
    return compare(a,b)

def reference(rows,c,key):
    return compare([{**r,"p":r[key]} for r in rows],[{**r,"p":forecast(r,c)["p"]} for r in rows])

def evaluate(raw,pairs,coverage):
    for year in (2016,*DEVELOP,2020,*TEST):
        games=raw.get(year,[])
        if len(games)<3000 or max(g.day_num for g in games)<(120 if year==2020 else 132):raise ValueError("Incomplete season")
    for year in (*DEVELOP,*TEST):
        if coverage["coverageBySeason"][str(year)]["coverage"]<.90:raise ValueError("Insufficient box coverage")
    priors={y:replay(raw[y],BASE)[1] for y in (2016,2017,2018,2020,2021,2022,2023,2024)}
    regimes={}
    for masked in (False,True):
        def get(years):return [r for y in years for r in season_rows(raw[y],pairs[y],priors[y-1],masked)]
        dev=get(DEVELOP);test=get(TEST)
        # Score-distribution objective: proper win Brier plus normalized
        # margin/total CRPS. Fixed normalization, no holdout tuning.
        candidates=[]
        for c in GRID:
            s=score_metrics(dev,c)
            objective=s["brier"]+.1*s["marginCRPS"]/15+.1*s["totalCRPS"]/19
            candidates.append({"config":list(c),"metrics":s,"objective":objective})
        chosen=tuple(min(candidates,key=lambda x:(x["objective"],x["config"]))["config"])
        def summarize(rows):
            return {"games":len(rows),"fixed":score_metrics(rows,BASELINE),"selected":score_metrics(rows,chosen),
                    "winComparison":comparison(rows,chosen),"varianceOnly":comparison(rows,(0.,chosen[1],chosen[2])),
                    "meanOnly":comparison(rows,(chosen[0],0.,1.)),
                    "incrementalVariance":comparison(rows,chosen,(chosen[0],0.,1.)),
                    "stateSpaceReference":reference(rows,chosen,"stateSpace"),
                    "contextReference":reference(rows,chosen,"context") if masked else None}
        overall=summarize(test);by=[{"season":y,**summarize([r for r in test if r["season"]==y])} for y in TEST]
        a,z=overall["fixed"],overall["selected"];c=overall["winComparison"]
        gate=bool(c["gain"]>=.001 and c["dateBlock95"] and c["dateBlock95"][0]>0 and z["logLoss"]<=a["logLoss"]
            and z["marginCRPS"]<=a["marginCRPS"] and z["totalCRPS"]<=a["totalCRPS"]
            and abs(z["marginCoverage90"]-.9)<=.05 and abs(z["totalCoverage90"]-.9)<=.05
            and sum(x["winComparison"]["gain"]>0 for x in by)>=4)
        regimes["masked" if masked else "known"]={"selectedConfig":list(chosen),"development":candidates,"holdout":overall,"bySeason":by,"historicalGate":gate}
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
            "developmentSeasons":list(DEVELOP),"holdoutSeasons":list(TEST),"regimes":regimes,"historicalGate":all(v["historicalGate"] for v in regimes.values()),
            "source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},"boxCoverage":coverage,
            "policy":"Historical previously explored seasons, not original predictions. Common cohort requires three prior accepted boxes per side; every mean and variance uses prior dates only. Normal margin and total are separate marginal distributions, not a joint score simulator. Binomial moments use expected attempt counts; correlations and pace effects approximated by shrunk observed score residuals. Historical possessions estimated, no player, injury, actual travel or overtime forecasts. State-Space/context references are same-cohort win probabilities, not score baselines. Passing historical gate does not promote."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir)
    raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    pairs,coverage=parse_detail(download_detailed(),raw,(*DEVELOP,*TEST))
    d=evaluate(raw,pairs,coverage)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Shooting distribution:",json.dumps({k:{"config":v["selectedConfig"],"gate":v["historicalGate"],"holdout":v["holdout"]} for k,v in d["regimes"].items()}))
if __name__=="__main__":main()
