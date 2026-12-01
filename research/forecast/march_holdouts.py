"""Modern source-linked season holdouts, independent from public-pick ledger.

Fixed candidate definitions; 2024 warmup, 2025/2026 tests. No use of 2027,
no fitting on held-out outcomes except causal prior-day in-season updates.
"""
from __future__ import annotations
import argparse,csv,io,json,math,random
from collections import defaultdict,Counter
from datetime import date,datetime,timezone
from pathlib import Path
from .core import Game
from .elo_v3 import replay,metrics,_paired_cohort
from .elo_v2 import Elo2Engine
from .march_identity import historical_records,digest,CROSSWALK_URL
from .march_strength import replay as prior_replay
from .march_pregame import ScoreDistribution
from .native_factors import native_factors
from .live import SOURCE_URL,fetch_csv
from .reference import TEAM_URL
from .efficiency import BOX_URL

YEARS=(2024,2025,2026)
MODELS=("elo2","scoreOnly","efficiency","fourFactors","carryover","scoreDistribution")
# Predeclared prior scales: exploratory comparisons, never auto-select winner.
SCALES=(0.,.25,.55,.8)
BASELINE="efficiency"

def historical_boxes(raw,records,year):
    """Join source contest + stable ESPN team ID + both final scores.
    Source name is not used as cross-season identity. Withhold duplicate rows.
    """
    known={str(g["id"]):g for g in records}
    sides={};bad=set();reasons=Counter()
    for row in csv.DictReader(io.StringIO(raw)):
        gid=str(row.get("contest_id","")).strip()
        g=known.get(gid)
        if not g or str(row.get("season"))!=str(year):continue
        tid=str(row.get("team_espn_team_id") or "").strip()
        if tid not in (g["home"],g["away"]):
            reasons["unknownTeamId"]+=1;continue
        key=(gid,tid)
        if key in sides or key in bad:
            bad.add(key);reasons["duplicate"]+=1;continue
        own,other=(g["homeScore"],g["awayScore"]) if tid==g["home"] else (g["awayScore"],g["homeScore"])
        try:
            if str(row.get("home_espn_team_id") or "").strip()!=g["home"] or str(row.get("away_espn_team_id") or "").strip()!=g["away"]:
                raise ValueError("Venue identity mismatch")
            factors=native_factors(row,own,other)
            op,dp=float(row["o_poss"]),float(row["d_poss"])
            off,defence=float(row["ortg"]),float(row["drtg"])
            if not all(math.isfinite(v) for v in (op,dp,off,defence)) or not (30<=op<=180 and 30<=dp<=180 and 25<=off<=250 and 25<=defence<=250):
                raise ValueError("Unusable metrics")
            # Recompute a plausibility check; provider ratings may be rounded.
            if abs(off-own/op*100)>3 or abs(defence-other/dp*100)>3:
                raise ValueError("Efficiency inconsistent with points/possessions")
            sides[key]={"off":off,"def":defence,"poss":(op+dp)/2,"factors":factors}
        except (KeyError,TypeError,ValueError,ZeroDivisionError):
            bad.add(key);reasons["invalidBox"]+=1
    pairs={}
    for gid,g in known.items():
        h,a=(gid,g["home"]),(gid,g["away"])
        if h in bad or a in bad or h not in sides or a not in sides:continue
        pairs[gid]={"homeBox":sides[h],"awayBox":sides[a]}
    return pairs,{"completePairs":len(pairs),"eligibleScoreGames":len(records),
                  "coverage":len(pairs)/len(records) if records else 0.,"rejections":dict(reasons),
                  "sha256":digest(raw)}

