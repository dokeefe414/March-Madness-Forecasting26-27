"""Unofficial 2027 field / championship scenarios, not committee-calibrated odds.

Uses one timestamp-matched responsive power snapshot and observed D-I resumes.
All simulated fields contain 32 conference proxies and 44 at-large entrants.
No actual future fixtures, eligibility determinations or official seeds inferred.
"""
from __future__ import annotations
import argparse,json,math,random
from collections import defaultdict,Counter
from pathlib import Path

VERSION="field-scenarios-v1"
CONFIG={"runs":4000,"seed":20270314,"strengthSD":55.,"resumeSD":35.,"temperature":1.,"resumeWeight":160.}
REGIONS="WXYZ"
SEED_ORDER=(1,16,8,9,5,12,4,13,6,11,3,14,7,10,2,15)
def probability(a,b,temp=1.):
    return 1/(1+10**(-(a-b)/(400*temp)))

def prepare(ratings,games,power):
    stamp=ratings.get("retrievedAtUtc");day=ratings.get("lastGameDate")
    if (ratings.get("season")!=2027 or ratings.get("mode")!="current" or not stamp or not day
        or games.get("season")!=2027 or power.get("season")!=2027
        or games.get("retrievedAtUtc")!=stamp or power.get("retrievedAtUtc")!=stamp
        or power.get("lastGameDate")!=day or power.get("modelVersion")!="elo3-responsive-v1"
        or power.get("historicalResearchEligible") is not True or power.get("automaticPromotion") is not False
        or power.get("selectedConfig")!=[24,.5,72,.55]):
        raise ValueError("Missing timestamp-matched, historically checked responsive power")
    raw=ratings["teams"];pt=power["teams"];by={t["teamId"]:t for t in pt}
    if len(by)!=len(pt) or len(raw)!=len(pt) or len({t["teamId"] for t in raw})!=len(raw):
        raise ValueError("Power coverage mismatch")
    if set(by)!=set(t["teamId"] for t in raw):raise ValueError("Power ID mismatch")
    eligible={};groups=defaultdict(list);names={}
    for t in raw:
        x=by[t["teamId"]]
        if t["name"]!=x["name"] or not math.isfinite(x["rating"]) or not 500<=x["rating"]<=2500:
            raise ValueError("Power identity or rating mismatch")
        if t["name"] in names:raise ValueError("Duplicate source name")
        names[t["name"]]=t["teamId"]
        group=t.get("divisionConferenceGroupId")
        if not (t.get("divisionIConfirmed") is True and t.get("conferenceVerified") is True
                and isinstance(group,str) and group and t.get("conference")):continue
        tid=t["teamId"];groups[group].append(tid)
        eligible[tid]={"teamId":tid,"name":t["name"],"conference":t["conference"],"conferenceGroupId":group,
                      "power":x["rating"],"wins":t["wins"],"losses":t["losses"]}
    if len(groups)!=32 or len(eligible)<76:raise ValueError("Need 32 verified conference groups and at least 76 candidates")
    records=games["games"]
    if len(records)!=ratings["regularSeasonGames"] or len({str(g["id"]) for g in records})!=len(records) or max(g["date"] for g in records)!=day:
        raise ValueError("Score coverage mismatch")
    reference=sorted((t["power"] for t in eligible.values()),reverse=True)[59]
    resume=defaultdict(lambda:[0,0.,0.,0])
    for g in records:
        if g["date"]>day or g["home"] not in names or g["away"] not in names or g["home"]==g["away"]:
            raise ValueError("Unmatched/future result")
        h,a=names[g["home"]],names[g["away"]]
        hs,as_=g["homeScore"],g["awayScore"]
        if type(hs) is not int or type(as_) is not int or min(hs,as_)<=0 or hs==as_:raise ValueError("Invalid score")
        if h not in eligible or a not in eligible:continue
        for t,o,w in ((h,a,int(hs>as_)),(a,h,int(as_>hs))):
            # Snapshot descriptive resume, not pregame win probability or NCAA WAB.
            expected=probability(reference,eligible[o]["power"])
            s=resume[t];s[0]+=1;s[1]+=w-expected;s[2]+=eligible[o]["power"];s[3]+=w
    for tid,t in eligible.items():
        n,wab,sos,wins=resume[tid]
        t.update({"diGames":n,"diWins":wins,"resumeWinsAboveReference":round(wab,5),
                  "averageOpponentPower":round(sos/n,2) if n else None,
                  "resumeAdjustment":CONFIG["resumeWeight"]*wab/(n+8)})
    return eligible,dict(groups),reference

