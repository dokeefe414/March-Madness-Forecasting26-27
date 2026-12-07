"""Read-only original-pick error accounting and postgame statistical associations."""
from __future__ import annotations
import argparse,json,math
from collections import Counter,defaultdict
from datetime import datetime,timezone,date
from pathlib import Path
from .march_forward import read_first,stamp,_metrics,ci

VERSION="first-pick-error-diagnostics-v1"
MIN_GAMES=30
MIN_DATES=6
FACTORS=("efg","threeRate","turnoverRate","offReboundRate","freeThrowRate")
def ratio(a,b):return a/b if b else None

def key(day,h,a,hs,as_):
    return (day,h,a,hs,as_) if h<a else (day,a,h,as_,hs)

def counts(box,score):
    f=box.get("factors") or {}
    needed=("fga","fgm","fg3a","fg3m","fta","ftm","orb","drb","tov")
    if not all(type(f.get(k)) is int and 0<=f[k]<=200 for k in needed):return None
    if not (30<=f["fga"]<=130 and f["fgm"]<=f["fga"] and f["fg3m"]<=min(f["fgm"],f["fg3a"]) and f["fg3a"]<=f["fga"] and f["ftm"]<=f["fta"] and f["fgm"]-f["fg3m"]<=f["fga"]-f["fg3a"]):return None
    if 2*f["fgm"]+f["fg3m"]+f["ftm"]!=score:return None
    poss=box.get("poss")
    if type(poss) not in (int,float) or not math.isfinite(poss) or not 30<=poss<=180:return None
    return {**f,"poss":poss}

def rates(x,y):
    return {"efg":(x["fgm"]+.5*x["fg3m"])/x["fga"],
            "threeRate":ratio(x["fg3m"],x["fg3a"]),"turnoverRate":x["tov"]/x["poss"],
            "offReboundRate":ratio(x["orb"],x["orb"]+y["drb"]),
            "freeThrowRate":x["fta"]/x["fga"]}

def source_boxes(ratings,games,boxes,now):
    source=ratings["retrievedAtUtc"]
    if ratings.get("mode")!="current" or any(v.get("season")!=2027 or v.get("retrievedAtUtc")!=source for v in (ratings,games,boxes)) or stamp(source)>now:
        raise ValueError("Source retrieval mismatch")
    records=games["games"]
    if len(records)!=ratings["regularSeasonGames"] or boxes["acceptedScoreGames"]!=len(records):raise ValueError("Score coverage mismatch")
    by_id={str(g["id"]):g for g in records}
    if len(by_id)!=len(records):raise ValueError("Duplicate score ID")
    indexed=defaultdict(list)
    for g in records:
        indexed[key(g["date"],g["home"],g["away"],g["homeScore"],g["awayScore"])].append(str(g["id"]))
    paired={};seen=set();rejected=Counter();groups=defaultdict(list)
    for b in boxes["games"]:
        gid=str(b["id"]);g=by_id.get(gid)
        if gid in seen or not g or any(b[k]!=g[k] for k in ("date","home","away")):raise ValueError("Invalid box source identity")
        seen.add(gid)
        h,a=counts(b["homeBox"],g["homeScore"]),counts(b["awayBox"],g["awayScore"])
        if h is None or a is None:rejected["incompleteOrInvalidNativeCounts"]+=1;continue
        if len(indexed[key(g["date"],g["home"],g["away"],g["homeScore"],g["awayScore"])])!=1:rejected["ambiguousScoreMatch"]+=1;continue
        groups[g["date"]].append((g,h,a))
    # Prior-date shooting references, calculated from the CURRENT retrieved
    # historical source, not the original pregame capture. Explicitly retrospective.
    history=defaultdict(lambda:[0,0,0])
    def expected(t,side):
        m,attempts,n=history[t]
        return 3*(side["fg3m"]-side["fg3a"]*(m+34)/(attempts+100)) if n>=3 and attempts>=30 else None
    for day,batch in sorted(groups.items()):
        for g,h,a in batch:
            ht,at=g["home"],g["away"];hr,ar=rates(h,a),rates(a,h)
            hd,ad=expected(ht,h),expected(at,a)
            d={k:hr[k]-ar[k] if hr[k] is not None and ar[k] is not None else None for k in FACTORS}
            d["turnoverRate"]=-d["turnoverRate"]
            point={"twoPoint":2*((h["fgm"]-h["fg3m"])-(a["fgm"]-a["fg3m"])),
                   "threePoint":3*(h["fg3m"]-a["fg3m"]),"freeThrow":h["ftm"]-a["ftm"]}
            if sum(point.values())!=g["homeScore"]-g["awayScore"]:raise ValueError("Point decomposition mismatch")
            paired[key(day,ht,at,g["homeScore"],g["awayScore"]) ]={"home":ht,"away":at,"contestId":str(g["id"]),"factorGap":d,"pointMargin":point,"threePointResidualGap":hd-ad if hd is not None and ad is not None else None}
        for g,h,a in batch:
            for team,side in ((g["home"],h),(g["away"],a)):
                s=history[team];s[0]+=side["fg3m"];s[1]+=side["fg3a"];s[2]+=1
    return paired,{"ratingRetrievedAtUtc":source,"acceptedScoreGames":len(records),"nativePairedGames":len(paired),"boxRejections":dict(rejected),"rawDigest":(boxes.get("nativeFactorAudit") or {}).get("sha256")}

