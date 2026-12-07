"""Pinned state-space prospective receipts, independent of production."""
from __future__ import annotations
import math
from datetime import datetime
from .state_space_v2 import live_fit,VERSION
from .team_home_court import CONFIG,TeamHomeFilter,SHRINKAGES,VERSION as HOME_VERSION,MIN_OBS
from .download import COMMIT,FILES
LABEL="State-Space 2.0 verified-venue shadow"
HOME_LABEL="State-Space 2.0 team home court"
CONFIG_ID="ss2-h75-q18-r225-p55-u0"
SOURCE={"compactCommit":COMMIT,"regularSha":FILES["MRegularSeasonCompactResults.csv"]}

def supported(report,home_report=False):
    if not isinstance(report,dict) or report.get("schemaVersion")!=1 or report.get("status")!="ready" or report.get("historicalGate") is not True or report.get("automaticPromotion") is not False or report.get("source")!=SOURCE:return False
    if report.get("developmentSeasons")!=[2017,2018,2019] or report.get("holdoutSeasons")!=[2021,2022,2023,2024,2025]:return False
    if home_report:return report.get("modelVersion")==HOME_VERSION and report.get("config")==list(CONFIG) and report.get("selectedShrinkage") in SHRINKAGES
    return report.get("modelVersion")==VERSION and report.get("selectedConfig")==list(CONFIG)

def fit(records,priors,rows,day,captured,report,home_report=None):
    if not supported(report) or len(priors)<300:return {}
    raw={t:1500+(p-1500)/.55 for t,p in priors.items()}
    out={"stateSpaceV2":live_fit(records,raw,rows,day,captured,CONFIG)}
    if supported(home_report,True):
        s=home_report["selectedShrinkage"]
        out["teamHomeCourt"]=live_fit(records,raw,rows,day,captured,CONFIG,lambda c,p:TeamHomeFilter(c,p,s))
    return out

def make_receipt(fitted,home,away,neutral,day,source,prior_at):
    model,counts,through=fitted
    if not through or through>=day or home not in model.priors or away not in model.priors:return None
    if home not in model.states or away not in model.states:return None
    h,a=model.states[home],model.states[away]
    if min(h.games,a.games)<1:return None
    team=isinstance(model,TeamHomeFilter)
    advantage=0. if neutral else model.home_advantage(home)
    return {"modelVersion":HOME_VERSION if team else VERSION,"configId":CONFIG_ID+("-home-"+str(int(model.shrinkage)) if team else ""),
        "ratingRetrievedAtUtc":source,"cutoffExclusive":day,"trainedThroughDate":through,
        "priorGeneratedAtUtc":prior_at,"priorTeams":len(model.priors),"sourceGames":sum(counts.values()),"venueCounts":counts,
        "neutralSite":neutral,"homeSkill":h.mean,"awaySkill":a.mean,"homeSD":math.sqrt(h.variance),"awaySD":math.sqrt(a.variance),
        "homeGames":h.games,"awayGames":a.games,"homeAdvantage":advantage,
        "homeEffectObservations":model.home_count[home] if team else 0,"shrinkage":model.shrinkage if team else None,
        "homeWinProbability":round(model.predict(home,away,"neutral" if neutral else "home"),7),"automaticPromotion":False}

def stamp(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("Missing timezone")
    return t
def validate(receipt,pred,snap,outer,team=False):
    s=receipt;version=HOME_VERSION if team else VERSION
    shrink=s.get("shrinkage")
    if (team and shrink not in SHRINKAGES) or (not team and shrink is not None):raise ValueError("State-space shrinkage")
    config=CONFIG_ID+("-home-"+str(int(shrink)) if team else "")
    if s.get("modelVersion")!=version or s.get("configId")!=config or s.get("automaticPromotion") is not False or s.get("ratingRetrievedAtUtc")!=snap["ratingRetrievedAtUtc"] or s.get("cutoffExclusive")!=pred["scheduledEasternDate"] or s.get("trainedThroughDate")!=outer["trainedThroughDate"] or s["trainedThroughDate"]>=s["cutoffExclusive"]:raise ValueError("State-space source/cutoff")
    if s.get("priorGeneratedAtUtc")!=outer["priorGeneratedAtUtc"] or stamp(s["priorGeneratedAtUtc"])>stamp(snap["generatedAtUtc"]) or type(s["priorTeams"]) is not int or s["priorTeams"]<300 or s["priorTeams"]!=outer["priorTeams"]:raise ValueError("State-space prior")
    if type(s["neutralSite"]) is not bool or s["neutralSite"]!=bool(pred.get("neutralSite",False)):raise ValueError("State-space venue")
    counts=s["venueCounts"]
    if not isinstance(counts,dict) or set(counts)-{"home","away","neutral","unknown"} or any(type(v) is not int or v<0 for v in counts.values()) or sum(counts.values())!=s["sourceGames"] or s["sourceGames"]!=outer["sourceGames"]:raise ValueError("State-space training coverage")
    for key in ("homeGames","awayGames"):
        if type(s[key]) is not int or not 1<=s[key]<=s["sourceGames"]:raise ValueError("State-space team sample")
    n=s["homeEffectObservations"]
    if type(n) is not int or not 0<=n<=min(s["homeGames"],counts.get("home",0)+counts.get("away",0)) or (not team and n):raise ValueError("Home effect sample")
    for k,lo,hi in (("homeSkill",300,2700),("awaySkill",300,2700),("homeSD",1,300),("awaySD",1,300),("homeAdvantage",0,135),("homeWinProbability",0,1)):
        if type(s[k]) not in (int,float) or not math.isfinite(s[k]) or not lo<=s[k]<=hi:raise ValueError("State-space numeric range")
    v=s["homeAdvantage"]
    if s["neutralSite"] and v!=0 or not s["neutralSite"] and ((not team or n<MIN_OBS) and v!=75 or team and n>=MIN_OBS and not 15<=v<=135):raise ValueError("State-space home effect")
    p=1/(1+10**(-(s["homeSkill"]-s["awaySkill"]+v)/400))
    if not 0<s["homeWinProbability"]<1 or abs(s["homeWinProbability"]-p)>1e-7:raise ValueError("State-space probability arithmetic")
