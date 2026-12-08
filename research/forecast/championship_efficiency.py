"""Stage-matched regularized opponent-adjusted efficiencies.

Independent of operational ratings. Fit on completed stage games only.
Historical and current possessions computed from identical native counts.
"""
from __future__ import annotations
from collections import Counter,defaultdict
import math
from .elo_v3_box_historical import parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from .efficiency import BOX_URL

MIN_BOX=4
MIN_SHARE=.80
RIDGE=350.
ITERATIONS=24
def historical_pairs(detail,raw,years):
    pairs,cov=parse_detail(detail,raw,years)
    for y in years:
        if cov["coverageBySeason"][str(y)]["coverage"]<.90:raise ValueError("Historical box coverage below 90% "+str(y))
    return pairs,cov

def native_possessions(b):
    f=b.get("factors")
    if not f:return None
    vals=[f.get(k) for k in ("fga","orb","tov","fta")]
    if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=200 for v in vals):return None
    a,o,t,ft=vals
    return a-o+t+.475*ft
def current_pairs(ratings,source,boxes,ids):
    if boxes.get("schemaVersion")!=1 or boxes.get("season")!=2027 or boxes.get("retrievedAtUtc")!=ratings["retrievedAtUtc"] or boxes.get("sourceUrl")!=BOX_URL or boxes.get("acceptedScoreGames")!=len(source["games"]):raise ValueError("Box source mismatch")
    records={str(g["id"]):g for g in source["games"]};result={};seen=set()
    for b in boxes["games"]:
        gid=str(b["id"]);g=records.get(gid)
        if gid in seen or not g or any(b[k]!=g[k] for k in ("date","home","away")):raise ValueError("Box identity mismatch")
        seen.add(gid)
        if g["home"] not in ids or g["away"] not in ids:continue
        hb,ab=b["homeBox"],b["awayBox"]
        ph,pa=native_possessions(hb),native_possessions(ab)
        if ph is None or pa is None:continue
        poss=(ph+pa)/2
        if not 40<=poss<=120 or abs(ph-pa)>30:continue
        # Require native scoring totals where available; source enrich_native
        # already validates the score equation. No fallback to provider ORTG.
        hs,as_=g["homeScore"],g["awayScore"]
        w,l=(hs,as_) if hs>as_ else (as_,hs)
        result[gid]={"winner":{"poss":poss,"off":100*w/poss},"loser":{"poss":poss,"off":100*l/poss}}
    return result

def adjusted_profiles(games,pairs,profile):
    counts=Counter();obs=defaultdict(list);opp=defaultdict(list);total_points=total_poss=0.
    for g in games:
        pair=pairs.get(g.contest_id)
        if not pair:continue
        w,l=pair["winner"],pair["loser"]
        poss=(w["poss"]+l["poss"])/2
        if not 40<=poss<=120:continue
        a,b=g.winner,g.loser
        ra,rb=100*g.winner_score/poss,100*g.loser_score/poss
        if not 25<=ra<=250 or not 25<=rb<=250:continue
        counts[a]+=1;counts[b]+=1
        obs[a].append((b,ra,poss));obs[b].append((a,rb,poss))
        opp[a].append((b,rb,poss));opp[b].append((a,ra,poss))
        total_points+=g.winner_score+g.loser_score;total_poss+=2*poss
    if not total_poss:return {}
    league=100*total_points/total_poss
    # attack and allowed effects, with zero-centred ridge (350 possessions).
    # Alternating weighted least squares: scoring = league + attack + opponent allowed.
    attack=defaultdict(float);allowed=defaultdict(float)
    for _ in range(ITERATIONS):
        attack=defaultdict(float,{t:sum(w*(r-league-allowed[o]) for o,r,w in v)/(RIDGE+sum(w for o,r,w in v)) for t,v in obs.items()})
        allowed=defaultdict(float,{t:sum(w*(r-league-attack[o]) for o,r,w in v)/(RIDGE+sum(w for o,r,w in v)) for t,v in opp.items()})
    rows={}
    for t,p in profile.items():
        if counts[t]<MIN_BOX or counts[t]/p["games"]<MIN_SHARE:continue
        # SOS is mean opponent net efficiency, not committee NET/SOS.
        v=obs[t];sos=sum(attack[o]-allowed[o] for o,_,_ in v)/len(v)
        rows[t]={"boxGames":counts[t],"boxShare":counts[t]/p["games"],
                 "adjOffense":league+attack[t],"adjDefense":league+allowed[t],"adjNet":attack[t]-allowed[t],
                 "scheduleNet":sos,"leagueEfficiency":league}
    for key,direction in (("adjOffense",-1),("adjDefense",1),("adjNet",-1),("scheduleNet",-1)):
        prev=None
        for i,t in enumerate(sorted(rows,key=lambda t:(direction*rows[t][key],t)),1):
            v=rows[t][key]
            if v!=prev:rank=i
            rows[t][key+"Rank"]=rank;prev=v
    return rows

