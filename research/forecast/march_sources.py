"""Separate, fail-closed basketball data experiments; never mutate live sources."""
from __future__ import annotations
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from datetime import date
from urllib.request import Request, urlopen

from .division import ALIASES_URL, parse_ncaa_aliases
from .efficiency import BOX_URL
from .live import SOURCE_URL, fetch_csv, parse_source_date
from .reference import canonical

FACTOR_FIELDS = ("fga", "fgm", "fg3m", "fta", "tov", "orb", "drb")
SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event="


def header_audit(raw):
    headers = list(csv.DictReader(io.StringIO(raw)).fieldnames or ())
    return {"source": BOX_URL, "columns": headers,
            "missingRequiredRawFields": sorted(set(FACTOR_FIELDS) - set(headers)),
            "sha256": hashlib.sha256(raw.encode()).hexdigest()}


def _count(value):
    s = str(value)
    if not s.isdecimal() or int(s) > 200:
        raise ValueError("Invalid box count")
    return int(s)


def _made_attempted(value):
    parts = str(value).split("-")
    if len(parts) != 2:
        raise ValueError("Expected made-attempted statistic")
    made, attempted = map(_count, parts)
    if made > attempted:
        raise ValueError("Made exceeds attempts")
    return made, attempted


def parse_summary(payload, event, expected):
    """Require completed ESPN event and exact independently settled ID/score pair.

    expected maps ESPN team ID to the independently verified named-team score.
    No team-name, position or array-index based cross-source joins.
    """
    head = payload["header"]
    if str(head["id"]) != str(event):
        raise ValueError("Wrong ESPN event")
    competition, = head["competitions"]
    status = competition["status"]["type"]
    if status.get("name") != "STATUS_FINAL" or status.get("completed") is not True:
        raise ValueError("Not a completed final")
    competitors = competition["competitors"]
    observed = {str(t["team"]["id"]): _count(t["score"]) for t in competitors}
    if len(competitors) != 2 or len(observed) != 2 or observed != expected:
        raise ValueError("Summary final does not match verified scores")
    result = {}
    for team in payload["boxscore"]["teams"]:
        ident = str(team["team"]["id"])
        if ident not in expected or ident in result:
            raise ValueError("Ambiguous team box")
        stats = {}
        for entry in team["statistics"]:
            name = entry["name"]
            if name in stats:
                raise ValueError("Duplicate raw statistic")
            stats[name] = entry["displayValue"]
        fgm, fga = _made_attempted(stats["fieldGoalsMade-fieldGoalsAttempted"])
        three, three_a = _made_attempted(stats["threePointFieldGoalsMade-threePointFieldGoalsAttempted"])
        ftm, fta = _made_attempted(stats["freeThrowsMade-freeThrowsAttempted"])
        orb, drb, tov = (_count(stats[k]) for k in ("offensiveRebounds", "defensiveRebounds", "turnovers"))
        if not 30 <= fga <= 130 or three > fgm or three_a > fga or 2*fgm+three+ftm != expected[ident]:
            raise ValueError("Box shooting totals disagree with independently settled score")
        row = dict(fga=fga, fgm=fgm, fg3m=three, fg3a=three_a, ftm=ftm,
                   fta=fta, orb=orb, drb=drb, tov=tov)
        for source, target in (("assists","ast"), ("steals","stl"), ("blocks","blk"), ("fouls","pf")):
            if source in stats:
                row[target] = _count(stats[source])
        result[ident] = row
    if set(result) != set(expected):
        raise ValueError("Missing paired team box")
    return result


def native_factors(row, own_score, opponent_score):
    """Observed provider schema: tpm and to, not fg3m and tov."""
    fields={"fga":"fga","fgm":"fgm","fg3m":"tpm","fg3a":"tpa",
            "fta":"fta","ftm":"ftm","tov":"to","orb":"orb","drb":"drb",
            "ast":"ast","blk":"blk"}
    def count(value):
        n=float(value)
        if not 0<=n<=200 or not n.is_integer():
            raise ValueError("Invalid integer source count")
        return int(n)
    vals={k:count(row[v]) for k,v in fields.items() if v in row and row[v] not in (None,"")}
    if not (set(fields)-{"ast","blk"}).issubset(vals):
        raise ValueError("Incomplete native box")
    if (count(row["pts"])!=own_score or count(row["d_pts"])!=opponent_score
            or 2*vals["fgm"]+vals["fg3m"]+vals["ftm"]!=own_score
            or not 30<=vals["fga"]<=130 or vals["fgm"]>vals["fga"]
            or vals["fg3m"]>min(vals["fgm"],vals["fg3a"])
            or vals["fg3a"]>vals["fga"] or vals["ftm"]>vals["fta"]):
        raise ValueError("Native box score/count mismatch")
    return vals


