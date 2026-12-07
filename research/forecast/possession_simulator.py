"""Generative, box-derived possession simulator; historical research only.

Models turnovers, two-shot FT trips, 2P/3P attempts, makes and offensive
rebound continuations. No possession-level training data are claimed.
"""
from __future__ import annotations
import argparse,hashlib,json,math
from collections import defaultdict
from dataclasses import dataclass,field
from datetime import datetime,timezone
from pathlib import Path
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .state_space_v2 import historical_row,BASE,replay
from .state_space_v2_backtest import compare
from .shooting_distribution import season_rows,DEVELOP,TEST,forecast,BASELINE,crps
from .matchup_context import season_rows as context_rows
from .matchup_context_shadow import correction

VERSION="possession-simulator-v1"
DRAWS=384
MAX_SHOTS=5
BLENDS=(0.,.25,.5,.75,1.)
# Turnovers/poss, FT attempts/poss, 3PA share, 2P%, 3P%, FT%, OR share.
REFERENCE=(.18,.30,.38,.50,.34,.70,.28)
PRIOR=(350.,350.,250.,200.,200.,150.,150.)
def clamp(x,a,b):return max(a,min(b,x))
def np_module():
    import numpy as np
    return np

@dataclass
class Profile:
    numerator:list=field(default_factory=lambda:[0.]*7)
    denominator:list=field(default_factory=lambda:[0.]*7)
    n:int=0
    def add(self,own,other):
        f,e=own["factors"],own["extras"];o=other["factors"]
        num=(f["tov"],f["fta"],e["fg3a"],f["fgm"]-f["fg3m"],f["fg3m"],e["ftm"],f["orb"])
        den=(own["poss"],own["poss"],f["fga"],f["fga"]-e["fg3a"],e["fg3a"],f["fta"],f["orb"]+o["drb"])
        if any(a<0 or b<0 or (i not in (1,) and a>b) for i,(a,b) in enumerate(zip(num,den))):return
        for i,(a,b) in enumerate(zip(num,den)):self.numerator[i]+=a;self.denominator[i]+=b
        self.n+=1
    def rates(self):
        return [(a+c*p)/(b+c) for a,b,c,p in zip(self.numerator,self.denominator,PRIOR,REFERENCE)]

def matchup(attack,defense):
    a,b=attack.rates(),defense.rates()
    v=[x+y-z for x,y,z in zip(a,b,REFERENCE)]
    bounds=((.07,.35),(.08,.65),(.12,.70),(.30,.70),(.18,.50),(.50,.90),(.10,.48))
    return tuple(clamp(x,*bound) for x,bound in zip(v,bounds))

def simulate_side(rng,n,rates):
    """Each possession is a turnover, FT trip, or field-goal sequence.

    Vectorized independent possession counts are equivalent to sampling
    each exchange under the stated conditional probabilities.
    """
    np=np_module()
    to,fta,three,p2,p3,pft,orb=rates
    turnovers=rng.binomial(n,to)
    remaining=n-turnovers
    ft=rng.binomial(remaining,clamp(fta/max(1e-12,2*(1-to)),0.,.65))
    score=rng.binomial(2*ft,pft)
    live=remaining-ft
    for _ in range(MAX_SHOTS):
        threes=rng.binomial(live,three);twos=live-threes
        m3=rng.binomial(threes,p3);m2=rng.binomial(twos,p2)
        score+=3*m3+2*m2
        live=rng.binomial(live-m3-m2,orb)
    return score

def sample_game(seed,pace,pace_sd,home,away,draws=DRAWS):
    np=np_module()
    rng=np.random.default_rng(seed)
    # Shared tempo creates correlated score variation. Both sides receive
    # the same number of possessions; no observed target-game pace is used.
    n=np.rint(rng.normal(pace,pace_sd,draws)).clip(45,105).astype(int)
    h=simulate_side(rng,n,home);a=simulate_side(rng,n,away)
    return h,a

def empirical_crps(draws,y):
    np=np_module()
    x=np.sort(np.asarray(draws,dtype=float));n=len(x)
    # E|X-y| - .5 E|X-X'|; O(n log n), no quadratic pair matrix.
    return float(np.mean(np.abs(x-y))-np.dot(2*np.arange(n)-n+1,x)/(n*n))

