"""Season-specific NCAA ID directory and ESPN crosswalk, no cross-year name guesses."""
from __future__ import annotations
import argparse,csv,hashlib,io,json,math
from collections import Counter,defaultdict
from datetime import date,datetime,timezone
from pathlib import Path
from .live import SOURCE_URL,fetch_csv,parse_source_date
from .reference import TEAM_URL,canonical
from .division import CROSSWALK_URL
from .march_strength import replay

SEASON_CROSSWALK=CROSSWALK_URL.rsplit("/",1)[0]+"/mbb_team_crosswalk_{year}.csv"
YEARS=(2024,2025,2026)

def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()

def season_ok(value,year):
    return str(value or "").strip().replace("–","-") in {str(year),f"{year-1}-{str(year)[-2:]}",f"{year-1}-{year}"}

def unique_map(pairs):
    by=defaultdict(set)
    for a,b in pairs:
        by[a].add(b)
    return {a:next(iter(b)) for a,b in by.items() if len(b)==1}

def directory_map(raw,year):
    reader=csv.DictReader(io.StringIO(raw))
    if not {"team","id","season"}.issubset(reader.fieldnames or ()):
        raise ValueError("Missing season team directory fields")
    return unique_map((canonical(r["team"]),str(r["id"]).strip()) for r in reader
                      if season_ok(r["season"],year) and canonical(r["team"]) and str(r["id"]).strip().isdecimal())

def crosswalk_map(raw,year):
    reader=csv.DictReader(io.StringIO(raw))
    headers=list(reader.fieldnames or ())
    # Known published column conventions only; never infer IDs by integer equality.
    ncaa=next((k for k in ("ncaa_team_id","ncaa_id") if k in headers),None)
    espn=next((k for k in ("espn_team_id","espn_id") if k in headers),None)
    if not ncaa or not espn:
        return {},headers
    pairs=[]
    for row in reader:
        if "season" in headers and not season_ok(row["season"],year):
            continue
        if "match_method" in headers and str(row["match_method"] or "").strip().casefold() in ("","unmatched","none","null","na"):
            continue
        a,b=str(row[ncaa] or "").strip(),str(row[espn] or "").strip()
        if a.isdecimal() and b.isdecimal():
            pairs.append((a,b))
    mapped=unique_map(pairs)
    # Distinct historical NCAA team IDs may not resolve to one ESPN program.
    count=Counter(mapped.values())
    return {a:b for a,b in mapped.items() if count[b]==1},headers

def historical_records(schedule,directory,crosswalk,year):
    schools=directory_map(directory,year)
    ids,headers=crosswalk_map(crosswalk,year)
    rows,seen,total=[],{},0
    for r in csv.DictReader(io.StringIO(schedule)):
        if not season_ok(r["season"],year):continue
        day=parse_source_date(r["game_date"])
        if not date(year-1,11,1)<=day<=date(year,4,30):continue
        try:h,a=int(r["home_score"]),int(r["away_score"])
        except (ValueError,TypeError):continue
        if min(h,a)<=0 or h==a:continue
        key=str(r["contest_id"])
        val=(day.isoformat(),r["home"],r["away"],h,a)
        if key in seen:
            if seen[key]!=val:raise ValueError("Conflicting historical contest")
            continue
        seen[key]=val;total+=1
        hi=ids.get(schools.get(canonical(r["home"])))
        ai=ids.get(schools.get(canonical(r["away"])))
        if hi and ai and hi!=ai:
            rows.append(dict(id=key,date=day.isoformat(),home=hi,away=ai,homeScore=h,awayScore=a,neutral=None))
    # Non-DI opponents may not have ESPN IDs. Require ample identified fixtures
    # and a complete date span; report the exact denominator, never impute.
    eligible=bool(total>=4000 and len(rows)>=3500 and len(rows)/total>=.65 and
                  min(g["date"] for g in rows)<=f"{year-1}-11-30" and
                  max(g["date"] for g in rows)>=f"{year}-03-20")
    return rows if eligible else [],{"season":year,"sourceGames":total,"matchedGames":len(rows),
        "coverage":len(rows)/total if total else 0.,"directoryTeams":len(schools),
        "crosswalkTeams":len(ids),"crosswalkColumns":headers,"eligible":eligible,
        "sourceDigests":{"schedule":digest(schedule),"directory":digest(directory),"crosswalk":digest(crosswalk)}}

def build(ratings,fetch=fetch_csv):
    if ratings.get("season")!=2027 or ratings.get("mode")!="current":
        raise ValueError("Current rating artifact required")
    source_ids={t["name"]:str(t.get("espnSourceTeamId") or "") for t in ratings["teams"]}
    counts=Counter(source_ids.values())
    unique={n:i for n,i in source_ids.items() if i.isdecimal() and counts[i]==1}
    reports=[];history={}
    for year in YEARS:
        urls={"schedule":SOURCE_URL.replace("2027",str(year)),
              "directory":TEAM_URL.replace("2027",str(year)),
              "crosswalk":SEASON_CROSSWALK.format(year=year)}
        try:
            raws={k:fetch(url) for k,url in urls.items()}
            games,audit=historical_records(raws["schedule"],raws["directory"],raws["crosswalk"],year)
            if not games:
                # Alternate provider-authored combined NCAA-ID crosswalk;
                # must independently filter the exact season.
                combined=fetch(CROSSWALK_URL)
                if "season" in (csv.DictReader(io.StringIO(combined)).fieldnames or []):
                    alt,proof=historical_records(raws["schedule"],raws["directory"],combined,year)
                    if proof["matchedGames"]>audit["matchedGames"]:
                        games,audit=alt,proof;urls["crosswalk"]=CROSSWALK_URL
            if games:
                _,history[year]=replay(games,{},(24.,40.,350.,12.,0.,0.))
            reports.append({**audit,"sources":urls})
        except (OSError,ValueError,TypeError,KeyError) as exc:
            reports.append({"season":year,"eligible":False,"error":type(exc).__name__,"sources":urls})
    priors={}
    for name,ident in unique.items():
        values=[(w,history[y][ident]) for y,w in ((2026,.65),(2025,.25),(2024,.10))
                if y in history and ident in history[y]]
        if values and any(y==2026 and ident in history[y] for y in history):
            delta=sum(w*max(-160.,min(160.,v-1500)) for w,v in values)/sum(w for w,v in values)
            priors[name]={"rating":round(1500+.55*delta,4),"espnTeamId":ident}
    return {"schemaVersion":1,"season":2027,"ratingRetrievedAtUtc":ratings["retrievedAtUtc"],
            "generatedAtUtc":datetime.now(timezone.utc).isoformat(),"verifiedPriorTeams":len(priors),
            "currentUniqueEspnTeams":len(unique),"priors":priors,"seasons":reports,
            "policy":"Season-specific directory NCAA ID to explicit ESPN ID, current unique ESPN identity; 2026 required; no unverified carryover",
            "promotionEligible":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ratings",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=build(json.loads(a.ratings.read_text()))
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("Historical crosswalk:",json.dumps({k:result[k] for k in ("verifiedPriorTeams","currentUniqueEspnTeams","seasons")}))

if __name__=="__main__":main()
