"""Optional March 2027 pretipoff shadows. All statistics frozen before forecast day."""
from __future__ import annotations
import math
from collections import defaultdict,Counter
from datetime import date
from .elo_v3_shadow import Elo3Pregame
from .elo_v3 import replay,probability
from .elo_v2 import Elo2Engine
from .core import matchup_probability
from .march_forward import VERSION,stamp,learned_ensemble,validate_research
from .march_score_v2 import TunedScore,make_receipt,valid_config
from .march_responsive_shadow import DISPLAY_CONFIG,make_receipt as responsive_receipt
from .live_calibration import choose as choose_calibration,receipt as calibration_receipt
from .state_space_v2_shadow import fit as fit_ss2,make_receipt as ss2_receipt
from .matchup_context_shadow import build as fit_context,receipt as context_receipt

def _normal(margin,sigma):
    return max(.001,min(.999,.5*(1+math.erf(margin/(math.sqrt(2)*sigma)))))

class ScoreDistribution:
    """Opponent-adjusted per-possession scoring with past-only residual variance.

    A date batch freezes prior skill, pace and predictions. Team observations
    are possession-weighted and regularized; both uncertainty estimates use
    genuine previous-date residuals, not residuals of a fit to the same games.
    """
    def __init__(self):
        self.state=defaultdict(lambda:[0.,0.,70.,0.,0])
        self.margin_errors=[];self.total_errors=[]
        self.league_points=0.;self.league_poss=0.

    def predict(self,h,a,neutral):
        x,y=self.state[h],self.state[a]
        if min(x[4],y[4])<3:return None
        league=(100*700+self.league_points*100)/(700+self.league_poss)
        pace=(70*6+x[2]*x[4]+y[2]*y[4])/(6+x[4]+y[4])
        advantage=0 if neutral else 1.75
        hp=max(20.,min(160.,(league+x[0]-y[1])*pace/100+advantage))
        ap=max(20.,min(160.,(league+y[0]-x[1])*pace/100-advantage))
        def sigma(errors,prior):
            return max(8.,min(40.,math.sqrt((40*prior**2+sum(e*e for e in errors))/(40+len(errors)))))
        margin_sigma=sigma(self.margin_errors,15.)
        total_sigma=sigma(self.total_errors,19.)
        hp,ap=round(hp,2),round(ap,2)
        margin,total=round(hp-ap,2),round(hp+ap,2)
        return {"home":hp,"away":ap,"margin":margin,"total":total,"pace":round(pace,2),
                "marginSigma":round(margin_sigma,4),"totalSigma":round(total_sigma,4),
                "margin90Interval":[round(margin-1.645*margin_sigma,2),round(margin+1.645*margin_sigma,2)],
                "total90Interval":[round(total-1.645*total_sigma,2),round(total+1.645*total_sigma,2)],
                "priorResidualGames":len(self.margin_errors),"homePriorBoxes":x[4],"awayPriorBoxes":y[4],
                "winProbability":round(_normal(margin,margin_sigma),7)}

    def update_day(self,games,boxes):
        obs=defaultdict(list)
        margin_errors=[];total_errors=[]
        league=(100*700+self.league_points*100)/(700+self.league_poss)
        for g in sorted(games,key=lambda g:str(g["id"])):
            h,a=g["home"],g["away"]
            # Recorded home designation is not known neutral-site truth;
            # train error without adding a venue advantage.
            score=self.predict(h,a,True)
            if score:
                margin_errors.append(g["homeScore"]-g["awayScore"]-score["margin"])
                total_errors.append(g["homeScore"]+g["awayScore"]-score["total"])
            b=boxes.get(str(g["id"]))
            if b:
                for t,o,box in ((h,a,b["homeBox"]),(a,h,b["awayBox"])):
                    poss,off,defence=(float(box[k]) for k in ("poss","off","def"))
                    if not 30<=poss<=180 or not 25<=off<=250 or not 25<=defence<=250:
                        raise ValueError("Invalid score model box")
                    obs[t].append((off-league+self.state[o][1],league-defence+self.state[o][0],poss,off))
        self.margin_errors.extend(margin_errors);self.total_errors.extend(total_errors)
        for t,values in obs.items():
            s=self.state[t];weight=sum(v[2] for v in values)
            # Recursive regularized update; shrink early estimates to league.
            gain=weight/(weight+350.+.65*s[3])
            s[0]+=gain*(sum(v[0]*v[2] for v in values)/weight-s[0])
            s[1]+=gain*(sum(v[1]*v[2] for v in values)/weight-s[1])
            s[2]=(s[2]*s[4]+weight)/(s[4]+len(values));s[3]+=weight;s[4]+=len(values)
            self.league_points+=sum(v[3]*v[2]/100 for v in values);self.league_poss+=weight