def measure(margin,total,r):
    np=np_module()
    p=(np.count_nonzero(margin>0)+.5*np.count_nonzero(margin==0))/len(margin)
    result={"p":float(clamp(p,.001,.999))}
    for k,v in (("margin",margin),("total",total)):
        q=np.quantile(v,[.05,.25,.75,.95]);actual=r[k]
        result.update({k+"Mean":float(np.mean(v)),k+"CRPS":empirical_crps(v,actual),
            k+"Coverage50":float(q[1]<=actual<=q[2]),k+"Coverage90":float(q[0]<=actual<=q[3]),
            k+"Width90":float(q[3]-q[0])})
    return result

def seed_for(gid):
    return int.from_bytes(hashlib.sha256(("possession-v1:"+gid).encode()).digest()[:8],"big")

def replay_sim(games,pairs,priors):
    np=np_module()
    # Existing analytical mean and both stronger win references are
    # independently date-frozen on the same game identity.
    analytic={r["id"]:r for r in season_rows(games,pairs,priors,True)}
    contexts={r["id"]:r for r in context_rows(games,pairs,priors,True)}
    attack=defaultdict(Profile);allowed=defaultdict(Profile);groups=defaultdict(list)
    pace_n=0;pace_m2=0.;out=[]
    for g in games:groups[g.day_num].append(g)
    for day,batch in sorted(groups.items()):
        pending=[]
        for g in sorted(batch,key=lambda x:x.contest_id):
            h,a,margin,venue=historical_row(g)
            ref=analytic.get(g.contest_id);pair=pairs.get(g.contest_id)
            if ref and min(attack[h].n,attack[a].n)>=3:
                # pace from the independent analytical mean replay, never target box.
                pace=ref["pace"]
                sd=math.sqrt((pace_m2+40*6**2)/(pace_n+40))
                hs,as_=sample_game(seed_for(g.contest_id),pace,clamp(sd,3,12),matchup(attack[h],allowed[a]),matchup(attack[a],allowed[h]))
                m=hs.astype(float)-as_;t=hs.astype(float)+as_
                # Same fixed home scoring adjustment as TunedScore.
                if venue!="neutral":m+=3.5
                raw=measure(m,t,ref)
                # Isolate distribution shape and variability from mean: preserve
                # the analytical mean exactly, retaining simulated deviations.
                centered=measure(m-np.mean(m)+ref["baseMargin"],t-np.mean(t)+ref["baseTotal"],ref)
                c=contexts[g.contest_id]
                pctx=correction(c["p"],c["x"],venue=="neutral")[-1]
                out.append({**ref,"raw":raw,"centered":centered,"context":pctx})
            if pair:
                hb,ab=(pair["winner"],pair["loser"]) if h==g.winner else (pair["loser"],pair["winner"])
                pending.append((h,a,hb,ab,ref))
        for h,a,hb,ab,ref in pending:
            attack[h].add(hb,ab);allowed[a].add(hb,ab)
            attack[a].add(ab,hb);allowed[h].add(ab,hb)
            if ref:
                pace_n+=1;pace_m2+=(hb["poss"]-ref["pace"])**2
    return out

def probability_for(r,name,weight=1.):
    if name=="fixed":return forecast(r,BASELINE)["p"]
    if name=="scaled":return forecast(r,(0.,0.,.85))["p"]
    if name=="context":return r["context"]
    if name=="stateSpace":return r["stateSpace"]
    if name=="blend":return (1-weight)*r["context"]+weight*r["centered"]["p"]
    return r[name]["p"]

def paired(rows,base,candidate,weight=1.):
    return compare([{**r,"p":probability_for(r,base,weight)} for r in rows],
                   [{**r,"p":probability_for(r,candidate,weight)} for r in rows])

def distributions(rows,name):
    sums=defaultdict(float)
    if not rows:return {"games":0}
    for r in rows:
        for k in ("margin","total"):
            if name in ("fixed","scaled"):
                pred=forecast(r,BASELINE if name=="fixed" else (0.,0.,.85));mean,sd=pred[k],pred[k+"SD"]
                err=abs(r[k]-mean)
                s={k+"MAE":err,k+"CRPS":crps(r[k],mean,sd),
                   k+"Coverage50":float(err<=.6744897501960817*sd),
                   k+"Coverage90":float(err<=1.6448536269514722*sd),
                   k+"Width90":2*1.6448536269514722*sd}
            else:
                p=r[name]
                s={k+"MAE":abs(r[k]-p[k+"Mean"]),**{k+v:p[k+v] for v in ("CRPS","Coverage50","Coverage90","Width90")}}
            for key,value in s.items():sums[key]+=value
    return {"games":len(rows),**{k:v/len(rows) for k,v in sums.items()}}

