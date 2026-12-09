"""Pinned player-box source audit and causal observed-lineup continuity.

No roster, transfer-announcement, injury or actual pregame lineup assumptions.
Historical extracts are retrospective, not archived as-of snapshots.
"""
from __future__ import annotations
import argparse,hashlib,json,math
from collections import Counter,defaultdict
from datetime import date,datetime,timezone,timedelta
from pathlib import Path
from urllib.request import Request,urlopen
from .march_forward import read_first,stamp

VERSION="player-intelligence-v1"
BASE="https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_player_boxscores/"
ASSETS={
 2025:("68c59c2367ea17d08112d294b9974cec060e24d086bc25d3136edf8aaaf8fad3",530382386),
 2026:("62505219f40b4a83d9a89883620b927a336e6c78c4cea1d711db086641e2b810",540047372),
 2027:("677a7506c785ef5ecb8d9849d4f676b36a3359bba60a03bb9a1397b4795bcc4f",845300324)}
MAX_BYTES=12_000_000
FIELDS=("season","season_type","game_id","game_date","team_id","opponent_team_id","athlete_id","minutes","points","field_goals_made","field_goals_attempted","three_point_field_goals_made","free_throws_made","free_throws_attempted","turnovers","assists","team_score","opponent_team_score","did_not_play")
STATS=("points","field_goals_made","field_goals_attempted","three_point_field_goals_made","free_throws_made","free_throws_attempted","turnovers","assists")
def integer(x):
    if isinstance(x,bool) or x is None:raise ValueError("Missing count")
    v=float(x)
    if not math.isfinite(v) or v<0 or not v.is_integer():raise ValueError("Invalid count")
    return int(v)
def ident(x):
    n=integer(x)
    if n<=0:raise ValueError("Invalid ID")
    return str(n)
def number(x):
    if isinstance(x,bool) or x is None:raise ValueError("Missing number")
    v=float(x)
    if not math.isfinite(v) or v<0:raise ValueError("Invalid number")
    return v
def fetch(year,folder):
    import pyarrow.parquet as pq
    sha,asset=ASSETS[year];name=f"player_box_{year}.parquet";p=folder/name
    if year==2027:
        # The active season release is replaced daily. Require publisher digest
        # and size for the exact resolved asset, then verify downloaded bytes.
        api="https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/tags/espn_mens_college_basketball_player_boxscores"
        with urlopen(Request(api,headers={"User-Agent":"MarchForecastPlayerResearch/1.0","Accept":"application/vnd.github+json"}),timeout=30) as resp:meta=json.load(resp)
        candidates=[a for a in meta["assets"] if a["name"]==name]
        if len(candidates)!=1:raise ValueError("Ambiguous current player release")
        a=candidates[0];digest=a.get("digest") or ""
        if a["browser_download_url"]!=BASE+name or not digest.startswith("sha256:") or len(digest)!=71 or not 0<a["size"]<=MAX_BYTES:raise ValueError("Unverifiable current player asset")
        sha=digest[7:];asset=a["id"]
    else:a=None
    if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:
        with urlopen(Request(BASE+name,headers={"User-Agent":"MarchForecastPlayerResearch/1.0"}),timeout=90) as resp:raw=resp.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES or hashlib.sha256(raw).hexdigest()!=sha:raise ValueError("Pinned player asset digest mismatch: "+str(year))
        folder.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    if a is not None and p.stat().st_size!=a["size"]:raise ValueError("Current player asset size mismatch")
    table=pq.ParquetFile(p)
    if not set(FIELDS)<=set(table.schema_arrow.names):raise ValueError("Missing required player source columns")
    return table.read(columns=list(FIELDS)).to_pylist(),{"url":BASE+name,"assetId":asset,"sha256":sha,"bytes":p.stat().st_size,"mutableCurrentRelease":year==2027,"providerUpdatedAt":a.get("updated_at") if a else None}

