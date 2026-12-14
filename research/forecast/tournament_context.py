"""Expanding-season NCAA tournament context benchmark on pinned ESPN data."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from collections import defaultdict, deque
from datetime import date
from itertools import groupby
from pathlib import Path
from urllib.request import urlopen

from . import historical_integration as history
from . import player_adjusted as player
from .core import matchup_probability
from .game_aware_elo import GameAwareEloEngine
from .player_intelligence import FIELDS, ident, parse

GROUPS = ("conference", "venue", "rotation")
VARIANTS = {"baseline": (), **{group: (group,) for group in GROUPS}, "combined": GROUPS}


def asset(folder, url, pin):
    """Accept cached or newly downloaded bytes only after checking the known digest."""
    path = folder / url.rsplit("/", 1)[1]
    if not path.exists():
        with urlopen(url, timeout=90) as response:
            data = response.read(pin[1] + 1)
        if hashlib.sha256(data).hexdigest() != pin[2]:
            raise ValueError(f"Download digest mismatch for {path.name}")
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if path.stat().st_size != pin[1] or hashlib.sha256(path.read_bytes()).hexdigest() != pin[2]:
        raise ValueError(f"Invalid cached asset: {path.name}")
    return path


def is_tournament(row):
    title = (row["notes_headline"] or "").split(" - ")[0]
    return (row["season_type"] == 3 and row["tournament_id"] == 22 and
            title in ("Men's Basketball Championship", "NCAA Men's Basketball Championship"))


def venue_history(schedule, venues, targets):
    previous = defaultdict(lambda: deque(maxlen=2))
    out = {}
    for _, games in groupby(sorted(schedule.values(), key=lambda g: g["date"]), key=lambda g: g["date"]):
        appearances = defaultdict(list)
        for game in games:
            sides = [game["home"], game["away"]]
            if game["id"] in targets:
                changes = []
                for team in sides:
                    pair = previous[team]
                    if len(pair) == 2 and all(v and v["state"] for v in pair):
                        changes.append([int(pair[0][k] != pair[1][k]) for k in ("id", "state")])
                out[game["id"]] = ([h-a for h, a in zip(*changes)] if len(changes) == 2 else None)
            for team in sides:
                appearances[team].append(venues.get(game["id"]))
        for team, locations in appearances.items():
            previous[team].append(locations[0] if len(locations) == 1 else None)
    return out


def season_rows(year, folder, groups, previous):
    import pyarrow.parquet as pq

    schedule_path = asset(folder, player.SCHED_BASE + f"mbb_schedule_{year}.parquet", player.SCHEDULE[year])
    keys = (*player.SCHED_FIELDS, *history.VENUE_FIELDS, "notes_headline", "tournament_id")
    raw = pq.read_table(schedule_path, columns=list(keys)).to_pylist()
    schedule = player.schedule_index(raw, year, season_types=(2, 3))
    boxes = asset(folder, player.BASE + f"player_box_{year}.parquet", player.PLAYER[year])
    games, _ = parse(pq.read_table(boxes, columns=list(FIELDS)).to_pylist(),
                     year, date(year, 5, 1), season_types=(2, 3))
    aligned = player.align(games, schedule)
    if previous is None:
        return [], aligned

    targets = {ident(r["game_id"]) for r in raw if is_tournament(r) and ident(r["game_id"]) in schedule}
    if len(targets) != 67:
        raise ValueError(f"{year}: expected 67 completed NCAA tournament games, found {len(targets)}")

    url = history.ROOT + history.GROUP_TAG + f"/mbb_team_group_seasons_{year}.csv"
    members = history.group_members(groups, history.csv_rows(asset(folder, url, history.MEMBERS[year]),
                                    ("team_id", "subdivision_id", "conference_id")), year)
    venues = history.venue_index(raw, schedule)
    travel = venue_history(schedule, venues, targets)
    contexts = history.build_rows(year, schedule, members, venues, aligned, previous, target_ids=targets)
    if {r["gameId"] for r in contexts} != targets:
        raise ValueError(f"{year}: missing tournament team membership")

    # Replay the active Elo engine on confirmed D-I finals with ESPN IDs.
    di_games = [player.game_record({**g, "neutral": False}, year) for g in schedule.values()
                if all(members.get(g[k], {}).get("di") for k in ("home", "away"))]
    receipts = {r["contestId"]: r for r in GameAwareEloEngine().fit(di_games, {}).game_receipts}
    field = seed_field(year)
    participants = {r[key] for r in contexts for key in ("homeId", "awayId")}
    if participants != set(field):
        raise ValueError(f"{year}: bracket and schedule team IDs differ")
    rows = []
    for row in contexts:
        gid = row["gameId"]
        home, away = (row["features"][side] for side in ("home", "away"))
        home_conf, away_conf = (s["conferenceStrength"] for s in (home, away))
        home_rot, away_rot = (player.player_features(s["observedRotation"]) for s in (home, away))
        conf = [(home_conf["meanSkill"] - away_conf["meanSkill"]) / 100] if home_conf and away_conf else None
        rot = [h-a for h, a in zip(home_rot, away_rot)] if home_rot and away_rot else None
        receipt = receipts[gid]
        ratings = {str(receipt["winnerId"]): receipt["preWinnerElo"],
                   str(receipt["loserId"]): receipt["preLoserElo"]}
        p = round(matchup_probability(round(ratings[row["homeId"]], 1),
                                      round(ratings[row["awayId"]], 1),
                                      0 if row["context"]["neutralSite"] else 65), 7)
        home_name, home_seed = field[row["homeId"]]
        away_name, away_seed = field[row["awayId"]]
        rows.append({"homeId": row["homeId"], "awayId": row["awayId"], "home": home_name, "away": away_name, "homeSeed": home_seed, "awaySeed": away_seed,
                     "seedGap": [(away_seed - home_seed) / 8], "season": year, "id": gid, "p": p, "y": row["labels"]["homeWin"],
                     "conference": conf, "rotation": rot, "venue": travel[gid]})
    return rows, aligned


def seed_field(year):
    source = Path(__file__).resolve().parents[1] / "reference" / "ncaa-tournament-seeds.csv"
    teams = {}
    with source.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if int(row["season"]) != year:
                continue
            team_id, seed = row["espnTeamId"], int(row["seed"])
            if team_id in teams or not 1 <= seed <= 16:
                raise ValueError(f"{year}: invalid bracket seed for {team_id}")
            teams[team_id] = (row["name"], seed)
    if len(teams) != 68:
        raise ValueError(f"{year}: incomplete bracket")
    return teams


def seed_comparison(seasons):
    totals = defaultdict(list)
    yearly, flips = [], []
    for year in sorted(seasons)[1:]:
        train = [r for past in sorted(seasons) if past < year for r in seasons[past]]
        seed_weight = player.fit(train, "seedGap", "p", .04)
        def seeded(row):
            return player.adjust(row, "seedGap", "p", seed_weight)
        eligible = [{**r, "seedP": seeded(r)} for r in train if r["conference"] is not None]
        conf_weight = player.fit(eligible, "conference", "seedP", .04)
        fold = defaultdict(list)
        for row in seasons[year]:
            seed_p = seeded(row)
            covered = row["conference"] is not None
            both = player.adjust({**row, "seedP": seed_p}, "conference", "seedP", conf_weight) if covered else seed_p
            for key, p in (("elo", row["p"]), ("seed", seed_p), ("seedConference", both)):
                fold[key].append((p, row["y"], key != "seedConference" or covered))
            if (seed_p - .5) * (both - .5) < 0:
                flips.append({**{k: row[k] for k in ("season", "id", "home", "away", "homeSeed", "awaySeed")},
                              "seedP": round(seed_p, 7), "bothP": round(both, 7),
                              "winner": row["home"] if row["y"] else row["away"]})
        yearly.append({"season": year, "models": {key: score(rows) for key, rows in fold.items()}})
        for key, rows in fold.items():
            totals[key].extend(rows)
    return {"bySeason": yearly, "pooled": {key: score(rows) for key, rows in totals.items()},
            "flips": sorted(flips, key=lambda r: -abs(r["bothP"] - r["seedP"]))}


def vector(row, groups):
    if any(row[group] is None for group in groups):
        return None
    return [v for group in groups for v in row[group]]


def score(rows):
    count = len(rows)
    return {"games": count, "covered": sum(covered for _, _, covered in rows),
            "brier": round(sum((p-y)**2 for p,y,_ in rows)/count, 9),
            "logLoss": round(-sum(math.log(p if y else 1-p) for p,y,_ in rows)/count, 9)}


def evaluate(seasons):
    years = sorted(seasons)
    results = []
    pooled = defaultdict(list)
    for year in years[1:]:
        train = [r for past in years if past < year for r in seasons[past]]
        models = {}
        for name, groups in VARIANTS.items():
            fit = [{**r, "x": x} for r in train if (x := vector(r, groups)) is not None]
            weights = player.fit(fit, "x", "p", .04) if groups and fit else None
            held = []
            for row in seasons[year]:
                x = vector(row, groups)
                covered = not groups or (x is not None and weights is not None)
                p = player.adjust({**row, "x": x}, "x", "p", weights) if groups and covered else row["p"]
                held.append((p, row["y"], covered))
            models[name] = score(held)
            pooled[name].extend(held)
        results.append({"season": year, "trainingGames": len(train), "models": models})
    return {"bySeason": results, "pooled": {name: score(rows) for name, rows in pooled.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("research/data/tournament-context"))
    parser.add_argument("--out", type=Path, default=Path("web/public/research/tournament-context.json"))
    parser.add_argument("--inputs", type=Path, help="Replay frozen per-game inputs from a verified full-source run")
    parser.add_argument("--save-inputs", type=Path, help="Save derived inputs during a full-source replay")
    args = parser.parse_args()
    if args.inputs and args.save_inputs:
        parser.error("--save-inputs requires a full-source replay")
    if args.inputs:
        with gzip.open(args.inputs, "rt", encoding="utf-8") as stream:
            seasons = {int(year): rows for year, rows in json.load(stream).items()}
        if sorted(seasons) != list(history.YEARS[1:]):
            raise ValueError("Incomplete frozen tournament seasons")
        for year, rows in seasons.items():
            field = seed_field(year)
            if len(rows) != 67 or len({r["id"] for r in rows}) != 67:
                raise ValueError("Incomplete frozen tournament fold")
            for row in rows:
                if (row["season"] != year or (row["home"], row["homeSeed"]) != field[row["homeId"]]
                        or (row["away"], row["awaySeed"]) != field[row["awayId"]]
                        or row["seedGap"] != [(row["awaySeed"] - row["homeSeed"]) / 8]):
                    raise ValueError("Frozen seed inputs differ from bracket")
    else:
        groups = history.csv_rows(asset(args.data_dir, history.ROOT + history.GROUP_TAG + "/mbb_group_seasons.csv",
                                        history.GROUP), ("group_id", "league", "season"))
        seasons = {}
        previous = None
        for year in history.YEARS:
            rows, previous = season_rows(year, args.data_dir, groups, previous)
            if rows:
                seasons[year] = rows
        if args.save_inputs:
            payload = json.dumps(seasons, separators=(",", ":"), allow_nan=False).encode()
            args.save_inputs.write_bytes(gzip.compress(payload, mtime=0))
    report = evaluate(seasons)
    report["seedComparison"] = seed_comparison(seasons)
    eligible = [{**r, "x": r["conference"]} for rows in seasons.values() for r in rows
                if r["conference"] is not None]
    report["conferenceFit"] = {"version": "conference-shadow-v1", "trainingSeasons": sorted(seasons),
                               "games": len(eligible), "ridge": .04,
                               "weight": round(player.fit(eligible, "x", "p", .04)[0], 9)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
