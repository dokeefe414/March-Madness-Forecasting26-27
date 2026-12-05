"""Selection/seed research using only pre-cutoff score and conference features.

No automatic/at-large label is inferred. Fixed 68-team historical era only.
Train each test season on earlier seasons, never on its seed labels.
"""
from __future__ import annotations
import argparse,csv,json,math,hashlib,re,urllib.request
from collections import defaultdict
from pathlib import Path
from datetime import datetime,timezone
from .download import download_all,git_blob_sha,FILES,COMMIT
from .history import load_games
from .game_aware_elo import GameAwareEloEngine
from .core import matchup_probability

CONFERENCE_URL="https://raw.githubusercontent.com/ryanbiancavilla/march-ml-mania-2026/0b58d97bc95ca59892bd0ccd38a1c5681d096161/data/MTeamConferences.csv"
CONFERENCE_SHA="a1f99b117ddb55cab98cabf4ebb6b6d8dbb608c6"
YEARS=tuple(y for y in range(2011,2026) if y!=2020)
TEST=tuple(y for y in YEARS if y>=2019)
CUTOFFS=(35,85,132)
FEATURES=("power","winRate","schedule","qualityWins","badLosses","resume","leagueStrength","leaguePosition","sample")
FIELD=68

def conferences(path):
    with path.open(newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        if not {"Season","TeamID","ConfAbbrev"}<=set(reader.fieldnames or []):raise ValueError("Conference schema")
        result=defaultdict(dict)
        for row in reader:
            year,tid=int(row["Season"]),int(row["TeamID"]);group=row["ConfAbbrev"].strip()
            if not group or tid in result[year]:raise ValueError("Ambiguous conference membership")
            result[year][tid]=group
    return dict(result)

def seeds(path):
    result=defaultdict(dict)
    with path.open(newline="",encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            y,i=int(row["Season"]),int(row["TeamID"]);v=row["Seed"]
            m=re.fullmatch(r"[WXYZ](0[1-9]|1[0-6])[ab]?",v)
            if not m or i in result[y]:raise ValueError("Invalid seed label")
            result[y][i]=int(m[1])
    return dict(result)

def features(games,membership,cutoff):
    """No tournament labels in signature. Include all season-member teams."""
    games=[g for g in games if g.day_num<=cutoff]
    if not games or not membership:raise ValueError("No feature data")
    if any(g.winner not in membership or g.loser not in membership for g in games):
        raise ValueError("Score identity missing from conference membership")
    model=GameAwareEloEngine(home_advantage=0).fit(games,{})
    power={i:model.states[i].rating if i in model.states else 1500. for i in membership}
    return features_from_power(games,membership,power)

def features_from_power(games,membership,power):
    """Shared resume feature transform from a cutoff-frozen score-only state."""
    if set(power)!=set(membership):raise ValueError("Incomplete power state")
    order=sorted(power,key=lambda i:(-power[i],i))
    reference=power[order[min(59,len(order)-1)]]
    strong=power[order[min(49,len(order)-1)]]
    weak=power[order[min(149,len(order)-1)]]
    stats=defaultdict(lambda:[0,0,0.,0,0,0.])
    for g in games:
        for t,o,w in ((g.winner,g.loser,1),(g.loser,g.winner,0)):
            s=stats[t];s[0]+=1;s[1]+=w;s[2]+=power[o]
            s[3]+=int(w and power[o]>=strong)
            s[4]+=int(not w and power[o]<weak)
            s[5]+=w-matchup_probability(reference,power[o])
    groups=defaultdict(list)
    for i,c in membership.items():groups[c].append(i)
    rows=[]
    for i in order:
        n,w,sos,q,b,above=stats[i]
        members=groups[membership[i]]
        # 'ind' is not a conference tournament, never assign AQ.
        group_strength=sum(power[t] for t in members)/len(members)
        better=sum(power[t]>power[i] for t in members)
        position=1-better/max(1,len(members)-1)
        x=[(power[i]-1500)/100,(w+3)/(n+6),
           (sos+1500*4)/(n+4)/100-15,q/(n+5),b/(n+5),above/(n+8),
           (group_strength-1500)/100,position,math.log1p(n)]
        rows.append({"id":i,"group":membership[i],"power":power[i],"x":x,"games":n})
    return rows

def labeled(rows,truth):
    if len(truth)!=FIELD or not set(truth)<=set(r["id"] for r in rows):
        raise ValueError("Incomplete historical field or identity")
    return [{**r,"y":int(r["id"] in truth),"seed":truth.get(r["id"])} for r in rows]

def sigmoid(x):
    return 1/(1+math.exp(-max(-35,min(35,x))))

def standardized(rows,indices):
    n=len(rows);mu=[sum(r["x"][j] for r in rows)/n for j in indices]
    sd=[max(1e-6,math.sqrt(sum((r["x"][j]-m)**2 for r in rows)/n)) for j,m in zip(indices,mu)]
    return mu,sd

def vector(row,indices,mu,sd):
    return [1.]+[(row["x"][j]-m)/s for j,m,s in zip(indices,mu,sd)]

def solve(a,b):
    # Tiny regularized linear system with pivoting.
    a=[list(row)+[v] for row,v in zip(a,b)];n=len(b)
    for j in range(n):
        k=max(range(j,n),key=lambda k:abs(a[k][j]))
        a[j],a[k]=a[k],a[j];v=a[j][j]
        if abs(v)<1e-12:raise ValueError("Singular fit")
        a[j]=[x/v for x in a[j]]
        for k in range(n):
            if k==j:continue
            v=a[k][j];a[k]=[x-v*y for x,y in zip(a[k],a[j])]
    return [r[-1] for r in a]

def fit(rows,indices,seed_model=False):
    train=[r for r in rows if r["y"]] if seed_model else rows
    if not train:raise ValueError("Empty training cohort")
    mu,sd=standardized(train,indices)
    x=[vector(r,indices,mu,sd) for r in train]
    y=[r["seed"] if seed_model else r["y"] for r in train]
    d=len(x[0]);w=[0.]*d;lam=.01*len(x)
    # Ridge for seed, damped Newton for binary logistic.
    for _ in range(1 if seed_model else 18):
        grad=[0.]*d;h=[[0.]*d for _ in range(d)]
        for a,b in zip(x,y):
            p=sum(v*u for v,u in zip(a,w))
            if not seed_model:p=sigmoid(p)
            q=1. if seed_model else max(1e-7,p*(1-p))
            for i in range(d):
                grad[i]+=(b-p)*a[i]
                for j in range(i+1):h[i][j]+=q*a[i]*a[j]
        for i in range(d):
            for j in range(i):h[j][i]=h[i][j]
            h[i][i]+=lam if i else 1e-6
            if i:grad[i]-=lam*w[i]
        step=solve(h,grad)
        scale=min(1.,3/max(3.,max(map(abs,step))))
        if seed_model:scale=1.
        w=[a+scale*b for a,b in zip(w,step)]
        if max(map(abs,step))<1e-7:break
    return {"indices":list(indices),"mean":mu,"sd":sd,"weights":w,"trainingRows":len(train)}

def linear(model,row):
    return sum(a*b for a,b in zip(model["weights"],vector(row,model["indices"],model["mean"],model["sd"])))

def constrained_probabilities(logits,field):
    if not 0<field<len(logits):raise ValueError("Invalid known field size")
    lo,hi=-100.,100.
    for _ in range(70):
        mid=(lo+hi)/2
        if sum(sigmoid(v+mid) for v in logits)>field:hi=mid
        else:lo=mid
    out=[sigmoid(v+(lo+hi)/2) for v in logits]
    if abs(sum(out)-field)>1e-7:raise ValueError("Field probability mass")
    return out

def score(rows,probs,seed_preds):
    n=len(rows);ys=[r["y"] for r in rows]
    top=sorted(range(n),key=lambda i:(-probs[i],rows[i]["id"]))[:FIELD]
    hits=sum(ys[i] for i in top)
    brier=sum((p-y)**2 for p,y in zip(probs,ys))/n
    logloss=-sum(y*math.log(max(p,1e-15))+(1-y)*math.log(max(1-p,1e-15)) for p,y in zip(probs,ys))/n
    bins=[]
    for j in range(10):
        idx=[i for i,p in enumerate(probs) if min(9,int(p*10))==j]
        if idx:bins.append({"count":len(idx),"meanProbability":sum(probs[i] for i in idx)/len(idx),"observed":sum(ys[i] for i in idx)/len(idx)})
    errors=[abs(max(1,min(16,seed_preds[i]))-rows[i]["seed"]) for i in range(n) if ys[i]]
    return {"teams":n,"actualSelected":sum(ys),"topFieldHits":hits,"brier":brier,"logLoss":logloss,
            "ece":sum(b["count"]*abs(b["meanProbability"]-b["observed"]) for b in bins)/n,
            "seedMAE":sum(errors)/len(errors),"seedWithinOne":sum(e<=1 for e in errors)/len(errors),
            "seedEvaluated":len(errors),"calibration":bins}

def evaluate(data):
    reports=[]
    variants={"powerOnly":(0,),"resumeConference":tuple(range(len(FEATURES)))}
    for cutoff in CUTOFFS:
        seasons=data[cutoff];out=[]
        for year in TEST:
            train=[r for y in YEARS if y<year for r in seasons[y]]
            test=seasons[year];stats={}
            for name,idx in variants.items():
                sel=fit(train,idx);seed=fit(train,idx,True)
                p=constrained_probabilities([linear(sel,r) for r in test],FIELD)
                stats[name]=score(test,p,[linear(seed,r) for r in test])
            out.append({"season":year,"trainedThrough":max(y for y in YEARS if y<year),"trainingTeams":len(train),"models":stats})
        def aggregate(name):
            # Explicit season-level macro averages: each committee year one unit.
            metrics=[x["models"][name] for x in out]
            return {k:sum(m[k] for m in metrics)/len(metrics) for k in ("topFieldHits","brier","logLoss","ece","seedMAE","seedWithinOne")}
        baseline=aggregate("powerOnly");candidate=aggregate("resumeConference")
        gains=[x["models"]["powerOnly"]["brier"]-x["models"]["resumeConference"]["brier"] for x in out]
        reports.append({"cutoffDay":cutoff,"testSeasons":out,"powerOnly":baseline,"resumeConference":candidate,
                        "brierGain":baseline["brier"]-candidate["brier"],"positiveSeasons":sum(x>0 for x in gains),
                        "seedMAEGain":baseline["seedMAE"]-candidate["seedMAE"],
                        "eligibleForResearch":candidate["brier"]<baseline["brier"] and candidate["logLoss"]<baseline["logLoss"] and sum(x>0 for x in gains)>=4})
    return reports

def build(folder):
    raw=load_games(folder/"MRegularSeasonCompactResults.csv")
    memberships=conferences(folder/"MTeamConferences.csv")
    truth=seeds(folder/"MNCAATourneySeeds.csv")
    data={c:{} for c in CUTOFFS};audit=[]
    for y in YEARS:
        gs=raw[y];members=memberships[y]
        if max(g.day_num for g in gs)!=132:raise ValueError("Incomplete preselection season "+str(y))
        for c in CUTOFFS:data[c][y]=labeled(features(gs,members,c),truth[y])
        audit.append({"season":y,"teams":len(members),"games":len(gs),"seeded":len(truth[y]),
                      "cutoffGames":{str(c):sum(g.day_num<=c for g in gs) for c in CUTOFFS}})
    reports=evaluate(data)
    return {"schemaVersion":1,"modelVersion":"selection-walk-forward-v1","status":"ready","generatedAtUtc":datetime.now(timezone.utc).isoformat(),
            "historicalFieldSize":FIELD,"trainingSeasons":list(YEARS),"holdoutSeasons":list(TEST),"features":list(FEATURES),
            "horizons":reports,"audit":audit,"source":{"compactCommit":COMMIT,"regularSha":FILES["MRegularSeasonCompactResults.csv"],"seedsSha":FILES["MNCAATourneySeeds.csv"],"conferenceURL":CONFERENCE_URL,"conferenceSha":CONFERENCE_SHA},
            "automaticPromotion":False,"policy":"Historical 68-team whole-field selection, not AQ or at-large labels. Rolling prior-year fits; score-only neutral Elo, season membership and within-season resume features, no future games or seeds. Day 132 is a selection-day retrospective nowcast; day 35/85 are earlier forecasts. Known field total constrains probability mass, not individual bids. Seed error evaluated on actual selected teams, conditional on selection. Transfer to 76 teams and current source not validated."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    download_all(a.data_dir)
    path=a.data_dir/"MTeamConferences.csv"
    if not path.exists() or git_blob_sha(path.read_bytes())!=CONFERENCE_SHA:
        with urllib.request.urlopen(CONFERENCE_URL,timeout=90) as f:content=f.read()
        if git_blob_sha(content)!=CONFERENCE_SHA:raise ValueError("Conference blob hash mismatch")
        path.write_bytes(content)
    result=build(a.data_dir);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("Selection backtest:",json.dumps({"holdouts":result["holdoutSeasons"],"horizons":[{k:v for k,v in h.items() if k!="testSeasons"} for h in result["horizons"]]}))
if __name__=="__main__":main()