def side(rows):
    players={};seen=set();scores=set();opps=set();team_ids=set()
    for r in rows:
        aid=ident(r["athlete_id"])
        if aid in seen:raise ValueError("Duplicate athlete in team game")
        seen.add(aid);scores.add((integer(r["team_score"]),integer(r["opponent_team_score"])))
        opps.add(ident(r["opponent_team_id"]));team_ids.add(ident(r["team_id"]))
        if r["did_not_play"] is True:
            if r["minutes"] not in (None,0,0.):raise ValueError("DNP with minutes")
            continue
        mins=number(r["minutes"])
        if mins==0:
            # Zero rounded minutes may still contain counted events; retain them
            # for score reconciliation, but not as evidence of rotation minutes.
            if all(r[k] is None for k in STATS):continue
        if mins>65:raise ValueError("Impossible minutes")
        s={k:integer(r[k]) for k in STATS}
        if (s["field_goals_made"]>s["field_goals_attempted"] or
            s["three_point_field_goals_made"]>s["field_goals_made"] or
            s["free_throws_made"]>s["free_throws_attempted"] or
            2*s["field_goals_made"]+s["three_point_field_goals_made"]+s["free_throws_made"]!=s["points"]):
            raise ValueError("Player shooting arithmetic")
        players[aid]={"minutes":mins,**s}
    if len(scores)!=1 or len(opps)!=1 or len(team_ids)!=1:raise ValueError("Inconsistent team game")
    own,opp=next(iter(scores));minutes=sum(p["minutes"] for p in players.values())
    if not (185<=minutes<=310 and 5<=sum(p["minutes"]>0 for p in players.values())<=20 and
            sum(p["points"] for p in players.values())==own):raise ValueError("Incomplete rotation or points")
    return {"team":next(iter(team_ids)),"opponent":next(iter(opps)),"score":own,"opponentScore":opp,"minutes":minutes,"players":players}

def parse(rows,year,cutoff, *, season_types=(2,)):
    groups=defaultdict(list);bad=Counter();rejected=set();raw_events=set()
    for r in rows:
        gid=None
        try:
            if integer(r["season"])!=year or integer(r["season_type"]) not in season_types:continue
            gid=ident(r["game_id"]);day=date.fromisoformat(str(r["game_date"])[:10])
            if not date(year-1,10,1)<=day<=date(year,4,30) or day>=cutoff:continue
            raw_events.add(gid)
            groups[gid].append((day,r))
        except (KeyError,TypeError,ValueError):
            if gid:rejected.add(gid)
            bad["invalidSourceRow"]+=1
    games=[]
    for gid,batch in sorted(groups.items()):
        if gid in rejected:continue
        try:
            days={d for d,r in batch}
            if len(days)!=1:raise ValueError("Conflicting date")
            teams=defaultdict(list)
            for d,r in batch:teams[ident(r["team_id"])].append(r)
            if len(teams)!=2:raise ValueError("Missing pair")
            h,a=[side(teams[t]) for t in sorted(teams)]
            if h["team"]!=a["opponent"] or a["team"]!=h["opponent"] or h["score"]!=a["opponentScore"] or a["score"]!=h["opponentScore"] or min(h["score"],a["score"])<=0 or h["score"]==a["score"] or set(h["players"])&set(a["players"]):
                raise ValueError("Invalid reciprocal pair")
            if abs(h["minutes"]-a["minutes"])>12:raise ValueError("Mismatched game minutes")
            games.append({"id":gid,"date":next(iter(days)).isoformat(),"sides":{h["team"]:h,a["team"]:a}})
        except (TypeError,ValueError,KeyError) as exc:bad[str(exc)]+=1
    games.sort(key=lambda g:(g["date"],g["id"]))
    return games,{"sourceRows":len(rows),"sourceRegularEvents":len(raw_events),"acceptedGames":len(games),
                  "coverage":len(games)/len(raw_events) if raw_events else 0.,"rejections":dict(bad),
                  "firstGameDate":games[0]["date"] if games else None,"lastGameDate":games[-1]["date"] if games else None,
                  "teams":len({t for g in games for t in g["sides"]}),"athletes":len({a for g in games for s in g["sides"].values() for a in s["players"]})}

def empty():return {"minutes":0.,**{k:0 for k in STATS}}
def add(dst,src):
    for k in dst:dst[k]+=src[k]
