"""Verified ESPN historical training table and source-coverage manifest.

Retrospective provider extracts; not archived pregame availability.
Source namespaces never mixed. Outcome labels separated from prior features.
"""
from __future__ import annotations
import argparse,csv,gzip,hashlib,io,json,math
from collections import Counter,defaultdict
from datetime import date,datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from . import player_adjusted as player
from .player_intelligence import parse,ident,integer,totals,empty,add,profile
from .state_space_v2 import Filter,BASE
from .reference import canonical

VERSION="historical-integration-v1"
YEARS=tuple(range(2021,2027))
GROUP_TAG="mbb_groups"
ROOT="https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
GROUP=(632865565,78803,"7d4e5e9056cb5c9267b9ae972c9ac0a25299c96111b40d3901b3066efa402f86")
MEMBERS={
2021:(632865884,29849,"3c8ffd30127200e4668755b409b55621dec29118c724fccc24310a1663078806"),
2022:(632865890,29689,"87035a4b0e848d5ece9aecce83acfb523f1ede36499b0f5bf581aaf7eedfffd1"),
2023:(632865905,29544,"6ca9e40c0e692e593b405161562a714ac5fc96d8f0577a29825e517ff1de66d1"),
2024:(632865916,29466,"3dfb31855cd6aeaaa7d0219bc2bca9e1c3ba11b89339a78a66074e620aa35e79"),
2025:(632865922,29607,"dc5a52dcb83d1bbc4e9d7bdbec2b9c458e25f275369c7578e8c86c3052f12e6f"),
2026:(632865946,29688,"239dba7652b9c05f17ec682f5a12e3d8677c2e99355309b85dae9aeb39e10cea")}
ROSTERS={2025:(476259478,1114437,"8ae51a63865046583035ab913183d53e69d002171597e2d409343081b618463e"),2026:(540065829,1070077,"0f7863fc4c0e283833ab1537253bf5229eb967b9b9b00e27ad1b128945cbfea3")}
VENUE_FIELDS=("venue_id","venue_full_name","venue_address_city","venue_address_state")
ROSTER_TAG="espn_mens_college_basketball_rosters"
def request(url):
    return Request(url,headers={"User-Agent":"MarchHistoricalIntegration/1.0","Accept":"application/vnd.github+json"})
def fetch(tag,name,pin,folder):
    aid,size,sha=pin;url=ROOT+tag+"/"+name
    path=folder/name
    with urlopen(request(f"https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/assets/{aid}"),timeout=30) as resp:meta=json.load(resp)
    if meta.get("id")!=aid or meta.get("name")!=name or meta.get("size")!=size or meta.get("browser_download_url")!=url or meta.get("digest")!="sha256:"+sha:raise ValueError("Source asset identity changed: "+name)
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
        with urlopen(request(url),timeout=90) as resp:raw=resp.read(size+1)
        if len(raw)!=size or hashlib.sha256(raw).hexdigest()!=sha:raise ValueError("Source digest mismatch: "+name)
        folder.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    return path,{"assetId":aid,"bytes":size,"sha256":sha,"url":url}
def csv_rows(path,fields):
    with path.open(encoding="utf-8-sig",newline="") as fp:
        reader=csv.DictReader(fp)
        if not set(fields)<=set(reader.fieldnames or []):raise ValueError("Missing CSV schema: "+path.name)
        return list(reader)