def fixtures(records,year,boxes):
    out=[];pairs={}
    for g in records:
        home,away=int(g["home"]),int(g["away"])
        hs,as_=g["homeScore"],g["awayScore"]
        win=hs>as_
        # Schedule designations are not reliable neutral-site truth.
        day=(date.fromisoformat(g["date"])-date(year-1,11,1)).days
        f=Game(year,day,home if win else away,away if win else home,max(hs,as_),min(hs,as_),"N",str(g["id"]))
        out.append(f)
        if str(g["id"]) in boxes:
            b=boxes[str(g["id"])]
            pairs[f.contest_id]={"winnerId":f.winner,"loserId":f.loser,"dayNum":day,
                                 "winner":b["homeBox" if win else "awayBox"],
                                 "loser":b["awayBox" if win else "homeBox"]}
    return out,pairs

def priors_for(history,year,scale):
    # Matches production research carryover policy; previous season required.
    if year-1 not in history:return {}
    result={}
    for ident in history[year-1]:
        values=[(w,history[y][ident]) for y,w in ((year-1,.65),(year-2,.25),(year-3,.10))
                if y in history and ident in history[y]]
        delta=sum(w*max(-160,min(160,v-1500)) for w,v in values)/sum(w for w,v in values)
        result[int(ident)]=1500+scale*delta
    return result

def score_replay(records,boxes):
    model=ScoreDistribution();groups=defaultdict(list);pred={}
    for g in records:groups[g["date"]].append(g)
    for day,batch in sorted(groups.items()):
        for g in batch:
            p=model.predict(g["home"],g["away"],True)
            if p:
                hp=p["winProbability"]
                pred[str(g["id"])]={"p":hp if int(g["home"])<int(g["away"]) else 1-hp,
                    "marginError":abs(p["margin"]-(g["homeScore"]-g["awayScore"])),
                    "totalError":abs(p["total"]-(g["homeScore"]+g["awayScore"])),
                    "marginCovered":int(abs(p["margin"]-(g["homeScore"]-g["awayScore"]))<=1.645*p["marginSigma"]),
                    "totalCovered":int(abs(p["total"]-(g["homeScore"]+g["awayScore"]))<=1.645*p["totalSigma"])}
        model.update_day(batch,boxes)
    return pred

def compare(rows,model,baseline=BASELINE):
    eligible=[r for r in rows if model in r and baseline in r]
    a,b=metrics(eligible,baseline),metrics(eligible,model)
    # Block by calendar day WITHIN season; no IID game assumption.
    blocks=defaultdict(list)
    for r in eligible:
        blocks[(r["season"],r["day"])].append((r[baseline]-r["y"])**2-(r[model]-r["y"])**2)
    interval=None
    if len(blocks)>=20 and len(eligible)>=150:
        groups=[(sum(v),len(v)) for v in blocks.values()];rng=random.Random(202703)
        draws=[]
        for _ in range(600):
            sampled=[groups[rng.randrange(len(groups))] for _ in groups]
            draws.append(sum(x[0] for x in sampled)/sum(x[1] for x in sampled))
        draws.sort();interval=[round(draws[15],6),round(draws[584],6)]
    return {"model":model,"baseline":baseline,"pairedGames":len(eligible),
            "baselineMetrics":a,"candidateMetrics":b,
            "brierGain":round(a["brier"]-b["brier"],6) if eligible else None,
            "dateBlockGain95":interval}