def totals(games):
    teams=defaultdict(lambda:defaultdict(empty));athletes=defaultdict(set)
    for g in games:
        for team,s in g["sides"].items():
            for a,p in s["players"].items():
                add(teams[team][a],p)
                if p["minutes"]>0:athletes[a].add(team)
    return teams,athletes
def profile(team,observed,previous,owners):
    rotation={a:p for a,p in observed.items() if p["minutes"]>0}
    total=sum(p["minutes"] for p in rotation.values())
    prior=previous.get(team,{})
    prior_total=sum(p["minutes"] for p in prior.values())
    if not total:return None
    returned=incoming=unknown=ambiguous=eff_n=eff_d=0.
    for a,p in rotation.items():
        m=p["minutes"];ids=owners.get(a,set())
        if len(ids)>1:ambiguous+=m
        elif ids=={team}:returned+=m
        elif len(ids)==1:incoming+=m
        else:unknown+=m
        if len(ids)==1:
            old=previous[next(iter(ids))][a]
            if old["minutes"]>=100:
                # Shrunk prior scoring rate; not an adjusted player impact.
                rate=(old["points"]+100*.35)/(old["minutes"]+100)
                eff_n+=m*rate;eff_d+=m
    retained=sum(prior[a]["minutes"] for a in rotation if a in prior and owners.get(a)=={team})
    return {"observedPlayers":len(rotation),"observedMinutes":total,"returningMinuteShare":returned/total,
            "incomingMinuteShare":incoming/total,"unknownMinuteShare":unknown/total,"ambiguousMinuteShare":ambiguous/total,
            "priorTeamMinutesRepresented":retained/prior_total if prior_total else None,
            "topThreeMinuteShare":sum(sorted((p["minutes"] for p in rotation.values()),reverse=True)[:3])/total,
            "priorScoringPointsPer40":40*eff_n/eff_d if eff_d else None,"priorScoringMinuteCoverage":eff_d/total}
def replay(games,prior):
    previous,owners=totals(prior);observed=defaultdict(lambda:defaultdict(empty));counts=Counter();days=defaultdict(list);rows=[]
    for g in games:days[g["date"]].append(g)
    for day,batch in sorted(days.items()):
        for g in batch:
            rows.append({**g,"features":{t:profile(t,observed[t],previous,owners) if counts[t]>=3 else None for t in g["sides"]}})
        for g in batch:
            for t,s in g["sides"].items():
                counts[t]+=1
                for a,p in s["players"].items():add(observed[t][a],p)
    latest={t:{"games":counts[t],**p} for t in observed if counts[t]>=3 and (p:=profile(t,observed[t],previous,owners))}
    return rows,latest

def matching(rows,verified,ratings):
    ids={t["name"]:str(t.get("espnSourceTeamId") or "") for t in ratings["teams"]}
    multiplicity=Counter(v for v in ids.values() if v)
    by_id={g["id"]:g for g in rows};matched=[];rejected=Counter()
    for r in verified:
        g=by_id.get(r["id"])
        if not g:rejected["missingPlayerEvent"]+=1;continue
        h,a=ids.get(r["home"]),ids.get(r["away"])
        if not h or not a or multiplicity[h]!=1 or multiplicity[a]!=1 or set(g["sides"])!={h,a} or g["date"]!=r["date"] or (g["sides"][h]["score"],g["sides"][a]["score"])!=(r["h"],r["a"]):
            rejected["identityDateScoreMismatch"]+=1;continue
        hp,ap=g["features"][h],g["features"][a]
        if hp is None or ap is None:rejected["insufficientPriorRotation"]+=1;continue
        p=r["p"]["Production"];matched.append({"id":r["id"],"date":r["date"],"p":p,"y":r["y"],"home":hp,"away":ap})
    return matched,dict(rejected)