def group_members(groups,members,y):
    valid=defaultdict(set)
    for r in groups:
        if r["league"]=="mbb" and str(r["season"])==str(y) and r["group_id"]:
            valid[r["group_id"]].add((r["level"].casefold(),r["name"]))
    clean={k:next(iter(v)) for k,v in valid.items() if len(v)==1}
    di={k for k,(l,n) in clean.items() if l=="subdivision" and canonical(n) in ("division i","ncaa division i")}
    if not di:raise ValueError("Missing Division I group")
    candidates=defaultdict(set)
    for r in members:
        if r["league"]!="mbb" or str(r["season"])!=str(y):continue
        try:t=ident(r["team_id"])
        except (TypeError,ValueError):continue
        sub=r["subdivision_id"];conf=r["conference_id"]
        if sub not in clean or clean[sub][0]!="subdivision":continue
        # Explicit subdivision source, no inferred status from conference name.
        c=conf if conf in clean and clean[conf][0]=="conference" else None
        candidates[t].add((sub in di,c))
    return {t:{"di":v[0],"conferenceId":v[1]} for t,vs in candidates.items() if len(vs)==1 for v in vs}
def venue_index(rows,schedule):
    candidates=defaultdict(set)
    for r in rows:
        try:
            gid=ident(r["game_id"]);v=ident(r["venue_id"])
            if gid not in schedule:continue
            s=schedule[gid]
            if ident(r["home_id"])!=s["home"] or ident(r["away_id"])!=s["away"] or str(r["game_date"])[:10]!=s["date"] or integer(r["home_score"])!=s["h"] or integer(r["away_score"])!=s["a"]:continue
            name,city,state=(str(r[k] or "").strip() for k in VENUE_FIELDS[1:])
            candidates[gid].add((v,name,city,state))
        except (KeyError,ValueError,TypeError):continue
    return {g:{"id":v[0],"name":v[1] or None,"city":v[2] or None,"state":v[3] or None} for g,vs in candidates.items() if len(vs)==1 for v in vs}
def roster_audit(rows,year,observed):
    # Season roster snapshot is descriptive only; never supplies pregame input.
    listed=set();owners=defaultdict(set)
    for r in rows:
        try:
            if integer(r["season"])!=year:continue
            t,a=ident(r["team_id"]),ident(r["athlete_id"]);listed.add((t,a));owners[a].add(t)
        except (KeyError,ValueError,TypeError):continue
    actual={(t,a) for g in observed for t,s in g["sides"].items() for a,p in s["players"].items() if p["minutes"]>0}
    return {"listedTeamAthletes":len(listed),"observedTeamAthletes":len(actual),"observedAlsoListed":len(actual&listed),
        "listedNotObserved":len(listed-actual),"observedNotListed":len(actual-listed),"multiTeamListedAthletes":sum(len(v)>1 for v in owners.values()),
        "pregameEligible":False}
def conference_mean(model,members,group,exclude):
    if group is None:return None
    states=[s.mean for tid,s in model.states.items() if str(tid) not in exclude and s.games>=4 and members.get(str(tid),{}).get("di") is True and members[str(tid)].get("conferenceId")==group]
    # No target participants in either mean, prior-day ratings only.
    return {"meanSkill":(sum(states)+8*1500)/(len(states)+8),"observedTeams":len(states)} if len(states)>=4 else None