def enrich_native(games, boxes, raw, ratings):
    """Same NCAA contest, team, and points; not independently ESPN verified."""
    game_map={str(g["id"]):g for g in games}
    ids={t["name"]:str(t.get("espnSourceTeamId") or "") for t in ratings["teams"]}
    found, bad = {}, set()
    for row in csv.DictReader(io.StringIO(raw)):
        contest=str(row.get("contest_id","")).strip()
        g=game_map.get(contest)
        if not g or str(row.get("season"))!="2027":
            continue
        names=[n for n in (g["home"],g["away"]) if canonical(n)==canonical(row.get("team"))]
        if len(names)!=1:
            continue
        name=names[0]
        key=(contest,name)
        if key in found:
            bad.add(key)
            continue
        source_id=str(row.get("team_espn_team_id") or "").strip()
        if source_id and ids.get(name) and source_id!=ids[name]:
            bad.add(key)
            continue
        home=name==g["home"]
        try:
            found[key]=native_factors(row,g["homeScore"] if home else g["awayScore"],
                                         g["awayScore"] if home else g["homeScore"])
        except (TypeError,ValueError,KeyError):
            bad.add(key)
    result=json.loads(json.dumps(boxes))
    accepted=0
    for b in result["games"]:
        contest=str(b["id"])
        h,a=(contest,b["home"]),(contest,b["away"])
        if h in bad or a in bad or h not in found or a not in found:
            continue
        b["homeBox"]["factors"]=found[h]
        b["awayBox"]["factors"]=found[a]
        accepted+=1
    result["completeFourFactorGames"]=sum(all(b[s].get("factors") for s in ("homeBox","awayBox")) for b in result["games"])
    result["nativeFactorAudit"]={"source":BOX_URL,"acceptedPairs":accepted,"rejectedTeamRows":len(bad),
                                "sha256":hashlib.sha256(raw.encode()).hexdigest(),
                                "policy":"same NCAA contest/team and both final point totals; source-linked, not independent ESPN verification"}
    return result


def verified_requests(ledger, ratings, games):
    """Only independent settlement receipts with unique NCAA contest and ESPN IDs."""
    ids = {t["name"]: str(t.get("espnSourceTeamId") or "") for t in ratings["teams"]}
    multiplicity = Counter(v for v in ids.values() if v)
    contests = {str(g["id"]): g for g in games}
    if len(contests) != len(games):
        raise ValueError("Duplicate current scored contest")
    candidates, bad = {}, set()
    for path in sorted((ledger/"settlements").glob("*.json")):
        for row in json.loads(path.read_text())["results"]:
            if row.get("espnFinalVerified") is not True:
                continue
            event, contest = str(row["eventId"]), str(row["ncaaContestId"])
            g = contests.get(contest)
            if not g or row["actualResultDate"] != g["date"]:
                continue
            named = {row["home"]: row["homeScore"], row["away"]: row["awayScore"]}
            if named != {g["home"]: g["homeScore"], g["away"]: g["awayScore"]}:
                continue
            if any(not ids.get(n) or multiplicity[ids[n]] != 1 for n in named):
                continue
            req = {"event":event, "contest":contest, "date":g["date"],
                   "expected":{ids[n]:s for n,s in named.items()},
                   "homeId":ids[g["home"]], "awayId":ids[g["away"]]}
            if event in candidates and candidates[event] != req:
                bad.add(event)
            candidates[event] = req
    counts = Counter(v["contest"] for k,v in candidates.items() if k not in bad)
    return sorted((v for k,v in candidates.items() if k not in bad and counts[v["contest"]]==1),
                  key=lambda v:(v["date"],v["event"]), reverse=True)


def fetch_summary(event):
    if not str(event).isdecimal():
        raise ValueError("Invalid event ID")
    with urlopen(Request(SUMMARY+str(event), headers={"User-Agent":"MarchForecastResearch/1.0"}), timeout=8) as resp:
        data = resp.read(2_000_001)
    if len(data)>2_000_000:
        raise ValueError("Summary too large")
    return json.loads(data)


