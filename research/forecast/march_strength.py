"""March 2027 research: chronological opponent-adjusted skills and evaluation."""
from __future__ import annotations
import argparse
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .march_sources import enrich, historical_sources, header_audit
from .efficiency import BOX_URL
from .live import fetch_csv

CONFIGS = [(k, home, shrink, noise, scale, carry) for k in (18.,30.)
           for home in (40.,75.) for shrink in (350.,700.)
           for noise in (12.,24.) for scale in (0.,12.) for carry in (0.,.55)]


def prob(gap):
    return 1/(1+10**(-max(-2000.,min(2000.,gap))/400))


def metrics(rows, field):
    if not rows:
        return {"games":0,"brier":None,"logLoss":None,"accuracy":None,"ece":None}
    p=[(r[field],r["y"]) for r in rows]
    bins=defaultdict(list)
    for a,y in p:
        bins[min(9,int(a*10))].append((a,y))
    n=len(p)
    return {"games":n,"brier":sum((a-y)**2 for a,y in p)/n,
            "logLoss":-sum(math.log(max(1e-12,a if y else 1-a)) for a,y in p)/n,
            "accuracy":sum(.5 if a==.5 else int((a>.5)==bool(y)) for a,y in p)/n,
            "ece":sum(abs(sum(a-y for a,y in v)) for v in bins.values())/n}


def replay(games, boxes, config, priors=None):
    """Every prediction and opponent adjustment uses start-of-day state."""
    k,home,shrink,noise,scale,carry=config
    rating=defaultdict(lambda:1500.)
    for team,value in (priors or {}).items():
        rating[team]=1500+carry*max(-160,min(160,value-1500))
    # Offense and defense (positive defense means points prevented), pace,
    # observed possessions and independent posterior variances.
    state=defaultdict(lambda:[0.,0.,70.,0.,324.,324.])
    grouped=defaultdict(list)
    seen=set()
    for g in games:
        if g["id"] in seen or g["home"]==g["away"] or g["homeScore"]==g["awayScore"]:
            raise ValueError("Invalid or duplicate fixture")
        seen.add(g["id"])
        grouped[g["date"]].append(g)
    result=[]
    for day,batch in sorted(grouped.items()):
        delta=defaultdict(float)
        obs=defaultdict(list)
        for g in sorted(batch,key=lambda x:x["id"]):
            h,a=g["home"],g["away"]
            hs,as_=state[h],state[a]
            y=int(g["homeScore"]>g["awayScore"])
            venue=0 if g.get("neutral") is not False else home
            base=prob(rating[h]-rating[a]+venue)
            reliability=min(hs[3],as_[3])/(min(hs[3],as_[3])+shrink)
            uncertainty=1/(1+(hs[4]+hs[5]+as_[4]+as_[5])/1200)
            pace=(hs[2]+as_[2])/140
            gap=(hs[0]+hs[1]-as_[0]-as_[1])*pace*reliability*uncertainty
            candidate=prob(rating[h]-rating[a]+venue+scale*gap)
            result.append({"id":g["id"],"date":day,"y":y,"elo":base,"candidate":candidate,
                           "priorBoxEligible":min(hs[3],as_[3])>=180})
            movement=k*(y-base)*min(1.6,.8+abs(g["homeScore"]-g["awayScore"])/30)
            delta[h]+=movement
            delta[a]-=movement
            box=boxes.get(g["id"])
            if box:
                for t,o,b in ((h,a,box["homeBox"]),(a,h,box["awayBox"])):
                    poss=float(b["poss"])
                    if not 30<=poss<=180 or not 25<=b["off"]<=250 or not 25<=b["def"]<=250:
                        raise ValueError("Invalid possession box")
                    # Remove opponent's prior defensive/offensive effect.
                    obs[t].append((b["off"]-100+state[o][1],
                                   100-b["def"]+state[o][0],poss))
        for team,v in delta.items():
            rating[team]+=v
        for team,values in obs.items():
            s=state[team]
            weight=sum(v[2] for v in values)
            for j in (0,1):
                target=sum(v[j]*v[2] for v in values)/weight
                var=s[4+j]+4
                gain=var/(var+noise**2*70/weight)
                s[j]+=gain*(target-s[j])
                s[4+j]=max(1.,(1-gain)*var)
            s[2]=(s[2]*s[3]+sum(v[2]**2 for v in values))/(s[3]+weight)
            s[3]+=weight
    return result,dict(rating)