def describe(rows):
    result=[]
    for name,fn in (("all",lambda r:True),("returning gap >=20pp",lambda r:abs(r["home"]["returningMinuteShare"]-r["away"]["returningMinuteShare"])>=.2),("returning gap <20pp",lambda r:abs(r["home"]["returningMinuteShare"]-r["away"]["returningMinuteShare"])<.2),
                    ("favorite lower continuity",lambda r:r["p"]!=.5 and (r["home"]["returningMinuteShare"]-r["away"]["returningMinuteShare"])*(1 if r["p"]>.5 else -1)<0),
                    ("favorite higher continuity",lambda r:r["p"]!=.5 and (r["home"]["returningMinuteShare"]-r["away"]["returningMinuteShare"])*(1 if r["p"]>.5 else -1)>0)):
        sample=[r for r in rows if fn(r)];n=len(sample)
        result.append({"segment":name,"games":n,"dates":len({r["date"] for r in sample}),"brier":sum((r["p"]-r["y"])**2 for r in sample)/n if n else None,
                       "accuracy":sum(.5 if r["p"]==.5 else int((r["p"]>.5)==bool(r["y"])) for r in sample)/n if n else None})
    return result
def build(source,ratings,verified,now):
    cutoff=now.date()  # conservative UTC prior-day cutoff for historical audit
    games={};audits={}
    for year,(rows,meta) in source.items():
        games[year],a=parse(rows,year,cutoff);audits[str(year)]={**a,**meta}
    for y in (2025,2026):
        a=audits[str(y)]
        if a["acceptedGames"]<3000 or a["coverage"]<.65 or not a["lastGameDate"] or a["lastGameDate"]<f"{y}-03-01":raise ValueError("Incomplete prior-season player evidence")
    historical,_=replay(games[2026],games[2025]);current,latest=replay(games[2027],games[2026])
    matched,rejected=matching(current,verified,ratings)
    lookup={str(t.get("espnSourceTeamId") or ""):t["name"] for t in ratings["teams"] if t.get("espnSourceTeamId")}
    counts=Counter(str(t.get("espnSourceTeamId") or "") for t in ratings["teams"])
    teams=[{"teamId":t,"team":lookup[t],**p} for t,p in latest.items() if counts[t]==1]
    teams.sort(key=lambda t:t["team"])
    return {"schemaVersion":1,"modelVersion":VERSION,"generatedAtUtc":now.isoformat(),"automaticPromotion":False,"sources":audits,
            "currentSourceThrough":audits["2027"]["lastGameDate"],"ratingRetrievedAtUtc":ratings["retrievedAtUtc"],
            "historicalFeatureGames":sum(all(g["features"].values()) for g in historical),"currentFeatureGames":sum(all(g["features"].values()) for g in current),
            "verifiedFirstPicks":len(verified),"matchedVerifiedWithFeatures":len(matched),"matchRejections":rejected,"descriptiveSegments":describe(matched),
            "teams":teams,"policy":"Pinned SportsDataverse ESPN-derived box assets; current release is mutable; each run records and verifies the provider digest, size and asset ID. Source may lag game results. No roster announcements or actual pregame lineups. Returning/incoming shares use only earlier observed minutes and previous-season same-athlete ID; incoming means observed on a different single team last season, not independently verified transfer. Unknown and ambiguous remain separate. Prior-team minutes represented is a retrospective observed-rotation proxy, not preseason roster retention. Historical same-day batches frozen; final-score and team-ID matches independently settled first picks only for diagnostic segments, which are retrospective and not evidence of original feature availability, predictive improvement or causal impact. No model fit, production change or injury inference."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ratings",type=Path,required=True);p.add_argument("--ledger",type=Path,default=Path("web/public/forecasts"));p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/player-box"));a=p.parse_args()
    now=datetime.now(timezone.utc);ratings=json.loads(a.ratings.read_text())
    if ratings.get("season")!=2027 or ratings.get("mode")!="current" or stamp(ratings["retrievedAtUtc"])>now:raise ValueError("Invalid current rating identity source")
    source={y:fetch(y,a.data_dir) for y in ASSETS}
    verified,_,_=read_first(a.ledger,now)
    d=build(source,ratings,verified,now);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Player intelligence:",json.dumps({k:d[k] for k in ("sources","historicalFeatureGames","currentFeatureGames","currentSourceThrough","verifiedFirstPicks","matchedVerifiedWithFeatures","matchRejections","descriptiveSegments")}))
if __name__=="__main__":main()