def enrich(ledger, ratings, games, boxes, limit=24, fetch=fetch_summary):
    if (ratings["retrievedAtUtc"] != boxes["retrievedAtUtc"] or boxes.get("season")!=2027
            or boxes.get("acceptedScoreGames")!=len(games) or boxes.get("sourceUrl")!=BOX_URL):
        raise ValueError("Mismatched box/ratings source retrieval")
    if not 0 <= limit <= 100:
        raise ValueError("Bounded request budget required")
    # Copy; the original NCAA possession artifact is never overwritten.
    by_id = {str(b["id"]):b for b in json.loads(json.dumps(boxes))["games"]}
    if len(by_id)!=len(boxes["games"]):
        raise ValueError("Duplicate paired box")
    scored={str(g["id"]):g for g in games}
    for contest,b in by_id.items():
        g=scored.get(contest)
        if not g or any(b[k]!=g[k] for k in ("home","away","date")):
            raise ValueError("Paired box game identity mismatch")
    eligible = [r for r in verified_requests(ledger, ratings, games)
                if r["contest"] in by_id and not all(by_id[r["contest"]][s].get("factors")
                                                    for s in ("homeBox","awayBox"))]
    failures, receipts = Counter(), []
    for request in eligible[:limit]:
        try:
            payload=fetch(request["event"])
            stats=parse_summary(payload, request["event"], request["expected"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            failures[type(exc).__name__]+=1
            continue
        box=by_id[request["contest"]]
        for side, field in (("homeBox","homeId"),("awayBox","awayId")):
            box[side]["factors"]=stats[request[field]]
        receipts.append({"event":request["event"],"contest":request["contest"],
                         "source":SUMMARY+request["event"],
                         "sha256":hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()})
    return {**boxes,"games":list(by_id.values()),
            "completeFourFactorGames":sum(all(b[s].get("factors") for s in ("homeBox","awayBox")) for b in by_id.values()),
            "supplementAudit":{"eligible":len(eligible),"attempted":min(limit,len(eligible)),
                               "accepted":len(receipts),"failures":dict(failures),"receipts":receipts}}


def historical_games(raw, alias_raw, season):
    """Join within-season source-authored NCAA aliases to stable ESPN IDs.

    No Kaggle name links or NCAA IDs carried across seasons. A season must
    span November through at least March 20 and have substantial mapped games.
    """
    aliases = parse_ncaa_aliases(alias_raw, season)
    rows, seen, total = [], {}, 0
    source_counts=Counter()
    reader=csv.DictReader(io.StringIO(raw))
    headers=list(reader.fieldnames or ())
    for row in reader:
        if str(row.get("season")) != str(season):
            continue
        day = parse_source_date(row["game_date"])
        if not date(season-1,11,1)<=day<=date(season,4,30):
            continue
        try:
            h,a=int(row["home_score"]),int(row["away_score"])
        except (ValueError,TypeError):
            continue
        if min(h,a)<=0 or h==a:
            continue
        contest=str(row["contest_id"])
        original=(day.isoformat(),row["home"],row["away"],h,a)
        if contest in seen:
            if seen[contest]!=original:
                raise ValueError("Conflicting historical score")
            continue
        seen[contest]=original
        total+=1
        hi,ai=aliases.get(canonical(row["home"])),aliases.get(canonical(row["away"]))
        direct_h=str(row.get("home_espn_team_id") or "").strip()
        direct_a=str(row.get("away_espn_team_id") or "").strip()
        if direct_h.isdecimal() and direct_a.isdecimal():
            if (hi and hi!=direct_h) or (ai and ai!=direct_a):
                source_counts["conflict"]+=1
                continue
            hi,ai=direct_h,direct_a
            source_counts["direct"]+=1
        elif hi and ai:
            source_counts["alias"]+=1
        # Multiple valid aliases for one ID are normal across names; never
        # permit both game participants to map to one stable ID.
        if not hi or not ai or hi==ai or not hi.isdecimal() or not ai.isdecimal():
            continue
        rows.append(dict(id=contest,date=day.isoformat(),home=hi,away=ai,homeScore=h,awayScore=a,neutral=None))
    coverage=len(rows)/total if total else 0.
    complete=bool(rows and min(r["date"] for r in rows)<=f"{season-1}-11-30"
                  and max(r["date"] for r in rows)>=f"{season}-03-20"
                  and len(rows)>=3000 and coverage>=.80)
    return (rows if complete else []), {"season":season,"sourceGames":total,"mappedGames":len(rows),
            "coverage":coverage,"eligible":complete,"columns":headers,"identityMethods":dict(source_counts),"sha256":hashlib.sha256(raw.encode()).hexdigest()}


def historical_sources(years=(2024,2025,2026), fetch=fetch_csv):
    alias_raw=fetch(ALIASES_URL)
    records, audit={}, []
    for year in years:
        url=SOURCE_URL.replace("2027",str(year))
        try:
            records[year], proof=historical_games(fetch(url),alias_raw,year)
        except (OSError,ValueError,KeyError) as exc:
            records[year],proof=[],{"season":year,"eligible":False,"error":type(exc).__name__}
        audit.append({**proof,"source":url})
    return records, {"aliasSource":ALIASES_URL,"aliasSha256":hashlib.sha256(alias_raw.encode()).hexdigest(),"seasons":audit}
