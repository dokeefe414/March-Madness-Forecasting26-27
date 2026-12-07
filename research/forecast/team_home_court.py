"""Regularized team-specific listed-home effect using prior-date residuals.

Not an arena/crowd causal estimate. Uses a fixed parallel skill filter as
an opponent-adjusted reference; unknown and neutral games never contribute
home effect observations. No test-year future results or guessed venues.
"""
from __future__ import annotations
import math
from collections import defaultdict
from .state_space_v2 import Filter,MARGIN_SCALE,historical_row

VERSION="team-home-court-v1"
CONFIG=(75.,18.,225.,.55,0.)
SHRINKAGES=(8.,20.,40.,80.)
LIMIT=60.
MIN_OBS=3

class TeamHomeFilter(Filter):
    def __init__(self,c,priors=None,shrinkage=20.):
        super().__init__(c,priors)
        if shrinkage not in SHRINKAGES:raise ValueError("Unrecognized shrinkage")
        self.shrinkage=shrinkage
        self.reference=Filter(c,priors)
        self.home_count=defaultdict(int)
        self.home_residual=defaultdict(float)
    def home_advantage(self,t):
        n=self.home_count[t]
        if n<MIN_OBS:return self.c[0]
        return self.c[0]+max(-LIMIT,min(LIMIT,self.home_residual[t]/(self.shrinkage+n)))
    def update_day(self,rows):
        rows=list(rows);new=defaultdict(list)
        for h,a,m,v in rows:
            if v not in ("home","away"):continue
            t,o,margin=(h,a,m) if v=="home" else (a,h,-m)
            x,y=self.reference.state(t),self.reference.state(o)
            residual=max(-400.,min(400.,MARGIN_SCALE*margin))-(x.mean-y.mean)-self.c[0]
            new[t].append(max(-250.,min(250.,residual)))
        # Prediction and skill update use old effects, then reveal new data.
        super().update_day(rows)
        self.reference.update_day(rows)
        for t,values in new.items():
            self.home_count[t]+=len(values)
            self.home_residual[t]+=sum(values)

def historical_replay(games,priors,shrinkage=None,masked=False):
    model=Filter(CONFIG,priors) if shrinkage is None else TeamHomeFilter(CONFIG,priors,shrinkage)
    batches=defaultdict(list);out=[]
    for g in games:batches[g.day_num].append(g)
    for day,gs in sorted(batches.items()):
        games=sorted(gs,key=lambda g:(min(g.winner,g.loser),max(g.winner,g.loser),g.winner_score,g.loser_score))
        rows=[historical_row(g) for g in games]
        for g,(h,a,m,v) in zip(games,rows):
            out.append({"season":g.season,"day":day,"venue":v,"y":int(m>0),"p":model.predict(h,a,v)})
        # Deterministic venue masking independent of outcome and orientation.
        # About half of training observations retain their venue.
        train=[(h,a,m,"unknown" if masked and (min(h,a)*31+max(h,a)*17+day)%2==0 else v) for h,a,m,v in rows]
        model.update_day(train)
    return out