KEYS=("adjOffenseRank","adjDefenseRank","adjNetRank","scheduleNetRank")
GRID=(15,25,40,60,80,100,150,200,400)
def eff_pass(t,rule):
    e=t.get("efficiency")
    return None if e is None else all(e[k]<=v for k,v in zip(KEYS,rule))
def eff_rule(rows):
    return tuple(max(t["efficiency"][k] for t in rows) for k in KEYS)
def base_pass(t,r):
    return t["rank"]<=r[0] and t["winPct"]>=r[1]-1e-12 and (r[2] is None or t["margin"]>=r[2]-1e-12)
def study(years,base,rule):
    result=[]
    for y in years:
        t=y["teams"][y["championId"]];e=eff_pass(t,rule)
        result.append({"season":y["season"],"champion":y["champion"],"eligible":e is not None,"captured":base_pass(t,base) and e is True,
                       "baseCaptured":base_pass(t,base),"efficiency":t.get("efficiency"),
                       "baseCandidates":sum(base_pass(v,base) for v in y["teams"].values()),
                       "candidates":sum(base_pass(v,base) and eff_pass(v,rule) is True for v in y["teams"].values()),
                       "unassessed":sum(base_pass(v,base) and eff_pass(v,rule) is None for v in y["teams"].values())})
    return {"seasons":len(result),"eligibleChampions":sum(r["eligible"] for r in result),"captured":sum(r["captured"] for r in result),
            "baseCaptured":sum(r["baseCaptured"] for r in result),"averageCandidates":sum(r["candidates"] for r in result)/len(result),"rows":result}
def efficiency_screen(dev,hold,teams,all_rule,learned,coverage):
    from itertools import product
    champs=[y["teams"][y["championId"]] for y in dev+hold]
    available=[t for t in champs if t.get("efficiency") is not None]
    dc=[y["teams"][y["championId"]] for y in dev if y["teams"][y["championId"]].get("efficiency") is not None]
    missing=[{"season":y["season"],"champion":y["champion"]} for y in dev+hold if y["teams"][y["championId"]].get("efficiency") is None]
    if len(available)<20 or len(dc)<9:
        return {"status":"incomplete","eligibleChampions":len(available),"expectedChampions":len(champs),"missingChampions":missing,"policy":"Insufficient champion box support; advanced filter withheld."}
    envelope=eff_rule(available)
    # Every development champion must satisfy added rank thresholds. Pick
    # tightest average combined pool, never inspect holdout outcomes.
    viable=[]
    for rule in product(GRID,repeat=4):
        if all(eff_pass(t,rule) for t in dc):
            pool=sum(sum(base_pass(t,learned) and eff_pass(t,rule) is True for t in y["teams"].values()) for y in dev)
            viable.append((pool,rule))
    if not viable:raise ValueError("No development efficiency rule")
    selected=min(viable)[1]
    for t in teams:
        t["advancedHistoricalMatch"]=None if t.get("efficiency") is None else bool(t["historicalMatch"] and eff_pass(t,envelope))
        t["advancedDevelopmentMatch"]=None if t.get("efficiency") is None else bool(t["developmentMatch"] and eff_pass(t,selected))
    return {"status":"ready","eligibleChampions":len(available),"expectedChampions":len(champs),"missingChampions":missing,"developmentEligible":len(dc),"top20Both": [{"season":y["season"],"champion":y["champion"],"eligible":y["teams"][y["championId"]].get("efficiency") is not None,"matched":eff_pass(y["teams"][y["championId"]],(20,20,400,400))} for y in dev+hold],"historicalRule":dict(zip(KEYS,envelope)),"developmentRule":dict(zip(KEYS,selected)),
            "allHistory":study(dev+hold,all_rule,envelope),"holdout":study(hold,learned,selected),
            "historicalMatches":sum(t["advancedHistoricalMatch"] is True for t in teams),
            "developmentMatches":sum(t["advancedDevelopmentMatch"] is True for t in teams),
            "unassessed":sum(t.get("efficiency") is None for t in teams),
            "source":{"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
            "policy":"Estimated possessions from identical FGA-ORB+TO+.475FTA; ridge-adjusted scoring and points allowed per 100 possessions, opponent average net schedule proxy. Ranks only among teams with at least four boxes and 80% game coverage. Missing is unassessed, not eliminated. Not KenPom, NET or official SOS. All-history rule is descriptive among covered champions only; missing champions are unassessed, not captured. Independent development rule may miss later champions. AP not included: no comparable dated historical poll archive has been validated."}