def build_rows(year,schedule,member,venues,player_games,previous, *, target_ids=None):
    prior,owners=totals(previous);observed=defaultdict(lambda:defaultdict(empty));counts=Counter()
    by={g["id"]:g for g in player_games};model=Filter(BASE)
    days=defaultdict(list);last={};rows=[]
    for s in schedule.values():days[s["date"]].append(s)
    for day,batch in sorted(days.items()):
        for s in sorted(batch,key=lambda x:x["id"]):
            if target_ids is not None and s["id"] not in target_ids:continue
            h,a=s["home"],s["away"];hm,am=member.get(h,{}),member.get(a,{})
            if hm.get("di") is not True or am.get("di") is not True:continue
            cg,dg=hm.get("conferenceId"),am.get("conferenceId")
            v=venues.get(s["id"]);g=by.get(s["id"])
            if g and (g["date"]!=day or set(g["sides"])!={h,a} or (g["sides"][h]["score"],g["sides"][a]["score"])!=(s["h"],s["a"])):raise ValueError("Player alignment changed")
            def earlier(t,group):
                prev=last.get(t);loc=prev[1] if prev else None
                return {"conferenceId":group,"conferenceStrength":conference_mean(model,member,group,{h,a}),
                    "daysSincePreviousGame":(date.fromisoformat(day)-date.fromisoformat(prev[0])).days if prev else None,
                    "previousVenueId":loc["id"] if loc else None,
                    "previousVenueChanged":v["id"]!=loc["id"] if loc and v else None,
                    "previousStateChanged":v["state"]!=loc["state"] if loc and v and loc["state"] and v["state"] else None,
                    "observedRotation":profile(t,observed[t],prior,owners) if counts[t]>=3 else None}
            rows.append({"season":year,"gameId":s["id"],"date":day,"homeId":h,"awayId":a,
                "context":{"neutralSite":s["neutral"],"venue":v,"sameConference":cg==dg if cg and dg else None},
                "features":{"home":earlier(h,cg),"away":earlier(a,dg)},
                "labels":{"homeScore":s["h"],"awayScore":s["a"],"homeWin":int(s["h"]>s["a"])}})
        # Score update uses all valid source finals, not only matched D-I rows.
        model.update_day([(int(s["home"]),int(s["away"]),s["h"]-s["a"],"unknown") for s in sorted(batch,key=lambda x:x["id"])])
        update=defaultdict(list)
        for s in batch:
            for t in (s["home"],s["away"]):update[t].append(venues.get(s["id"]))
            g=by.get(s["id"])
            if g:
                if g["date"]!=day or set(g["sides"])!={s["home"],s["away"]} or (g["sides"][s["home"]]["score"],g["sides"][s["away"]]["score"])!=(s["h"],s["a"]):raise ValueError("Player alignment changed")
                for t,side in g["sides"].items():
                    counts[t]+=1
                    for a,p in side["players"].items():add(observed[t][a],p)
        for t,vs in update.items():
            # Multiple games on one date: no guessed last arena or order.
            last[t]=(day,vs[0] if len(vs)==1 else None)
    return rows
def coverage(rows):
    def both(r,key):return all(r["features"][s][key] is not None for s in ("home","away"))
    return {"diGames":len(rows),"conferenceGames":sum(both(r,"conferenceId") for r in rows),
        "conferenceStrengthGames":sum(both(r,"conferenceStrength") for r in rows),
        "venueGames":sum(r["context"]["venue"] is not None for r in rows),
        "cityStateGames":sum(bool((r["context"]["venue"] or {}).get("city") and (r["context"]["venue"] or {}).get("state")) for r in rows),
        "previousVenueGames":sum(both(r,"previousVenueChanged") for r in rows),
        "previousStateGames":sum(both(r,"previousStateChanged") for r in rows),
        "rotationGames":sum(both(r,"observedRotation") for r in rows)}
