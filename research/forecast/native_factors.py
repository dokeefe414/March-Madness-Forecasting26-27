"""Source-native paired box enrichment, separate from production Elo inputs."""
from __future__ import annotations
import csv, hashlib, io, json
from .efficiency import BOX_URL
from .reference import canonical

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


