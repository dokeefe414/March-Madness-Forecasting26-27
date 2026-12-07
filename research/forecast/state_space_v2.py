"""Venue-aware diagonal Gaussian skill filter; chronological research only.

Historical WLoc supplies venue for both observation and forecast. Live
training uses explicit matching settled venue receipts or unknown venue;
unknown is zero mean with extra variance, NOT a claim of neutral venue.
"""
from __future__ import annotations
import math
from collections import defaultdict,Counter
from dataclasses import dataclass,field
from itertools import product

VERSION="venue-state-space-v2"
# Fixed grid: 2*2*2*2*2 = 32 settings. All selection on development only.
GRID=tuple(product((50.,75.),(12.,18.),(225.,300.),(0.,.55),(0.,1.)))
# home Elo, process SD, observation SD, prior scale, uncertainty adjustment
BASE=(65.,18.,250.,0.,0.)
MARGIN_SCALE=18.
INITIAL_SD=150.
UNKNOWN_VENUE_SD=65.
def config_valid(c):
    return tuple(c) in GRID or tuple(c)==BASE

@dataclass
class Skill:
    mean:float=1500.
    variance:float=INITIAL_SD**2
    games:int=0
    innovations:list=field(default_factory=list)

def probability(h,a,venue,c,home_override=None):
    home,_,_,_,unc=c
    if home_override is not None:home=home_override
    # Logistic-normal moment approximation; uncertainty about skill shrinks
    # confidence without changing the expected winner or neutral symmetry.
    scale=400.*math.sqrt(1+unc*(math.log(10)/400)**2*(h.variance+a.variance)/ (math.pi**2/3))
    gap=h.mean-a.mean+(home if venue=="home" else -home if venue=="away" else 0.)
    return 1/(1+10**(-gap/scale))

class Filter:
    def __init__(self,c,priors=None,adaptive=True,legacy=False):
        if not config_valid(c):raise ValueError("Unsupported config")
        self.c=tuple(c);self.priors=priors or {};self.states={}
        self.adaptive=adaptive;self.legacy=legacy
    def state(self,t):
        if t not in self.states:
            p=self.priors.get(t,1500.)
            if not math.isfinite(p):raise ValueError("Invalid prior")
            self.states[t]=Skill(1500+self.c[3]*max(-160.,min(160.,p-1500)))
        return self.states[t]
    def home_advantage(self,t):
        return self.c[0]
    def predict(self,h,a,venue):
        if h==a or venue not in ("home","away","neutral","unknown"):raise ValueError("Invalid matchup")
        return probability(self.state(h),self.state(a),venue,self.c,self.home_advantage(a if venue=="away" else h))
    def update_day(self,rows):
        home,q,obs,_,_=self.c
        # Frozen-state observations, precision-weighted diagonal approximation
        # for rare same-day repeated teams. No within-day update leakage.
        steps=defaultdict(list)
        for h,a,margin,venue in rows:
            if h==a or not math.isfinite(margin) or margin==0 or venue not in ("home","away","neutral","unknown"):raise ValueError("Invalid game")
            x,y=self.state(h),self.state(a)
            def var(s):
                last=s.innovations[-3:]
                watch=self.adaptive and (sum(v>=.8 for v in last)>=2 or sum(v<=-.8 for v in last)>=2)
                return s.variance+q*q*(2.5 if watch else 1.)
            vx,vy=var(x),var(y)
            advantage=self.home_advantage(h) if venue=="home" else -self.home_advantage(a) if venue=="away" else 0.
            if self.legacy:
                # Existing model assumes listed-home advantage on every
                # observation, including neutral. Historical neutral rows
                # lack source-listed orientation: fixed ID orientation proxy.
                advantage=home
            residual=max(-400.,min(400.,MARGIN_SCALE*margin))-advantage-(x.mean-y.mean)
            noise=obs**2+(UNKNOWN_VENUE_SD**2 if venue=="unknown" and not self.legacy else 0.)
            s=vx+vy+noise
            for t,v,sign in ((h,vx,1),(a,vy,-1)):
                steps[t].append((sign*v/s*residual,max(250.,v*(1-v/s)),sign*residual/math.sqrt(s)))
        for t,updates in steps.items():
            state=self.state(t);n=len(updates)
            # Repeated same-day observations are conservatively averaged, not
            # assumed independent. Preserve the single-game Kalman recursion.
            state.mean+=sum(v[0] for v in updates)/n
            state.variance=sum(v[1] for v in updates)/n
            state.games+=n
            state.innovations=(state.innovations+[v[2] for v in updates])[-3:]

def historical_row(g):
    if g.winner_location=="H":return g.winner,g.loser,g.winner_score-g.loser_score,"home"
    if g.winner_location=="A":return g.loser,g.winner,g.loser_score-g.winner_score,"home"
    if g.winner_location!="N":raise ValueError("Unknown historical WLoc")
    h,a=sorted((g.winner,g.loser))
    return h,a,(g.winner_score-g.loser_score)*(1 if h==g.winner else -1),"neutral"

def replay(games,c,priors=None,masked=False,legacy=False):
    model=Filter(c,priors,legacy=legacy);batches=defaultdict(list);out=[]
    for g in games:batches[g.day_num].append(g)
    for day,batch in sorted(batches.items()):
        rows=[historical_row(g) for g in sorted(batch,key=lambda g:(min(g.winner,g.loser),max(g.winner,g.loser),g.winner_score,g.loser_score))]
        for g,(h,a,m,v) in zip(sorted(batch,key=lambda g:(min(g.winner,g.loser),max(g.winner,g.loser),g.winner_score,g.loser_score)),rows):
            out.append({"date":str(day),"day":day,"venue":v,"y":int(m>0),"p":model.predict(h,a,v),"season":g.season,
                        "priorBoth":h in model.priors and a in model.priors})
        model.update_day([(h,a,m,"unknown" if masked else v) for h,a,m,v in rows])
    return out,{t:s.mean for t,s in model.states.items()}

def known_venues(rows,captured):
    """Match prior independently settled first picks by day, pair AND score.
    Scheduled venue is the frozen ESPN designation, not physical arena proof.
    Conflicting evidence is withheld. No later settlement enters training.
    """
    result={};bad=set()
    for r in rows:
        if r["settled"]>=captured or r["at"]>=captured:continue
        if type(r["neutral"]) is not bool:continue
        key=(r["date"],r["home"],r["away"],r["h"],r["a"])
        rev=(r["date"],r["away"],r["home"],r["a"],r["h"])
        venue="neutral" if r["neutral"] else "home"
        for k,v in ((key,venue),(rev,"neutral" if venue=="neutral" else "away")):
            if k in result and result[k]!=v:bad.add(k)
            result[k]=v
    return {k:v for k,v in result.items() if k not in bad}

def live_fit(records,priors,rows,day,captured,c,model_factory=Filter):
    model=model_factory(c,priors);grouped=defaultdict(list);counts=Counter()
    venues=known_venues(rows,captured)
    for g in records:
        if g["date"]>=day:continue
        h,a,hs,as_=g["home"],g["away"],g["homeScore"],g["awayScore"]
        v=venues.get((g["date"],h,a,hs,as_),"unknown")
        grouped[g["date"]].append((h,a,hs-as_,v));counts[v]+=1
    for _,batch in sorted(grouped.items()):model.update_day(sorted(batch))
    return model,dict(counts),max(grouped,default=None)