def season_tune(seasons):
    """Expanding seasons: pick on earlier complete seasons only, score next."""
    trials={}
    reports=[]
    for year in sorted(seasons):
        games=seasons[year]
        if not games:
            continue
        earlier=[y for y in trials if y<year]
        # Only Elo-related parameters can be identified from score-only data.
        configs=[c for c in CONFIGS if c[2]==350 and c[3]==12 and c[4]==0]
        selected=min(configs,key=lambda c:sum(trials[y][c] for y in earlier)/len(earlier)) if earlier else (18.,40.,350.,12.,0.,0.)
        priors={}
        if seasons.get(year-1):
            _,priors=replay(seasons[year-1],{},(18.,40.,350.,12.,0.,0.))
        results={}
        for c in configs:
            rows,_=replay(games,{},c,priors)
            results[c]=metrics(rows,"candidate")["brier"]
            if c==selected:
                chosen=rows
        if earlier:
            reports.append({"season":year,"trainingSeasons":earlier,"config":selected,
                            "candidate":metrics(chosen,"candidate"),
                            "reference":metrics(replay(games,{},(18.,40.,350.,12.,0.,0.))[0],"candidate")})
        trials[year]=results
    return reports


def current_tune(games, boxes, priors):
    """Nested expanding date blocks: select on dates before each held-out block."""
    # Replaying each configuration is causal; selection uses only completed
    # earlier date blocks, and no evaluation row is used in its own selection.
    days=sorted({g["date"] for g in games})
    if len(days)<8:
        return {"blocks":[],"status":"insufficient-dates"}
    allrows={c:replay(games,boxes,c,priors)[0] for c in CONFIGS}
    ref=(18.,40.,350.,12.,0.,0.)
    output=[]
    for i in range(7,len(days),7):
        before=set(days[:i]); test=set(days[i:i+7])
        ranked=[]
        for c,rows in allrows.items():
            prior=[r for r in rows if r["date"] in before]
            ranked.append((metrics(prior,"candidate")["brier"]+.0002*(c[4]>0),c))
        config=min(ranked)[1]
        rows=[r for r in allrows[config] if r["date"] in test]
        baseline=[r for r in allrows[ref] if r["date"] in test]
        output.append({"trainThrough":days[i-1],"testFrom":days[i],"testThrough":days[min(i+6,len(days)-1)],
                       "selected":config,"candidate":metrics(rows,"candidate"),
                       "reference":metrics(baseline,"candidate")})
    return {"blocks":output,"status":"retrospective-only"}