def evaluate(raw,pairs,coverage):
    for year in (2016,*DEVELOP,2020,*TEST):
        games=raw.get(year,[])
        if len(games)<3000 or max(g.day_num for g in games)<(120 if year==2020 else 132):raise ValueError("Incomplete season")
    for y in (*DEVELOP,*TEST):
        if coverage["coverageBySeason"][str(y)]["coverage"]<.90:raise ValueError("Insufficient exact matched detailed coverage")
    priors={y:replay(raw[y],BASE)[1] for y in (2016,2017,2018,2020,2021,2022,2023,2024)}
    rows={y:replay_sim(raw[y],pairs[y],priors[y-1]) for y in (*DEVELOP,*TEST)}
    # Blend selection must not use 2021-25 results. Include zero fallback.
    dev=[r for y in DEVELOP for r in rows[y]]
    objective=lambda w:sum((probability_for(r,"blend",w)-r["y"])**2 for r in dev)/len(dev)+.0005*w*w
    weight=min(BLENDS,key=lambda w:(objective(w),w))
    def summary(sample):
        return {"games":len(sample),"distributions":{k:distributions(sample,k) for k in ("fixed","scaled","raw","centered")},
                "comparisons":{k:paired(sample,a,b,weight) for k,a,b in (
                  ("rawVsFixed","fixed","raw"),("centeredVsFixed","fixed","centered"),
                  ("centeredVsScaled","scaled","centered"),("centeredVsRaw","raw","centered"),
                  ("rawVsContext","context","raw"),("centeredVsContext","context","centered"),
                  ("blendVsContext","context","blend"))}}
    test=[r for y in TEST for r in rows[y]];overall=summary(test)
    by=[{"season":y,**summary(rows[y])} for y in TEST]
    x=overall["comparisons"]["blendVsContext"]
    gate=bool(weight>0 and x["gain"]>=.001 and x["dateBlock95"] and x["dateBlock95"][0]>0
              and x["candidate"]["logLoss"]<=x["baseline"]["logLoss"]
              and x["candidate"]["ece"]<=x["baseline"]["ece"]+.005
              and sum(r["comparisons"]["blendVsContext"]["gain"]>0 for r in by)>=4)
    ds=overall["distributions"];c=ds["centered"];a=ds["fixed"]
    score_gate=bool(c["marginCRPS"]<=a["marginCRPS"] and c["totalCRPS"]<=a["totalCRPS"] and
                    abs(c["marginCoverage90"]-.9)<=.05 and abs(c["totalCoverage90"]-.9)<=.05)
    return {"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
            "drawsPerGame":DRAWS,"developmentSeasons":list(DEVELOP),"holdoutSeasons":list(TEST),"blendWeight":weight,
            "developmentWeights":[{"weight":w,"objective":objective(w)} for w in BLENDS],
            "holdout":overall,"bySeason":by,"winGate":gate,"scoreGate":score_gate,"historicalGate":gate and score_gate,
            "source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},"boxCoverage":coverage,
            "policy":"Box-derived synthetic possessions, NOT observed play-by-play. Shared sampled pace, turnovers, two-shot FT trips, 2P/3P makes and capped offensive-rebound continuations. No clock, foul trouble, substitutions, overtime or explicit late-game strategy; ties split for win probabilities. Historical scores include overtime, which is not separately modeled. Raw and recentered scores share simulation draws; recentering preserves analytical means but is not a discrete physical score process. Fixed 384 draws give Monte Carlo noise; stable event seeds, no selection on holdouts. Historical seasons previously examined; no live claims or automatic promotion."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));a=p.parse_args()
    download_all(a.data_dir)
    raw,_=read_games((a.data_dir/"MRegularSeasonCompactResults.csv").read_bytes())
    pairs,coverage=parse_detail(download_detailed(),raw,(*DEVELOP,*TEST))
    result=evaluate(raw,pairs,coverage)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("Possession simulation:",json.dumps({k:result[k] for k in ("drawsPerGame","blendWeight","winGate","scoreGate","holdout")}))
if __name__=="__main__":main()
