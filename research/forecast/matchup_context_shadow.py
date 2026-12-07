"""Frozen prospective transfer of the passed masked-venue historical ensemble."""
from __future__ import annotations
from datetime import date,datetime
import math
from .core import Game
from .matchup_context import season_rows,features,logit,logistic,bucket
VERSION="matchup-context-masked-shadow-v1"
CONFIG_ID="matchup-context-masked-2017-19-artifact16081532878"
LABEL="Matchup context ensemble shadow"
CONTROL_LABEL="Matchup masked State-Space control"
COEFFICIENTS=[0.27759583625901285,0.17235831719467948,0.09365443704381639,0.18462887034196881,-0.1803320743739449,-2.632007205034182e-19,0.02005969537922184,0.007286039715699949,0.012187349379613405,0.000048755926036381545,0.003390614372370317,0,0.012630390697551433,-0.02465674424825137,-0.00045082312692796623,0,-0.014713588254155011]
WEIGHTS={"home / close":.75,"home / favorite":1.,"neutral / close":1.,"neutral / favorite":1.}
# Recovered from successful run 47869729352, artifact 16081532878.
# Do not fit or select weights using current results.
def build(records,boxes,priors,day):
    if len(priors)<300:return None
    cutoff=date.fromisoformat(day)
    games=[];pairs={}
    raw={t:1500+(p-1500)/.55 for t,p in priors.items()}
    dates=[]
    for g in records:
        d=date.fromisoformat(g["date"])
        if d>=cutoff:continue
        h,a=g["home"],g["away"];hs,as_=g["homeScore"],g["awayScore"]
        if h==a or hs==as_:raise ValueError("Invalid matchup score")
        gid=str(g["id"]);won=hs>as_
        games.append(Game(2027,d.toordinal(),h if won else a,a if won else h,max(hs,as_),min(hs,as_),"N",gid))
        dates.append(g["date"])
        b=boxes.get(gid)
        if not b:continue
        def native(x):
            f=x.get("factors") or {}
            if not {"fga","fgm","fg3m","fg3a","orb","drb","tov"}<=set(f):return None
            if not 30<=f["fga"]<=130 or not 30<=x["poss"]<=180 or not 25<=x["off"]<=250:return None
            if any(type(f[k]) not in (int,float) or not math.isfinite(f[k]) or f[k]<0 for k in ("fga","fgm","fg3m","fg3a","orb","drb","tov")):return None
            if f["fg3m"]>min(f["fgm"],f["fg3a"]) or f["fg3a"]>f["fga"] or f["fgm"]>f["fga"]:return None
            return {**x,"extras":{"fg3a":f["fg3a"]}}
        hb,ab=native(b["homeBox"]),native(b["awayBox"])
        if hb and ab:pairs[gid]={"winner":hb if won else ab,"loser":ab if won else hb}
    if not games or len({g.contest_id for g in games})!=len(games):return None
    # The historical masked regime treats every training venue as unknown.
    # NCAA native possession estimates and live ESPN priors differ from Kaggle.
    _,model,teams=season_rows(games,pairs,raw,True,True)
    return model,teams,max(dates),len(games),len(pairs)

def correction(base,x,neutral):
    full=logistic(logit(base)+sum(a*b for a,b in zip(COEFFICIENTS,x)))
    key=bucket({"p":base,"venue":"neutral" if neutral else "home"})
    w=WEIGHTS[key]
    return full,key,w,(1-w)*base+w*full

def receipt(fitted,h,a,neutral,day,source,prior_at):
    if fitted is None:return None
    model,teams,through,n,pairs=fitted
    if h not in model.priors or a not in model.priors or h not in teams or a not in teams:return None
    x,y=teams[h],teams[a]
    if min(x.boxes,y.boxes)<3 or x.last is None or y.last is None:return None
    venue="neutral" if neutral else "home"
    base=model.predict(h,a,venue)
    z=features(x,y,date.fromisoformat(day).toordinal(),venue)
    full,key,w,p=correction(base,z,neutral)
    return {"modelVersion":VERSION,"configId":CONFIG_ID,"ratingRetrievedAtUtc":source,"cutoffExclusive":day,
        "trainedThroughDate":through,"priorGeneratedAtUtc":prior_at,"priorTeams":len(model.priors),
        "sourceGames":n,"nativeBoxGames":pairs,"homeBoxes":x.boxes,"awayBoxes":y.boxes,
        "neutralSite":neutral,"features":z,"homeSkill":model.state(h).mean,"awaySkill":model.state(a).mean,
        "controlProbability":base,"fullProbability":full,"bucket":key,"weight":w,
        "homeWinProbability":round(p,7),"automaticPromotion":False}

def stamp(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("Naive timestamp")
    return t
def valid(x,lo,hi):
    return type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi
def validate(s,pred,snap,outer):
    if not isinstance(s,dict) or s.get("modelVersion")!=VERSION or s.get("configId")!=CONFIG_ID or s.get("automaticPromotion") is not False:raise ValueError("Unpinned matchup shadow")
    if s["ratingRetrievedAtUtc"]!=snap["ratingRetrievedAtUtc"] or s["cutoffExclusive"]!=pred["scheduledEasternDate"] or s["trainedThroughDate"]!=outer["trainedThroughDate"] or s["trainedThroughDate"]>=s["cutoffExclusive"]:raise ValueError("Matchup cutoff/source")
    if not s["priorGeneratedAtUtc"] or s["priorGeneratedAtUtc"]!=outer["priorGeneratedAtUtc"] or stamp(s["priorGeneratedAtUtc"])>stamp(snap["generatedAtUtc"]) or type(s["priorTeams"]) is not int or s["priorTeams"]<300 or s["priorTeams"]!=outer["priorTeams"]:raise ValueError("Matchup prior")
    if type(s["neutralSite"]) is not bool or s["neutralSite"]!=bool(pred.get("neutralSite",False)):raise ValueError("Matchup venue")
    if type(s["sourceGames"]) is not int or s["sourceGames"]!=outer["sourceGames"] or type(s["nativeBoxGames"]) is not int or not 3<=s["nativeBoxGames"]<=outer["pairedBoxGames"]:raise ValueError("Matchup box coverage")
    if any(type(s[k]) is not int or not 3<=s[k]<=s["nativeBoxGames"] for k in ("homeBoxes","awayBoxes")):raise ValueError("Matchup samples")
    x=s["features"]
    if not isinstance(x,list) or len(x)!=17 or any(not valid(v,-3,3) for v in x) or x[15]!=0:raise ValueError("Invalid masked features")
    if not all(valid(s[k],300,2700) for k in ("homeSkill","awaySkill")):raise ValueError("Matchup skill")
    base=1/(1+10**(-(s["homeSkill"]-s["awaySkill"]+(0 if s["neutralSite"] else 75))/400))
    full,key,w,p=correction(base,x,s["neutralSite"])
    if s["bucket"]!=key or s["weight"]!=w or any(not valid(s[k],0,1) or abs(s[k]-expected)>1e-7 for k,expected in (("controlProbability",base),("fullProbability",full),("homeWinProbability",p))):raise ValueError("Matchup arithmetic")