class MarchPregame:
    def __init__(self,ratings,games,boxes,prior,rows,captured,optimization=None,state_space_report=None,home_court_report=None):
        self.core=Elo3Pregame(ratings,games,boxes)
        self.stamp=self.core.stamp
        self.boxes={str(b["id"]):b for b in boxes["games"]}
        self.priors={};self.prior_at=None
        self.rows=rows;self.captured=captured
        self.optimization=valid_config(optimization) if optimization is not None else None
        ids={t["name"]:str(t.get("espnSourceTeamId") or "") for t in ratings["teams"]}
        counts=Counter(ids.values())
        if (prior and prior.get("schemaVersion")==1 and prior.get("season")==2027 and
                prior.get("ratingRetrievedAtUtc")==self.stamp and stamp(prior["generatedAtUtc"])<=captured):
            for name,entry in prior["priors"].items():
                ident=ids.get(name,"")
                rating=entry["rating"]
                if ident and counts[ident]==1 and ident==entry["espnTeamId"] and type(rating) in (int,float) and 1412<=rating<=1588:
                    self.priors[name]=rating
            self.prior_at=prior["generatedAtUtc"] if self.priors else None
        self.cache={};self.calibration_cache={};self.ss2_cache={}
        self.ss2_report=state_space_report;self.home_court_report=home_court_report
        self.context_cache={}

    def asof(self,day):
        if day in self.cache:return self.cache[day]
        date.fromisoformat(day)
        rows=[g for g in self.core.records if g["date"]<day]
        ids={str(g["id"]) for g in rows}
        games=[g for g in self.core.fixtures if g.contest_id in ids]
        boxes={k:v for k,v in self.core.pairs.items() if k in ids}
        prior={i:self.priors[n] for i,n in self.core.names.items() if n in self.priors}
        scores=ScoreDistribution()
        optimized=TunedScore(*self.optimization[:2]) if self.optimization else None
        grouped=defaultdict(list)
        for g in rows:grouped[g["date"]].append(g)
        for d,batch in sorted(grouped.items()):
            scores.update_day(batch,self.boxes)
            if optimized:optimized.update_day(batch,self.boxes)
        reports={k:replay(games,paired_boxes=boxes,stats_variant=k) for k in ("efficiency","fourFactors")}
        if prior:reports["carryover"]=replay(games,priors=prior,paired_boxes=boxes,stats_variant="fourFactors")
        responsive=replay(games,priors=prior,paired_boxes=boxes,response=DISPLAY_CONFIG[:3]) if prior and boxes else None
        elo2=Elo2Engine(prior).fit(games,self.core.names)
        e2={self.core.names[i]:state.rating+elo2.schedule_adjustment(i) for i,state in elo2.states.items()}
        model={"rows":rows,"reports":reports,"responsive":responsive,"scores":scores,"optimized":optimized,"elo2":e2,
               "idsByName":{n:i for i,n in self.core.names.items()},"prior":prior,
               "pairs":len(boxes),"factorGames":sum(bool(b["winner"].get("factors") and b["loser"].get("factors")) for b in boxes.values())}
        self.cache[day]=model
        return model

    def predict(self,home,away,day,neutral,production,verified_venue=False):
        m=self.asof(day)
        hi,ai=m["idsByName"][home],m["idsByName"][away]
        predictions={}
        if m["rows"]:
            predictions["elo2"]=round(matchup_probability(m["elo2"].get(home,self.priors.get(home,1500.)),
                                         m["elo2"].get(away,self.priors.get(away,1500.)),0 if neutral else 65.),7)
            for k,r in m["reports"].items():
                label="factors" if k=="fourFactors" else k
                # No factors-only candidate on dates with no accepted factors.
                if label in ("factors","carryover") and not m["factorGames"]:continue
                if label=="carryover" and home not in self.priors and away not in self.priors:continue
                if label=="efficiency" and not m["pairs"]:continue
                initial=m["prior"] if label=="carryover" else {}
                h=r["powerRatings"].get(hi,initial.get(hi,1500.));a=r["powerRatings"].get(ai,initial.get(ai,1500.))
                predictions[label]=round(probability(h-a+(0 if neutral else r["finalHomeAdvantage"]),r["nextForecastTemperature"]),7)
        score=m["scores"].predict(home,away,neutral)
        if score:predictions["score"]=score["winProbability"]
        if not predictions:return None
        p,ensemble=learned_ensemble(self.rows,day,self.captured,production,predictions,neutral)
        predictions["adaptive"]=round(p,7)
        result={"modelVersion":VERSION,"ratingRetrievedAtUtc":self.stamp,"cutoffExclusive":day,
                "trainedThroughDate":max((g["date"] for g in m["rows"]),default=None),
                "sourceGames":len(m["rows"]),"pairedBoxGames":m["pairs"],"fourFactorGames":m["factorGames"],
                "priorTeams":len(self.priors),"priorGeneratedAtUtc":self.prior_at,
                "probabilities":predictions,"score":score,"ensemble":ensemble,"automaticPromotion":False}
        if self.optimization and m["optimized"] is not None:
            receipt=make_receipt(m["optimized"],self.optimization,home,away,neutral,predictions.get("carryover"),day,result["trainedThroughDate"],self.stamp)
            if receipt:result["optimizedScore"]=receipt
        if m["responsive"] is not None:
            receipt=responsive_receipt(m["responsive"],m["prior"],hi,ai,neutral,day,result["trainedThroughDate"],self.stamp,self.prior_at,len(m["rows"]),m["pairs"])
            if receipt:result["responsiveElo"]=receipt
        if day not in self.calibration_cache:self.calibration_cache[day]=choose_calibration(self.rows,day,self.captured)
        calibrated=calibration_receipt(self.calibration_cache[day],production,neutral,day,self.stamp)
        if calibrated:result["liveCalibration"]=calibrated
        if verified_venue:
            try:
                if day not in self.ss2_cache:
                    self.ss2_cache[day]=fit_ss2(self.core.records,self.priors,self.rows,day,self.captured,self.ss2_report,self.home_court_report)
                for field,fitted in self.ss2_cache[day].items():
                    rec=ss2_receipt(fitted,home,away,neutral,day,self.stamp,self.prior_at)
                    if rec:result[field]=rec
            except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
                print("Optional State-Space 2.0 withheld:",type(exc).__name__)
        if verified_venue:
            try:
                if day not in self.context_cache:
                    self.context_cache[day]=fit_context(self.core.records,self.boxes,self.priors,day)
                context=context_receipt(self.context_cache[day],home,away,neutral,day,self.stamp,self.prior_at)
                if context:result["matchupContext"]=context
            except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
                print("Optional matchup context withheld:",type(exc).__name__)
        validate_research(result,{"scheduledEasternDate":day,"homeWinProbability":production,"neutralSite":neutral},
                          {"ratingRetrievedAtUtc":self.stamp,"generatedAtUtc":self.captured.isoformat()})
        return result
