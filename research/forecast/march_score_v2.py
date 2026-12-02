"""Versioned possession-score challenger with a small, bounded parameter grid.

No changes to ScoreDistribution v1 or public forecasting inputs. All state
and residual moments are frozen at start of day; historical fitting selects
one parameter set on 2025 only and checks it on the already-explored 2026.
"""
from __future__ import annotations
import hashlib,json,math
from collections import defaultdict
from datetime import datetime

VERSION="march-score-optimized-v1"
GRID=tuple((shrink,memory,scale,blend)
           for shrink in (175.,350.,700.)
           for memory in (.35,.65,1.)
           for scale in (.85,1.,1.15)
           for blend in (0.,.15,.30,.45))
DEFAULT=(350.,.65,1.,0.)

def config_id(config):
    return hashlib.sha256(json.dumps(list(config),separators=(",",":")).encode()).hexdigest()[:16]

def config_tuple(config):
    x=tuple(config)
    if x not in GRID:
        raise ValueError("Unapproved score candidate configuration")
    return x

def valid_config(report):
    if not isinstance(report,dict) or report.get("schemaVersion")!=1 or report.get("status")!="ready" or report.get("modelVersion")!=VERSION:
        raise ValueError("Missing completed score optimization")
    if report.get("selectionSeason")!=2025 or report.get("checkSeason")!=2026 or report.get("automaticPromotion") is not False:
        raise ValueError("Unapproved score selection policy")
    config=config_tuple(report["selectedConfig"])
    if report.get("configId")!=config_id(config) or report.get("prospectiveEligible") is not True:
        raise ValueError("Configuration failed historical research gate")
    return config

def probability(margin,sigma):
    return max(.001,min(.999,.5*(1+math.erf(margin/(math.sqrt(2)*sigma)))))

class TunedScore:
    def __init__(self,shrink=350.,memory=.65):
        if shrink not in (175.,350.,700.) or memory not in (.35,.65,1.):
            raise ValueError("Invalid regularization")
        self.shrink=shrink;self.memory=memory
        self.state=defaultdict(lambda:[0.,0.,70.,0.,0])
        self.n=0;self.margin_squares=0.;self.total_squares=0.
        self.league_points=0.;self.league_poss=0.

    def predict(self,h,a,neutral,scale=1.):
        x,y=self.state[h],self.state[a]
        if min(x[4],y[4])<3:return None
        league=(100*700+self.league_points*100)/(700+self.league_poss)
        pace=(70*6+x[2]*x[4]+y[2]*y[4])/(6+x[4]+y[4])
        venue=0 if neutral else 1.75
        hp=round(max(20.,min(160.,(league+x[0]-y[1])*pace/100+venue)),2)
        ap=round(max(20.,min(160.,(league+y[0]-x[1])*pace/100-venue)),2)
        margin,total=round(hp-ap,2),round(hp+ap,2)
        ms=max(8.,min(40.,math.sqrt((40*15**2+self.margin_squares)/(40+self.n))))*scale
        ts=max(8.,min(40.,math.sqrt((40*19**2+self.total_squares)/(40+self.n))))
        ms,ts=round(ms,4),round(ts,4)
        return {"home":hp,"away":ap,"margin":margin,"total":total,"pace":round(pace,2),
                "marginSigma":ms,"totalSigma":ts,"scoreProbability":round(probability(margin,ms),7),
                "priorResidualGames":self.n,"homePriorBoxes":x[4],"awayPriorBoxes":y[4]}

    def update_day(self,games,boxes):
        obs=defaultdict(list);errors=[]
        league=(100*700+self.league_points*100)/(700+self.league_poss)
        for g in sorted(games,key=lambda g:str(g["id"])):
            h,a=g["home"],g["away"]
            pred=self.predict(h,a,True)
            if pred:
                errors.append(((g["homeScore"]-g["awayScore"]-pred["margin"])**2,
                               (g["homeScore"]+g["awayScore"]-pred["total"])**2))
            b=boxes.get(str(g["id"]))
            if b:
                for t,o,side in ((h,a,"homeBox"),(a,h,"awayBox")):
                    box=b[side];poss,off,defence=(float(box[k]) for k in ("poss","off","def"))
                    if not (30<=poss<=180 and 25<=off<=250 and 25<=defence<=250):
                        raise ValueError("Invalid matched possessions")
                    obs[t].append((off-league+self.state[o][1],league-defence+self.state[o][0],poss,off))
        self.margin_squares+=sum(e[0] for e in errors)
        self.total_squares+=sum(e[1] for e in errors);self.n+=len(errors)
        for t,values in obs.items():
            s=self.state[t];weight=sum(v[2] for v in values)
            gain=weight/(weight+self.shrink+self.memory*s[3])
            for j in (0,1):
                s[j]+=gain*(sum(v[j]*v[2] for v in values)/weight-s[j])
            s[2]=(s[2]*s[4]+weight)/(s[4]+len(values))
            s[3]+=weight;s[4]+=len(values)
            self.league_points+=sum(v[3]*v[2]/100 for v in values);self.league_poss+=weight

