"""Exact conditional path odds on the existing illustrative field.

Same-strength, same-seed-line shuffles isolate bracket assignment effects.
Not a forecast of the actual committee draw or a calibrated title probability.
"""
from __future__ import annotations
import argparse,json,math,random
from collections import defaultdict,Counter
from pathlib import Path
from datetime import datetime,timezone
from .field_scenarios import probability,REGIONS,SEED_ORDER,CONFIG

VERSION="championship-path-v1"
ROUNDS=("opening","round64","round32","sweet16","elite8","semifinal","final")
DRAWS=160
SEED=20271208

def parse(field,profile):
    if field.get("modelVersion")!="field-scenarios-v1" or field.get("status")!="ready" or field.get("official") is not False or field.get("season")!=2027 or field.get("fieldSize")!=76 or field.get("openingGames")!=12:raise ValueError("Invalid field")
    if profile.get("modelVersion")!="champion-profile-v1" or profile.get("season")!=2027 or profile.get("automaticPromotion") is not False:raise ValueError("Invalid profile")
    if field["retrievedAtUtc"]!=profile["stage"]["retrievedAtUtc"] or field["lastGameDate"]!=profile["stage"]["asOf"]:raise ValueError("Mismatched source date")
    teams={t["teamId"]:t for t in field["teams"]};pt={t["teamId"]:t for t in profile["teams"]}
    if len(teams)!=len(field["teams"]) or len(pt)!=len(profile["teams"]):raise ValueError("Duplicate team")
    regions={r:{} for r in REGIONS};seen=set()
    for s in field["illustrativeField"]:
        r,n=s["region"],s["seed"];slot=tuple(t["teamId"] for t in s["teams"])
        if r not in regions or type(n) is not int or n not in SEED_ORDER or n in regions[r] or len(slot) not in (1,2) or len(set(slot))!=len(slot) or seen.intersection(slot):raise ValueError("Invalid bracket slot")
        if any(t not in teams for t in slot):raise ValueError("Unknown bracket team")
        seen.update(slot);regions[r][n]=slot
    if len(seen)!=76 or sum(len(s)==2 for rr in regions.values() for s in rr.values())!=12 or any(set(rr)!=set(SEED_ORDER) for rr in regions.values()):raise ValueError("Incomplete bracket")
    strength={t:teams[t]["power"] for t in seen}
    if any(not math.isfinite(v) or not 500<=v<=2500 for v in strength.values()):raise ValueError("Invalid power")
    for t in seen:
        if t in pt and pt[t]["team"]!=teams[t]["name"]:raise ValueError("Team identity mismatch")
    return regions,strength,teams,pt

def exact(regions,strength,temperature=1.,detail=False):
    # Disjoint subtrees have independent game outcomes conditional on fixed
    # strengths. Each winner distribution is computed by total probability.
    trace=defaultdict(dict)
    cache={(a,b):probability(ra,rb,temperature) for a,ra in strength.items() for b,rb in strength.items() if a!=b}
    def match(a,b,round):
        if set(a)&set(b):raise ValueError("Overlapping bracket subtrees")
        out=defaultdict(float)
        for x,q in a.items():
            for y,p in b.items():
                w=q*p*cache[x,y];out[x]+=w;out[y]+=q*p-w
        if not math.isclose(sum(out.values()),1.,abs_tol=1e-9):raise ValueError("Bracket mass")
        if detail:
            for own,opp in ((a,b),(b,a)):
                for x,q in own.items():
                    win=sum(p*cache[x,y] for y,p in opp.items())
                    best=sorted(opp.items(),key=lambda z:(-z[1],z[0]))[:3]
                    trace[x][round]={"reach":q,"advance":out[x],"conditionalWin":win,
                        "expectedOpponentPower":sum(strength[y]*p for y,p in opp.items()),
                        "opponents":[{"teamId":y,"probability":p,"power":strength[y]} for y,p in best]}
        return dict(out)
    regional=[]
    for r in REGIONS:
        cur=[]
        for seed in SEED_ORDER:
            slot=regions[r][seed]
            cur.append({slot[0]:1.} if len(slot)==1 else match({slot[0]:1.},{slot[1]:1.},"opening"))
        for rnd in ROUNDS[1:5]:cur=[match(a,b,rnd) for a,b in zip(cur[::2],cur[1::2])]
        regional.append(cur[0])
    final4={t:p for region in regional for t,p in region.items()}
    left=match(regional[0],regional[1],"semifinal");right=match(regional[2],regional[3],"semifinal")
    title=match(left,right,"final")
    if not math.isclose(sum(final4.values()),4,abs_tol=1e-9):raise ValueError("Final Four mass")
    return title,final4,trace

