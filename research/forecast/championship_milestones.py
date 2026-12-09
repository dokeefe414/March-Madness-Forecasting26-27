"""Observed 40-before-30 scoring milestone, historical descriptive audit only."""
from __future__ import annotations
import argparse,hashlib,json,math
from collections import defaultdict,Counter
from datetime import date,datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from .march_forward import read_first
BASE="https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_pbp/"
SBASE="https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_schedules/"
PBP={2025:(64102562,"088968b7afd849b334a8c0b6212edc2a6b612471b77bae54b39547146d733f21"),2026:(90116305,"baab6fb3d177f6320a37a26f96b0f624f11aea232b1599e0e813a70f952649c4"),2027:(39538155,"3043cb1346bd97c6a48d9001083bbc8228df6cd123dfb0ea5e514e1cc9202a8d")}
SCHEDULE={2025:(1433410,"e01bf54b51c8d71b00cd8144e9a022ed170af2c2e57787b1cef672340891c45b"),2026:(1761833,"480896940f9502e537513386efa1ece6ed9cac0bcd8bd30f3493aa6254912aec")}
PF=("game_id","game_date","season","season_type","home_team_id","away_team_id","game_play_number","home_score","away_score")
SF=("game_id","game_date","season","season_type","home_id","away_id","home_score","away_score","status_type_name","status_type_completed","home_display_name","away_display_name")
def download(year,kind,folder):
    import pyarrow.parquet as pq
    size,sha=(PBP if kind=="pbp" else SCHEDULE)[year]
    name=f"play_by_play_{year}.parquet" if kind=="pbp" else f"mbb_schedule_{year}.parquet"
    url=(BASE if kind=="pbp" else SBASE)+name
    p=folder/name
    if not p.exists() or p.stat().st_size!=size or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:
        with urlopen(Request(url,headers={"User-Agent":"MarchChampionshipResearch/1.0"}),timeout=120) as f:raw=f.read(size+1)
        if len(raw)!=size or hashlib.sha256(raw).hexdigest()!=sha:raise ValueError("Pinned asset mismatch "+name)
        folder.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    file=pq.ParquetFile(p);fields=PF if kind=="pbp" else SF
    if not set(fields)<=set(file.schema_arrow.names):raise ValueError("Missing PBP/schedule fields")
    return file.iter_batches(batch_size=65536,columns=list(fields)),{"url":url,"sha256":sha,"bytes":size}

def integer(x):
    if type(x) is not int or x<0:raise ValueError("Invalid integer")
    return x
def schedule(batches,year):
    result={};bad=set()
    for batch in batches:
        for r in batch.to_pylist():
            if r["season"]!=year or r["season_type"] not in (2,3) or r["status_type_name"]!="STATUS_FINAL" or r["status_type_completed"] is not True:continue
            try:
                gid=str(integer(r["game_id"]));h,a=integer(r["home_id"]),integer(r["away_id"]);hs,as_=integer(r["home_score"]),integer(r["away_score"])
                if h==a or hs==as_ or min(hs,as_)<=0:continue
                v={"date":date.fromisoformat(str(r["game_date"])[:10]).isoformat(),"home":h,"away":a,"h":hs,"a":as_,"type":r["season_type"],"homeName":r["home_display_name"],"awayName":r["away_display_name"]}
                if gid in result:bad.add(gid)
                result[gid]=v
            except (ValueError,TypeError):continue
    return {k:v for k,v in result.items() if k not in bad}

def crossing(plays,final):
    # Score sequence must start before first score (or first scoring play),
    # reconcile all increments, unique order, exact final. No inferred gaps.
    if not plays:raise ValueError("No plays")
    prev=(0,0);seen=set();milestone=None
    for order,h,a in sorted(plays):
        if order in seen:raise ValueError("Duplicate play order")
        seen.add(order);dh,da=h-prev[0],a-prev[1]
        if min(dh,da)<0 or max(dh,da)>3 or dh and da:raise ValueError("Score sequence discontinuity")
        if milestone is None:
            if h>=40 and a<30:milestone="home"
            elif a>=40 and h<30:milestone="away"
        prev=(h,a)
    if prev!=final:raise ValueError("Final score mismatch")
    return milestone

def collect(batches,expected,year):
    games=defaultdict(list);bad=set()
    for batch in batches:
        for r in batch.to_pylist():
            if r["season"]!=year or r["season_type"]!=2:continue
            gid=str(r["game_id"]);g=expected.get(gid)
            if not g or g["type"]!=2:continue
            try:
                if (r["home_team_id"],r["away_team_id"])!=(g["home"],g["away"]) or str(r["game_date"])[:10]!=g["date"]:raise ValueError("PBP identity")
                games[gid].append((integer(r["game_play_number"]),integer(r["home_score"]),integer(r["away_score"])))
            except (ValueError,TypeError):bad.add(gid)
    out=[];reasons=Counter()
    for gid,g in expected.items():
        if g["type"]!=2:continue
        if gid in bad:reasons["identityOrInvalidPlay"]+=1;continue
        try:
            m=crossing(games.get(gid), (g["h"],g["a"]))
            out.append({"id":gid,**g,"milestone":m})
        except ValueError as exc:reasons[str(exc)]+=1
    return out,dict(reasons)