def main():
    import pyarrow.parquet as pq
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--dataset",type=Path);p.add_argument("--data-dir",type=Path,default=Path("research/data/historical-integration"));a=p.parse_args()
    gp,gm=fetch(GROUP_TAG,"mbb_group_seasons.csv",GROUP,a.data_dir)
    groups=csv_rows(gp,("league","season","group_id","level","name"))
    sources={};g={};s={};members={};venues={};rosters={}
    for y in YEARS:
        mp,mm=fetch(GROUP_TAG,f"mbb_team_group_seasons_{y}.csv",MEMBERS[y],a.data_dir)
        members[y]=group_members(groups,csv_rows(mp,("league","season","team_id","subdivision_id","conference_id")),y)
        if sum(v["di"] for v in members[y].values())<300:raise ValueError("Insufficient D-I identity coverage")
        pr,pm=player.download(y,"player",a.data_dir);sr,sm=player.download(y,"schedule",a.data_dir)
        g0,pa=parse(pr,y,date(y,5,1));s[y]=player.schedule_index(sr,y);g[y]=player.align(g0,s[y])
        if len(g0)<3000 or len(s[y])<3000 or len(g[y])/len(g0)<.9 or pa["lastGameDate"]<f"{y}-03-01":raise ValueError("Incomplete historical source")
        table=pq.ParquetFile(a.data_dir/f"mbb_schedule_{y}.parquet")
        required=("game_id","game_date","home_id","away_id","home_score","away_score",*VENUE_FIELDS)
        has=set(required)<=set(table.schema_arrow.names)
        venues[y]=venue_index(table.read(columns=list(required)).to_pylist(),s[y]) if has else {}
        sources[str(y)]={"membership":mm,"player":pm,"schedule":sm,"scheduleFinals":len(s[y]),"alignedPlayerGames":len(g[y]),"playerAudit":pa,"venueSchemaAvailable":has,
            "diTeams":sum(v["di"] for v in members[y].values()),"conferenceGroups":len({v["conferenceId"] for v in members[y].values() if v["di"] and v["conferenceId"]})}
        if y in ROSTERS:
            rp,rm=fetch(ROSTER_TAG,f"rosters_{y}.parquet",ROSTERS[y],a.data_dir)
            t=pq.ParquetFile(rp)
            if not {"season","team_id","athlete_id"}<=set(t.schema_arrow.names):raise ValueError("Roster schema")
            rosters[str(y)]={"source":rm,**roster_audit(t.read(columns=["season","team_id","athlete_id"]).to_pylist(),y,g[y])}
    rows=[];annual=[]
    for y in YEARS[1:]:
        rr=build_rows(y,s[y],members[y],venues[y],g[y],g[y-1]);c=coverage(rr)
        if c["diGames"]<3000 or c["conferenceGames"]<.9*c["diGames"]:raise ValueError("Insufficient conference coverage: "+str(y))
        rows.extend(rr);annual.append({"season":y,**c})
    if len({(r["season"],r["gameId"]) for r in rows})!=len(rows):raise ValueError("Duplicate dataset key")
    # Deterministic sorted JSONL, gzip with no filename/timestamp metadata.
    payload="".join(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n" for r in rows).encode()
    archive=gzip.compress(payload,mtime=0)
    if a.dataset:
        a.dataset.parent.mkdir(parents=True,exist_ok=True);a.dataset.write_bytes(archive)
    d={"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),
        "identityNamespace":"ESPN","groupSource":gm,"sources":sources,"rosterAudit":rosters,"seasons":annual,"coverage":coverage(rows),
        "dataset":{"rows":len(rows),"sha256Uncompressed":hashlib.sha256(payload).hexdigest(),"sha256Gzip":hashlib.sha256(archive).hexdigest(),"gzipBytes":len(archive),"format":"jsonl.gz"},
        "unavailable":{"travelDistance":"No verified venue coordinates or actual travel itinerary; venue/state changes are not miles.","pregameRoster":"Season snapshots lack effective dates; audit only.","individualDefense":"No verified lineup-possession attribution in this dataset.","kaggleJoin":"Separate source identity namespace; no guessed crosswalk."},
        "policy":"ESPN game/team/athlete identifiers with pinned release digests, exact game/date/team/score joins and explicit season D-I subdivision and conference group lineage. Retrospective provider extracts may reflect later corrections. Conference strength is shrunk prior-date masked skill of other observed conference members, excluding both target participants. No same-day updates; venue transitions are previous observed event vs target scheduled venue, not itinerary, and missing prior venue remains unknown. Actual target venue metadata is retrospective, requires pregame verification for live transfer. Rotation metrics use only earlier observed games and previous-season accepted player boxes, not target lineup. Roster snapshots only audited separately. Dataset rows and labels separate; no production or ledger changes. No predictive benchmark yet."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Historical integration:",json.dumps({k:d[k] for k in ("coverage","seasons","rosterAudit","dataset","unavailable")}))
if __name__=="__main__":main()