def blend_probability(score,carry,weight):
    if not all(type(p) in (float,int) and math.isfinite(p) and 0<p<1 for p in (score,carry)):
        raise ValueError("Invalid expert probability")
    if weight not in (0.,.15,.30,.45):raise ValueError("Unapproved weight")
    return round((1-weight)*score+weight*carry,7)

def make_receipt(model,config,home,away,neutral,carry,day,trained_through,source_stamp):
    shrink,memory,scale,weight=config_tuple(config)
    if not trained_through or trained_through>=day:return None
    p=model.predict(home,away,neutral,scale)
    if p is None or carry is None:return None
    return {"modelVersion":VERSION,"configId":config_id(config),"config":list(config),
            "ratingRetrievedAtUtc":source_stamp,"cutoffExclusive":day,"trainedThroughDate":trained_through,
            "score":p,"carryoverProbability":carry,"homeWinProbability":blend_probability(p["scoreProbability"],carry,weight),
            "automaticPromotion":False}

def validate_receipt(item,march,pred,snap):
    if not isinstance(item,dict) or item.get("modelVersion")!=VERSION or item.get("automaticPromotion") is not False:
        raise ValueError("Invalid optimized model metadata")
    config=config_tuple(item["config"])
    if item.get("configId")!=config_id(config):
        raise ValueError("Invalid optimized configuration fingerprint")
    if item["ratingRetrievedAtUtc"]!=snap["ratingRetrievedAtUtc"] or item["cutoffExclusive"]!=pred["scheduledEasternDate"]:
        raise ValueError("Optimized shadow source mismatch")
    trained=item["trainedThroughDate"]
    if not trained or trained>=pred["scheduledEasternDate"] or trained!=march["trainedThroughDate"]:
        raise ValueError("Optimized score used future source")
    if item["carryoverProbability"]!=march["probabilities"].get("carryover"):
        raise ValueError("Optimized score must use frozen same-capture carryover")
    score=item["score"]
    if any(type(score.get(k)) not in (int,float) or not math.isfinite(score[k]) for k in ("home","away","margin","total","pace","marginSigma","totalSigma","scoreProbability")):
        raise ValueError("Invalid optimized score receipt")
    if not (0<score["home"]<200 and 0<score["away"]<200 and 30<=score["pace"]<=180
            and score["marginSigma"]>0 and score["totalSigma"]>0
            and abs(score["home"]-score["away"]-score["margin"])<.11
            and abs(score["home"]+score["away"]-score["total"])<.11
            and min(score["homePriorBoxes"],score["awayPriorBoxes"])>=3):
        raise ValueError("Optimized score arithmetic")
    if abs(probability(score["margin"],score["marginSigma"])-score["scoreProbability"])>1e-6:
        raise ValueError("Optimized score probability cannot be reproduced")
    if abs(blend_probability(score["scoreProbability"],item["carryoverProbability"],config[3])-item["homeWinProbability"])>1e-7:
        raise ValueError("Optimized blended probability cannot be reproduced")