def stats(rows,team=None):
    n=hits=wins=losses=0
    for g in rows:
        if team is not None and team not in (g["home"],g["away"]):continue
        n+=1;m=g["milestone"]
        if m is None:continue
        if team is not None and g[m]!=team:continue
        hits+=1
        if (m=="home")== (g["h"]>g["a"]):wins+=1
        else:losses+=1
    return {"games":n,"hits":hits,"winsAfterHit":wins,"lossesAfterHit":losses,"hitRate":hits/n if n else None,"winAfterHit":wins/hits if hits else None}

def current_expected(ratings,verified):
    ids={t["name"]:str(t.get("espnSourceTeamId") or "") for t in ratings["teams"]}
    counts=Counter(ids.values());di={t["name"] for t in ratings["teams"] if t.get("divisionIConfirmed") is True}
    result={}
    for g in verified:
        h,a=ids.get(g["home"]),ids.get(g["away"])
        if g["home"] not in di or g["away"] not in di or not h or not a or not h.isdecimal() or not a.isdecimal() or counts[h]!=1 or counts[a]!=1:continue
        result[g["id"]]={"date":g["date"],"home":int(h),"away":int(a),"h":g["h"],"a":g["a"],"type":2}
    return result

def build(folder,ratings,ledger,profile,ap,now):
    if ratings["retrievedAtUtc"]!=profile["stage"]["retrievedAtUtc"]:raise ValueError("Rating/profile stamp mismatch")
    elapsed=profile["stage"]["elapsedDays"];reports={};champions=[]
    # Last tournament final is checked against the independently pinned
    # championship score and ESPN winner identity for these two seasons.
    expected_champ={2025:(57,65,63,"Florida"),2026:(130,69,63,"Michigan")}
    for y in (2025,2026):
        sb,sm=download(y,"schedule",folder);s=schedule(sb,y)
        final=[g for g in s.values() if g["type"]==3]
        if not final:raise ValueError("Missing postseason")
        day=max(g["date"] for g in final);last=[g for g in final if g["date"]==day]
        t,w,l,name=expected_champ[y]
        matching=[g for g in last if (g["home"] if g["h"]>g["a"] else g["away"])==t and (max(g["h"],g["a"]),min(g["h"],g["a"]))==(w,l)]
        if len(matching)!=1:raise ValueError("Championship source mismatch "+str(y))
        regular={k:g for k,g in s.items() if g["type"]==2};first=min(date.fromisoformat(g["date"]) for g in regular.values())
        stage={k:g for k,g in regular.items() if (date.fromisoformat(g["date"])-first).days<=elapsed}
        batches,meta=download(y,"pbp",folder);rows,rej=collect(batches,stage,y)
        reports[str(y)]={"expected":len(stage),"accepted":len(rows),"rejected":rej,"source":meta,"schedule":sm,**stats(rows)}
        champions.append({"season":y,"team":name,"expectedGames":sum(t in (g["home"],g["away"]) for g in stage.values()),**stats(rows,t)})
    verified,_,_=read_first(ledger,now);expected=current_expected(ratings,verified)
    batches,meta=download(2027,"pbp",folder);rows,rej=collect(batches,expected,2027)
    reports["2027"]={"expected":len(expected),"accepted":len(rows),"rejected":rej,"source":meta,**stats(rows)}
    # Latest already captured AP edition, no future poll or silent name join.
    weeks=[w for w in ap.get("weeks",[]) if w.get("status")=="ready" and w["sourceWeekStart"]<=profile["stage"]["asOf"] and w.get("matchedApTeams")==25]
    week=max(weeks,key=lambda w:w["sourceWeekStart"]) if weeks else None
    ranked={str(t["espnTeamId"]):t["apRank"] for t in week["teams"]} if week else {}
    ids={t["teamId"]:str(t.get("espnSourceTeamId") or "") for t in ratings["teams"]};counts=Counter(ids.values())
    teams=[]
    for t in profile["teams"]:
        ident=ids.get(t["teamId"],"")
        if ident.isdecimal() and counts[ident]==1:
            teamstats=stats(rows,int(ident))
            teams.append({"teamId":t["teamId"],"team":t["team"],"apRank":ranked.get(ident) if week else None,**teamstats})
    return {"schemaVersion":1,"modelVersion":"championship-milestones-v1","ratingRetrievedAtUtc":ratings["retrievedAtUtc"],"asOf":profile["stage"]["asOf"],"historicalChampions":champions,"sourceAudit":reports,"teams":teams,"apWeek":week["sourceWeekStart"] if week else None,
      "policy":"40 points before opponent reaches 30, at most one qualifying team per game. Requires monotone complete scoring sequence and exact final. Historical schedule includes non-DI opponents; current subset uses independently verified D-I first picks, not all games. Two champions only: descriptive, no exclusion threshold or title probability. AP is latest already captured full current poll; no dated historical AP benchmark yet. Unranked and insufficient play-by-play are distinct from historical failure."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("ratings","profile","ap","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"));p.add_argument("--data-dir",type=Path,default=Path("research/data/championship-pbp"));a=p.parse_args()
    d=build(a.data_dir,json.loads(a.ratings.read_text()),a.ledger,json.loads(a.profile.read_text()),json.loads(a.ap.read_text()),datetime.now(timezone.utc))
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Milestone evidence:",json.dumps({k:d[k] for k in ("historicalChampions","sourceAudit","apWeek")}))
if __name__=="__main__":main()