def match_box(r,index):
    b=index.get(key(r["date"],r["home"],r["away"],r["h"],r["a"]))
    if not b:return None
    sign=1 if b["home"]==r["home"] else -1
    return {"contestId":b["contestId"],"factorGap":{k:None if v is None else sign*v for k,v in b["factorGap"].items()},
            "pointMargin":{k:sign*v for k,v in b["pointMargin"].items()},
            "threePointResidualGap":None if b["threePointResidualGap"] is None else sign*b["threePointResidualGap"]}

def conf(p):return max(p,1-p)
def correct(p,y):return None if p==.5 else (p>.5)==bool(y)
def summary(rows,label):
    m=_metrics(rows,label)
    picks=[r for r in rows if r["p"][label]!=.5]
    errors=[r for r in picks if not correct(r["p"][label],r["y"])]
    n=len(picks)
    return {**m,"dates":len({r["date"] for r in rows}),"decisivePicks":n,"wrongPicks":len(errors),"ties":len(rows)-n,
        "meanFavoriteConfidence":sum(conf(r["p"][label]) for r in picks)/n if n else None,
        "observedFavoriteWinRate":1-len(errors)/n if n else None,
        "highConfidenceMisses":sum(conf(r["p"][label])>=.8 for r in errors),
        "status":"descriptive" if n>=MIN_GAMES and len({r["date"] for r in picks})>=MIN_DATES else "small-sample"}

def factor_summary(rows,label,wrong):
    subset=[r for r in rows if r["box"] and correct(r["p"][label],r["y"]) is (not wrong)]
    out={}
    for k in (*FACTORS,"threePointResidualGap"):
        vals=[]
        for r in subset:
            b=r["box"];v=b["threePointResidualGap"] if k=="threePointResidualGap" else b["factorGap"][k]
            if v is not None:vals.append(v*(1 if r["p"][label]>.5 else -1))
        out[k]={"games":len(vals),"meanFavoriteGap":sum(vals)/len(vals) if vals else None,
                "favoriteDisadvantagedRate":sum(v<0 for v in vals)/len(vals) if vals else None}
    return {"games":len(subset),"factors":out}