def evaluate_season(records,boxes,year,history):
    games,pairs=fixtures(records,year,boxes)
    carry=priors_for(history,year,.55)
    if not carry:raise ValueError("Prior season unavailable")
    e2=Elo2Engine(carry).fit(games,{})
    variants={"scoreOnly":replay(games,stats_variant="scoreOnly"),
              "efficiency":replay(games,paired_boxes=pairs,stats_variant="efficiency"),
              "fourFactors":replay(games,paired_boxes=pairs,stats_variant="fourFactors"),
              "carryover":replay(games,priors=carry,paired_boxes=pairs,stats_variant="fourFactors")}
    for s in SCALES:
        if s not in (0.,.55):
            variants[f"prior{int(s*100)}"]=replay(games,priors=priors_for(history,year,s),paired_boxes=pairs,stats_variant="fourFactors")
    indexed={k:{r["contestId"]:r for r in v["rows"]} for k,v in variants.items()}
    scored=score_replay(records,boxes)
    rows=[]
    for r in _paired_cohort(e2.game_receipts,variants["fourFactors"]["rows"]):
        key=r["contestId"]
        row={"season":year,"day":r["day"],"y":r["y"],"elo2":r["elo2"],
             "factorEligible":r["fourFactorsUsed"],"priorMatched":len(carry)}
        for k,idx in indexed.items():
            v=idx[key]
            if v["day"]!=r["day"] or v["y"]!=r["y"]:raise ValueError("Cohort mismatch")
            row[k]=v["elo3"]
        if key in scored:
            row["scoreDistribution"]=scored[key]["p"]
            row["score"]=scored[key]
        rows.append(row)
    return rows

def summary(rows):
    common=[r for r in rows if all(k in r for k in MODELS)]
    factors=[r for r in rows if r["factorEligible"]]
    score=[r["score"] for r in rows if "score" in r]
    return {"games":len(rows),"commonGames":len(common),"common":{k:metrics(common,k) for k in MODELS},
            "comparisons":[compare(rows,k) for k in MODELS if k!=BASELINE],
            "factorEligible":compare(factors,"fourFactors"),
            "earlySeasonPrior":compare([r for r in rows if r["day"]<=45],"carryover","fourFactors"),
            "priorSensitivity":[compare(rows,k,"fourFactors") for k in ("prior25","carryover","prior80")],
            "score":{"games":len(score),**{k:sum(s[k] for s in score)/len(score) if score else None for k in ("marginError","totalError","marginCovered","totalCovered")}}}

def build(fetch=fetch_csv):
    history={};all_rows=[];audits=[];results=[]
    crosswalk=fetch(CROSSWALK_URL)
    for year in YEARS:
        urls={"schedule":SOURCE_URL.replace("2027",str(year)),
              "directory":TEAM_URL.replace("2027",str(year)),
              "boxes":BOX_URL.replace("2027",str(year)),"crosswalk":CROSSWALK_URL}
        try:
            records,proof=historical_records(fetch(urls["schedule"]),fetch(urls["directory"]),crosswalk,year)
            if not records:
                audits.append({**proof,"sources":urls,"status":"withheld-identity"});continue
            boxes,bproof=historical_boxes(fetch(urls["boxes"]),records,year)
            audit={**proof,"sources":urls,"boxAudit":bproof,"status":"ready" if bproof["coverage"]>=.70 else "withheld-box-coverage"}
            audits.append(audit)
            if year-1 in history and bproof["coverage"]>=.70:
                rows=evaluate_season(records,boxes,year,history)
                results.append({"season":year,**summary(rows)})
                all_rows.extend(rows)
            # Current season contributes only to a LATER season's prior.
            _,history[year]=prior_replay(records,{},(24.,40.,350.,12.,0.,0.))
        except (ValueError,OSError,KeyError,TypeError) as exc:
            audits.append({"season":year,"status":"withheld-error","error":type(exc).__name__,"sources":urls})
    return {"schemaVersion":1,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
            "status":"ready" if len(results)==2 else "partial" if results else "unavailable",
            "holdoutSeasons":[r["season"] for r in results],"sourceAudit":audits,
            "overall":summary(all_rows),"bySeason":results,"automaticPromotion":False,
            "policy":"Fixed variants, 2024 warmup then 2025/2026 date-frozen replay. Modern source releases mutable; all schedule venues treated neutral for fair shared orientation. Retrospective not first-published. Two seasons cannot establish across-season confidence. Date-block CI descriptive, not promotion evidence."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    result=build()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("Modern holdouts:",json.dumps({"status":result["status"],"years":result["holdoutSeasons"],"sourceAudit":result["sourceAudit"],"overall":result["overall"]}))
if __name__=="__main__":main()