def seed_order(size):
    order=[1,2]
    while len(order)<size:
        n=2*len(order)+1
        order=[v for s in order for v in (s,n-s)]
    return order

def knockout(members,strength,rng,temp,favorite=False):
    ordered=sorted(members,key=lambda t:(-strength[t],t))
    if len(ordered)==1:return ordered[0]
    size=1<<(len(ordered)-1).bit_length()
    current=[ordered[i-1] if i<=len(ordered) else None for i in seed_order(size)]
    while len(current)>1:
        next_=[]
        for a,b in zip(current[::2],current[1::2]):
            if a is None or b is None:next_.append(a or b);continue
            p=probability(strength[a],strength[b],temp)
            next_.append(a if (p>=.5 if favorite else rng.random()<p) else b)
        current=next_
    return current[0]

def select(teams,groups,strength,score,rng,temp,favorite=False):
    automatic={knockout(groups[c],strength,rng,temp,favorite) for c in sorted(groups)}
    remaining=sorted((i for i in teams if i not in automatic),key=lambda i:(-score[i],i))
    atlarge=set(remaining[:44])
    if len(automatic)!=32 or len(atlarge)!=44 or automatic&atlarge:raise ValueError("Invalid field counts")
    return automatic,atlarge

def bracket_slots(automatic,atlarge,score):
    """Pair lowest 12 in each category; place 64 resulting slots by score.

    This is a synthetic S-curve, not the NCAA's geography/rematch constraints.
    """
    def split(ids):
        ordered=sorted(ids,key=lambda i:(-score[i],i))
        return [(t,) for t in ordered[:-12]]+[tuple(ordered[i:i+2]) for i in range(len(ordered)-12,len(ordered),2)]
    slots=split(automatic)+split(atlarge)
    slots.sort(key=lambda ts:(-sum(score[t] for t in ts)/len(ts),ts))
    if len(slots)!=64 or sum(len(t)==2 for t in slots)!=12 or len({t for ts in slots for t in ts})!=76:
        raise ValueError("Invalid opening field")
    regions={r:{} for r in REGIONS}
    for k,slot in enumerate(slots):
        seed=k//4+1;j=k%4
        region=REGIONS[j if seed%2 else 3-j]
        regions[region][seed]=slot
    return regions

def play_bracket(regions,strength,rng,temp):
    def pick(a,b):return a if rng.random()<probability(strength[a],strength[b],temp) else b
    winners=[];final4=[]
    for r in REGIONS:
        cur=[slot[0] if len(slot)==1 else pick(*slot) for slot in (regions[r][s] for s in SEED_ORDER)]
        while len(cur)>1:cur=[pick(a,b) for a,b in zip(cur[::2],cur[1::2])]
        winners.append(cur[0]);final4.append(cur[0])
    return pick(pick(winners[0],winners[1]),pick(winners[2],winners[3])),final4