def review(rows,label):
    picks=[r for r in rows if r["p"][label]!=.5]
    teams=defaultdict(list)
    for r in rows:
        p=r["p"][label]
        for t,prob,y in ((r["home"],p,r["y"]),(r["away"],1-p,1-r["y"])):
            teams[t].append((prob,y,r["date"]))
    bias=[]
    for team,items in teams.items():
        n=len(items);days=len({d for p,y,d in items})
        if n<8 or days<6:continue
        bias.append({"team":team,"games":n,"dates":days,"expectedWins":sum(p for p,y,d in items),"actualWins":sum(y for p,y,d in items),
                     "meanProbabilityBias":sum(p-y for p,y,d in items)/n})
    bias.sort(key=lambda t:(-abs(t["meanProbabilityBias"]),t["team"]))
    mistakes=[]
    for r in sorted([r for r in picks if not correct(r["p"][label],r["y"])],key=lambda r:(-conf(r["p"][label]),r["date"],r["id"]))[:20]:
        p=r["p"][label]
        mistakes.append({"eventId":r["id"],"date":r["date"],"home":r["home"],"away":r["away"],"homeScore":r["h"],"awayScore":r["a"],"homeProbability":p,"brier":(p-r["y"])**2,
            "neutral":r["neutral"],"box":r["box"],"otherModels":[{"model":k,"homeProbability":v} for k,v in sorted(r["p"].items()) if k!=label and correct(v,r["y"]) is True]})
    bands=[]
    for lo,hi in ((.5,.6),(.6,.7),(.7,.8),(.8,.9),(.9,1.)):
        g=[r for r in picks if lo<=conf(r["p"][label])<hi]
        bands.append({"low":lo,"high":hi,**summary(g,label)})
    pairs=[]
    for other in sorted({k for r in rows for k in r["p"] if k!=label}):
        matched=[r for r in rows if other in r["p"]]
        both=[r for r in matched if r["p"][label]!=.5 and r["p"][other]!=.5]
        rescues=sum(not correct(r["p"][label],r["y"]) and correct(r["p"][other],r["y"]) for r in both)
        regressions=sum(correct(r["p"][label],r["y"]) and not correct(r["p"][other],r["y"]) for r in both)
        a,b=_metrics(matched,label),_metrics(matched,other)
        pairs.append({"model":other,"pairedGames":len(matched),"decisivePairs":len(both),"rescues":rescues,"regressions":regressions,"gain":a["brier"]-b["brier"],"dateBlock95":ci(matched,other,label)})
    return {"summary":summary(rows,label),"confidence":bands,"venue":{"neutral":summary([r for r in rows if r["neutral"]],label),"listedHome":summary([r for r in rows if not r["neutral"]],label)},
        "boxCoverage":sum(r["box"] is not None for r in rows),"correctBox":factor_summary(rows,label,False),"wrongBox":factor_summary(rows,label,True),
        "teamBias":bias[:20],"teamBiasEligible":len(bias),"mistakes":mistakes,"matchedAlternatives":pairs}

def build(rows,index,source,now,first):
    if len({r["id"] for r in rows})!=len(rows):raise ValueError("Duplicate original outcome")
    joined=[{**r,"box":match_box(r,index)} for r in rows]
    labels=sorted({k for r in rows for k in r["p"]})
    return {"schemaVersion":1,"modelVersion":VERSION,"generatedAtUtc":now.isoformat(),"automaticPromotion":False,
        "firstPicks":first,"verifiedFinals":len(rows),"matchedBoxFinals":sum(r["box"] is not None for r in joined),
        "source":source,"models":{label:review([r for r in joined if label in r["p"]],label) for label in labels},
        "policy":"Original earliest picks and independent final scores only. Native counts match exact date, pair and both scores, including reversed designation; ambiguous matches withheld. Box statistics and shooting residuals are retrospective associations, NOT causal explanations or original pregame features. Shooting reference uses current-source prior-date attempts, fixed 34/100 shrinkage and actual attempts. Positive factor gap favors the chosen team (turnovers sign reversed); point decomposition is accounting, not a counterfactual. Team bias is descriptive and selected by absolute deviation, not proof of misrating. Missing and tied picks are not losses; alternative rescue and regression counts use identical decisive pairs. No prediction or promotion changes."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("ratings","games","boxes","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"));a=p.parse_args()
    now=datetime.now(timezone.utc)
    index,source=source_boxes(*(json.loads(x.read_text()) for x in (a.ratings,a.games,a.boxes)),now)
    rows,_,first=read_first(a.ledger,now);result=build(rows,index,source,now,first)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    prod=result["models"].get("Production",{})
    print("Error diagnostics:",json.dumps({"verified":result["verifiedFinals"],"matchedBoxes":result["matchedBoxFinals"],"production":prod.get("summary"),"wrongBox":prod.get("wrongBox"),"correctBox":prod.get("correctBox")}))
if __name__=="__main__":main()