def _stamp(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.tzinfo is None:
        raise ValueError("Missing time zone")
    return t


FIELDS=("baselineHomeWinProbability","elo3HomeWinProbability","challengerHomeWinProbability",
        "stateSpaceHomeWinProbability","adaptiveStateSpaceHomeWinProbability","opponentAdjustedHomeWinProbability")


def frozen_rows(ledger):
    first={}
    for path in sorted((ledger/"snapshots").glob("*.json")):
        s=json.loads(path.read_text())
        at=_stamp(s["generatedAtUtc"])
        for p in s["predictions"]:
            eid=str(p["eventId"])
            if eid not in first or at<first[eid][0]:
                first[eid]=(at,s,p)
    finals={}
    for path in sorted((ledger/"settlements").glob("*.json")):
        s=json.loads(path.read_text())
        stamp=_stamp(s["generatedAtUtc"])
        for r in s["results"]:
            if r.get("espnFinalVerified") is not True:
                continue
            key=r["predictionKey"]
            if key in finals and finals[key][1]!=r:
                raise ValueError("Conflicting verified receipt")
            if key not in finals or stamp<finals[key][0]:
                finals[key]=(stamp,r)
    rows=[]
    for eid,(at,s,p) in first.items():
        start=_stamp(p["scheduledStartUtc"])
        if _stamp(s["ratingRetrievedAtUtc"])>at or at+timedelta(minutes=15)>=start:
            raise ValueError("Invalid first-pick timing")
        final=finals.get(s["snapshotId"]+":"+eid)
        if final is None:
            continue
        stamp,r=final
        if r["home"]!=p["home"] or r["away"]!=p["away"] or stamp<start:
            raise ValueError("Invalid settlement identity/timing")
        y=int(r["homeScore"]>r["awayScore"])
        if r["homeScore"]==r["awayScore"] or y!=r["observedHome"]:
            raise ValueError("Invalid independently settled score")
        values={}
        for f in FIELDS:
            v=p.get(f)
            if type(v) in (int,float) and math.isfinite(v) and 0<v<1:
                values[f]=v
        if FIELDS[0] not in values:
            continue
        rows.append({"id":eid,"date":r["actualResultDate"],"at":at,"settled":stamp,"y":y,
                     "home":p["home"],"away":p["away"],"neutral":bool(p.get("neutralSite")),
                     "p":values,"elo":values[FIELDS[0]]})
    return sorted(rows,key=lambda r:(r["date"],r["id"]))


def regime(row):
    confidence=max(row["elo"],1-row["elo"])
    return ("neutral" if row["neutral"] else "listed-home")+(
        ":close" if confidence<.60 else ":moderate" if confidence<.75 else ":strong")


def adaptive(rows):
    """Reconstructed blend; weights learned before original capture/settlement.

    Candidates compete on identical availability; 60% incumbent floor.
    Regime-specific weights need 60 games and 8 dates, otherwise global.
    """
    result=[]
    for row in rows:
        available=tuple(f for f in FIELDS[1:] if f in row["p"])
        known=[r for r in rows if r["date"]<row["date"] and r["settled"]<row["at"]
               and all(f in r["p"] for f in available)]
        local=[r for r in known if regime(r)==regime(row)]
        train=local if len(local)>=60 and len({r["date"] for r in local})>=8 else known
        candidate=row["elo"]; weights={FIELDS[0]:1.}
        if available and len(train)>=80 and len({r["date"] for r in train})>=8:
            # Inverse-error weighted experts; shrink toward the incumbent,
            # select total expert weight using prior data only.
            skill={f:1/max(.04,sum((r["p"][f]-r["y"])**2 for r in train)/len(train))**3 for f in available}
            normalized={f:v/sum(skill.values()) for f,v in skill.items()}
            def blend(r,w):
                return (1-w)*r["elo"]+w*sum(normalized[f]*r["p"][f] for f in available)
            w=min((0.,.1,.2,.3,.4),key=lambda w:sum((blend(r,w)-r["y"])**2 for r in train)/len(train)+.001*w*w)
            candidate=blend(row,w);weights={FIELDS[0]:1-w,**{f:w*v for f,v in normalized.items()}}
        result.append({**row,"candidate":candidate,"weights":weights,"trainedGames":len(train)})
    return result


def failures(rows):
    groups=defaultdict(list)
    team=defaultdict(list)
    for r in rows:
        groups[regime(r)].append(r)
        team[r["home"]].append((r["elo"],r["y"]))
        team[r["away"]].append((1-r["elo"],1-r["y"]))
    output=[]
    for name,v in team.items():
        if len(v)>=5:
            output.append({"team":name,"games":len(v),"meanProbabilityBias":sum(p-y for p,y in v)/len(v),
                           "brier":sum((p-y)**2 for p,y in v)/len(v)})
    return {"regimes":{g:{"elo":metrics(v,"elo"),"adaptive":metrics(v,"candidate"),
                           "descriptiveOnly":len(v)<30 or len({r["date"] for r in v})<6} for g,v in groups.items()},
            "largestTeamBias":sorted(output,key=lambda t:abs(t["meanProbabilityBias"]),reverse=True)[:20],
            "largestErrors":[{"id":r["id"],"date":r["date"],"home":r["home"],"away":r["away"],
                              "elo":r["elo"],"observedHome":r["y"]} for r in
                             sorted(rows,key=lambda r:(r["elo"]-r["y"])**2,reverse=True)[:20]]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--current",type=Path,required=True)
    p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--summary-limit",type=int,default=24)
    a=p.parse_args()
    load=lambda n:json.loads((a.current/n).read_text())
    ratings=load("2027.json")
    games=load("2027-games.json")
    boxes=load("2027-source-game-boxes.json")
    if games["retrievedAtUtc"]!=ratings["retrievedAtUtc"] or len(games["games"])!=ratings["regularSeasonGames"]:
        raise ValueError("Current source manifest mismatch")
    records=games["games"]
    enriched=enrich(a.ledger,ratings,records,boxes,a.summary_limit)
    try:
        headers=header_audit(fetch_csv(BOX_URL))
    except (OSError,ValueError) as exc:
        headers={"status":"unavailable","error":type(exc).__name__}
    try:
        past,history=historical_sources()
    except (OSError,ValueError,KeyError) as exc:
        past,history={},{"status":"unavailable","error":type(exc).__name__}
    stable={t["name"]:str(t.get("espnSourceTeamId") or "") for t in ratings["teams"]}
    counts=defaultdict(int)
    for ident in stable.values():counts[ident]+=1
    current_ids={n:i for n,i in stable.items() if i and counts[i]==1}
    current=[]
    for g in records:
        if g["home"] in current_ids and g["away"] in current_ids:
            current.append({**g,"home":current_ids[g["home"]],"away":current_ids[g["away"]],"neutral":None})
    priors={}
    if past.get(2026):
        _,priors=replay(past[2026],{},(18.,40.,350.,12.,0.,0.))
    archive=adaptive(frozen_rows(a.ledger))
    report={"schemaVersion":1,"researchOnly":True,"automaticPromotion":False,
            "generatedAtUtc":datetime.now(timezone.utc).isoformat(),"sourceHeaders":headers,
            "boxSupplement":enriched["supplementAudit"],"completeFourFactorGames":enriched["completeFourFactorGames"],
            "historicalIdentity":history,"currentIdentityGames":len(current),"currentScoreGames":len(records),
            "verifiedPriorTeams":len(set(priors)&set(current_ids.values())),
            "historicalTuning":season_tune(past),
            "currentTuning":current_tune(current,{b["id"]:b for b in enriched["games"]},priors),
            "adaptive":{"elo":metrics(archive,"elo"),"candidate":metrics(archive,"candidate"),
                        "weightedGames":sum(r["weights"][FIELDS[0]]<1 for r in archive),
                        "policy":"reconstructed, not first-published, prior settlement publication clock enforced"},
            "failureAnalysis":failures(archive),
            "limitations":["Unknown current/historical neutral designation means no home bonus; do not infer venue.",
                           "Historical alias lineage and final scores are source-derived, not independently settled ESPN/NCAA pairs.",
                           "Retrospective boxes and priors were not necessarily available at original capture; never grade as live.",
                           "Enriched raw factors are audited but not yet used by latent replay; production Elo unchanged."]}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    a.out.with_name("march-enriched-boxes.json").write_text(json.dumps(enriched,indent=2,allow_nan=False)+"\n")
    print("March research:",len(archive),"verified first picks;",enriched["completeFourFactorGames"],"complete factor games")


if __name__=="__main__":
    main()