def build(ratings,games,power,runs=4000,seed=20270314):
    if type(runs) is not int or not 100<=runs<=20000 or type(seed) is not int:raise ValueError("Invalid scenario controls")
    teams,groups,reference=prepare(ratings,games,power)
    rng=random.Random(seed);counts={t:Counter() for t in teams}
    ids=sorted(teams)
    for _ in range(runs):
        # Persistent strength across conference and NCAA tournament outcomes.
        strength={t:teams[t]["power"]+rng.gauss(0,CONFIG["strengthSD"]) for t in ids}
        score={t:strength[t]+teams[t]["resumeAdjustment"]+rng.gauss(0,CONFIG["resumeSD"]) for t in ids}
        aq,al=select(teams,groups,strength,score,rng,CONFIG["temperature"])
        regions=bracket_slots(aq,al,score)
        for t in aq:counts[t]["aq"]+=1
        for t in al:counts[t]["atLarge"]+=1
        for slots in regions.values():
            for s,slot in slots.items():
                for t in slot:
                    counts[t]["seed"+str(s)]+=1
                    if len(slot)==2:counts[t]["opening"]+=1
        champ,f4=play_bracket(regions,strength,rng,CONFIG["temperature"])
        counts[champ]["champion"]+=1
        for t in f4:counts[t]["final4"]+=1
    out=[]
    for t in ids:
        c=counts[t];selected=c["aq"]+c["atLarge"]
        p=selected/runs
        distribution=[c["seed"+str(s)] for s in range(1,17)]
        def quantile(q):
            if not selected:return None
            acc=0
            for s,n in enumerate(distribution,1):
                acc+=n
                if acc>=q*selected:return s
            return 16
        out.append({**teams[t],"selectionCount":selected,"aqCount":c["aq"],"atLargeCount":c["atLarge"],
                    "fieldProbability":p,"aqProbability":c["aq"]/runs,"atLargeProbability":c["atLarge"]/runs,
                    "openingProbability":c["opening"]/runs,"championProbability":c["champion"]/runs,
                    "championCount":c["champion"],"final4Probability":c["final4"]/runs,
                    "championGivenSelection":c["champion"]/selected if selected else None,
                    "fieldSamplingSE":math.sqrt(p*(1-p)/runs),
                    "seedP10":quantile(.1),"seedP50":quantile(.5),"seedP90":quantile(.9),
                    "seedCounts":distribution})
    out.sort(key=lambda t:(-t["fieldProbability"],-t["power"],t["name"]))
    if sum(t["selectionCount"] for t in out)!=76*runs or sum(t["aqCount"] for t in out)!=32*runs or sum(t["atLargeCount"] for t in out)!=44*runs or sum(t["championCount"] for t in out)!=runs:
        raise ValueError("Scenario mass mismatch")
    power0={t:teams[t]["power"] for t in ids};score0={t:power0[t]+teams[t]["resumeAdjustment"] for t in ids}
    aq,al=select(teams,groups,power0,score0,rng,CONFIG["temperature"],favorite=True)
    illustrative=bracket_slots(aq,al,score0)
    return {"schemaVersion":1,"modelVersion":VERSION,"season":2027,"official":False,"status":"ready",
            "retrievedAtUtc":ratings["retrievedAtUtc"],"lastGameDate":ratings["lastGameDate"],
            "sourceGames":ratings["regularSeasonGames"],"candidateCount":len(teams),"conferenceCount":len(groups),
            "fieldSize":76,"automaticCount":32,"atLargeCount":44,"openingGames":12,
            "config":{**CONFIG,"runs":runs,"seed":seed},"referencePower":reference,"teams":out,
            "illustrativeField":[{"region":r,"seed":s,"teams":[{"teamId":t,"category":"AQ scenario" if t in aq else "At-large scenario"} for t in illustrative[r][s]]} for r in REGIONS for s in range(1,17)],
            "limitations":["Scenario frequencies, not calibrated NCAA committee selection or future-season forecasts.",
                "Conference tournaments are neutral-site seeded knockout proxies using verified group membership, not real schedules or eligibility.",
                "At-large scores combine responsive power and shrunk current D-I wins above a 60th-power reference; not NCAA NET or WAB.",
                "No remaining-season schedule, official eligibility, injuries, committee criteria, geographic constraints or rematch avoidance.",
                "Illustrative seeds use a 64-slot S-curve, six paired slots for each bid category; W-X/Y-Z crossover assumed.",
                "Strength and resume noise are fixed assumptions. Rare title counts can be zero without implying impossibility."]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("ratings","games","power","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--runs",type=int,default=4000)
    a=p.parse_args()
    result=build(*(json.loads(x.read_text()) for x in (a.ratings,a.games,a.power)),runs=a.runs)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("Field scenario summary:",json.dumps({"candidates":result["candidateCount"],"conferences":result["conferenceCount"],"runs":result["config"]["runs"],"sourceGames":result["sourceGames"],"topTitle":[{"name":x["name"],"field":x["fieldProbability"],"title":x["championProbability"]} for x in sorted(result["teams"],key=lambda t:-t["championProbability"])[:8]]}))
if __name__=="__main__":main()