def shuffle(regions,rng):
    # Permute complete slots within each seed line, preserving 76 selected
    # teams, their seeds, opening pairings and overall slot layout by seed.
    out={r:{} for r in REGIONS}
    for n in SEED_ORDER:
        slots=[regions[r][n] for r in REGIONS];rng.shuffle(slots)
        for r,slot in zip(REGIONS,slots):out[r][n]=slot
    return out

def quantile(a,q):
    a=sorted(a);i=(len(a)-1)*q;j=int(i)
    return a[j]+(a[min(j+1,len(a)-1)]-a[j])*(i-j)

def summarize(p,draws):
    avg=sum(draws)/len(draws)
    return {"illustrative":p,"alternativeMean":avg,"alternativeP10":quantile(draws,.1),"alternativeP90":quantile(draws,.9),
        "drawAdvantage":p-avg,"percentile":(sum(x<p-1e-12 for x in draws)+.5*sum(abs(x-p)<=1e-12 for x in draws))/len(draws),
        "alternativeSD":math.sqrt(sum((x-avg)**2 for x in draws)/len(draws))}

def build(field,profile,draws=DRAWS,seed=SEED):
    if type(draws) is not int or not 32<=draws<=1000:raise ValueError("Invalid draw count")
    regions,strength,teams,pt=parse(field,profile)
    temp=field["config"]["temperature"]
    if temp!=CONFIG["temperature"]:raise ValueError("Unexpected temperature")
    title,f4,trace=exact(regions,strength,temp,True)
    rng=random.Random(seed);titles=defaultdict(list);fours=defaultdict(list)
    for _ in range(draws):
        t,f,_=exact(shuffle(regions,rng),strength,temp)
        for tid in strength:titles[tid].append(t[tid]);fours[tid].append(f[tid])
    rows=[]
    for r in REGIONS:
        for n,slot in regions[r].items():
            for tid in slot:
                team=teams[tid];p=pt.get(tid)
                rounds=[{"round":k,**trace[tid][k],"opponents":[{**o,"name":teams[o["teamId"]]["name"]} for o in trace[tid][k]["opponents"]]} for k in ROUNDS if k in trace[tid]]
                product=math.prod(x["conditionalWin"] for x in rounds)
                if not math.isclose(product,title[tid],abs_tol=1e-10):raise ValueError("Path product mismatch")
                rows.append({"teamId":tid,"team":team["name"],"region":r,"seed":n,"openingGame":len(slot)==2,"power":strength[tid],
                    "historicalMatch":p.get("historicalMatch") if p else None,"advancedHistoricalMatch":p.get("advancedHistoricalMatch") if p else None,
                    "title":summarize(title[tid],titles[tid]),"finalFour":summarize(f4[tid],fours[tid]),"rounds":rounds})
    rows.sort(key=lambda t:(-t["title"]["illustrative"],t["team"]))
    selected={t["teamId"] for t in rows}
    outside=[{"teamId":t["teamId"],"team":t["team"]} for t in pt.values() if t.get("historicalMatch") and t["teamId"] not in selected]
    return {"schemaVersion":1,"modelVersion":VERSION,"official":False,"automaticPromotion":False,"sourceRetrievedAtUtc":field["retrievedAtUtc"],"asOf":field["lastGameDate"],
        "fieldVersion":field["modelVersion"],"profileVersion":profile["modelVersion"],"config":{"draws":draws,"seed":seed,"temperature":temp,"fixedStrength":True},
        "teams":rows,"historicalContendersOutsideIllustrativeField":outside,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
        "policy":"Exact advancement probabilities conditional on the existing synthetic 76-team illustrative field, fixed responsive Elo strengths and neutral independent games. No future strength noise, selection probability, injury information, committee constraints or official bracket. 160 reproducible alternative draws permute intact slots within each seed line; opening pairings and seeds stay fixed, isolating region allocation and semifinal pairing. Draw advantage is percentage-point difference from alternative mean, not a causal claim or calibrated title odds. Opponent distributions are conditional on reaching the round, not most likely full path. Alternatives are sampled, not exhaustive; p10/p90 reflect draw variability, not confidence intervals. Teams outside the illustrative field are not eliminated."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("field","profile","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--draws",type=int,default=DRAWS);a=p.parse_args()
    d=build(json.loads(a.field.read_text()),json.loads(a.profile.read_text()),a.draws)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    contenders=[t for t in d["teams"] if t["historicalMatch"]]
    print("Championship path:",json.dumps({"asOf":d["asOf"],"teams":len(d["teams"]),"draws":a.draws,"topTitle":[{"team":t["team"],"seed":t["seed"],"title":t["title"]} for t in d["teams"][:5]],"contenderDrawAdvantage":[{"team":t["team"],"seed":t["seed"],"title":t["title"],"finalFour":t["finalFour"]} for t in sorted(contenders,key=lambda t:-t["title"]["drawAdvantage"])],"outside":d["historicalContendersOutsideIllustrativeField"]}))
if __name__=="__main__":main()
