"""Immutable *pre-tipoff* prediction ledger with source timestamps and settlement.

Sources:
  - Current NCAA-source Elo snapshot generated **before** each event
  - ESPN public men's college basketball site scoreboard (scheduled event time,
    event ID, participant names; independent from the result feed)
  - NCAA-source completed final results used *later*, only for settlement

No browser-side writes: GitHub Actions appends snapshots and separate settlement
artifacts to the public repository. If a future schedule cannot be verified,
nothing is published (rather than manufacturing "predictions").
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from .conference_shadow import ConferenceShadow
from .core import matchup_probability
from .reference import canonical
from .live import SOURCE_URL, final_games, fetch_csv, build_current
from .retrain import validate_for_pick, probability as online_probability
from .forward_ensemble import candidate as ensemble_candidate, validate_for_fixture as validate_ensemble
from .performance import summarize_forward
from .score_shadow import score_shadow
from .elo_v3_shadow import Elo3Pregame
from .march_pregame import MarchPregame
from .march_forward import read_first

ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard"
LOCAL = ZoneInfo("America/New_York")
BUFFER_MINUTES = 15


def parse_time(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid event UTC datetime {value!r}") from exc
    if parsed.tzinfo is None:
        raise ValueError("Event start requires explicit timezone")
    return parsed.astimezone(timezone.utc)


def fixture_source(day: date) -> str:
    return ESPN_BASE + "?" + urlencode({
        "groups": "50", "limit": "500", "dates": day.strftime("%Y%m%d"),
    })


def retrieve_fixture(day: date) -> dict:
    request = Request(fixture_source(day),
                      headers={"User-Agent": "MarchForecastResearch/0.6",
                               "Accept": "application/json"})
    with urlopen(request, timeout=30) as response:
        raw = response.read(3_000_001)
    if len(raw) > 3_000_000:
        raise ValueError("ESPN fixture JSON exceeded 3 MB bounded size")
    result = json.loads(raw)
    if not isinstance(result, dict) or not isinstance(result.get("events"), list):
        raise ValueError("ESPN fixture response missing events")
    return result


def _one_team(side: dict, name_index: dict[str, list[dict]],
              id_index: dict[str, list[dict]] | None = None) -> dict | None:
    team = side.get("team") or {}
    if not isinstance(team, dict):
        return None
    # Prefer a season-2027 NCAA↔ESPN verified team-ID join when present.
    # ESPN display names may contain mascots or inconsistent abbreviations.
    provider_id = str(team.get("id") or "").strip()
    linked = (id_index or {}).get(provider_id,[]) if provider_id else []
    if len(linked) == 1:
        return linked[0]
    if len(linked)>1:
        return None
    matched: dict[str, dict] = {}
    for label in ("location", "shortDisplayName", "displayName"):
        name = canonical(team.get(label))
        if not name:
            continue
        entries = name_index.get(name, [])
        if len(entries) == 1:
            # Do not override a contradictory verified provider ID based
            # solely on similar school names from another ESPN program.
            if not provider_id or not entries[0].get("espnSourceTeamId") or (
                str(entries[0]["espnSourceTeamId"]) == provider_id):
                matched[entries[0]["teamId"]] = entries[0]
    # ESPN's location and display names occasionally refer to different
    # programs: do not pick whichever name appears first.
    return next(iter(matched.values())) if len(matched) == 1 else None



# Only source-backed results strictly BEFORE a scheduled game date may
# influence its probability, even when the latest public Elo includes a
# completed game from this morning. Rebuild from the accepted, timestamp-
# paired score ledger instead of allowing same-day hindsight to leak.
_SAFE_RATING_FIELDS = (
    "rating", "projectedRating", "trend", "wins", "losses", "history",
    "pointsForPerGame", "pointsAgainstPerGame", "marginPerGame",
    "opponentAverageElo", "opponentAverageEloAtGame",
    "adaptiveRating", "regimeShift", "volatility", "ewmaSlope",
    "gamesObserved", "sampleStatus",
)
_SAFE_EMPTY = {
    "rating": 1500.0, "projectedRating": 1500.0, "trend": 0.0,
    "wins": 0, "losses": 0, "history": [1500.0],
    "pointsForPerGame": None, "pointsAgainstPerGame": None,
    "marginPerGame": None, "opponentAverageElo": None,
    "opponentAverageEloAtGame": None, "adaptiveRating": 1500.0,
    "regimeShift": 0.0, "volatility": 0.0, "ewmaSlope": 0.0,
    "gamesObserved": 0, "sampleStatus": "insufficient",
}
# Same-day full-source possession and efficiency values are not safe inputs
# to an archived pregame scoring estimate. A safe replay is allowed to
# abstain on score projection while still publishing a source-valid winner.
_UNSAFE_FULL_DAY_FEATURES = (
    "adjOff100", "adjDef100", "offRating100", "defRating100",
    "pacePossessions", "possessionGames",
)

def date_frozen_ratings(ratings: dict, scored_games: list[dict],
                        cutoff_date: str) -> tuple[dict[str, dict], str | None]:
    """Replay production Elo from accepted results dated strictly before D.

    Copies verified current team identities but *never* their full-day
    statistics. Unplayed teams get the model's documented 1500 starting
    prior, not an invented win/loss history. All outputs are ephemeral.
    """
    expected = ratings.get("regularSeasonGames")
    if expected is not None and len(scored_games) != expected:
        raise ValueError("scored-game ledger and ratings game counts differ")
    recorded = max((g["date"] for g in scored_games), default=None)
    if recorded != ratings.get("lastGameDate"):
        raise ValueError("scored-game ledger and ratings last result date differ")
    earlier = [g for g in scored_games if g["date"] < cutoff_date]
    # forecast.live.build_current is the actual production Elo replay, with
    # exact score-margin, venue and same-day-frozen update semantics.
    replay = build_current(earlier) if earlier else {"teams": []}
    by_name = {t["name"]: t for t in replay["teams"]}
    result = {}
    for source in ratings["teams"]:
        team = dict(source)
        old = by_name.get(source["name"], _SAFE_EMPTY)
        for field in _SAFE_RATING_FIELDS:
            team[field] = old[field] if field in old else _SAFE_EMPTY.get(field)
        for field in _UNSAFE_FULL_DAY_FEATURES:
            team.pop(field, None)
        result[team["name"]] = team
    return result, max((g["date"] for g in earlier), default=None)

def forecast_scheduled(scoreboards: list[dict], ratings: dict,
                       generated_at: datetime, online_model: dict | None = None,
                       state_space: dict | None = None,
                       opponent_model: dict | None = None,
                       ensemble_model: dict | None = None,
                       scored_games: list[dict] | None = None,
                       elo3_shadow: Elo3Pregame | None = None,
                       march_shadow: MarchPregame | None = None,
                       conference_shadow: ConferenceShadow | None = None) -> dict:
    """Strict as-of future-start verification and source identity matching."""
    generated_at = generated_at.astimezone(timezone.utc)
    retrieved = parse_time(ratings["retrievedAtUtc"])
    if retrieved > generated_at:
        raise ValueError("rating source snapshot cannot be retrieved in the future")
    if ratings.get("mode") != "current" or ratings.get("season") != 2027:
        raise ValueError("wrong season or model mode")
    if elo3_shadow is not None and elo3_shadow.stamp != ratings["retrievedAtUtc"]:
        raise ValueError("Elo3 pretipoff source stamp differs from active Elo")
    name_index: dict[str, list[dict]] = {}
    for team in ratings["teams"]:
        name_index.setdefault(canonical(team["name"]), []).append(team)
    id_index: dict[str,list[dict]] = {}
    for row in ratings["teams"]:
        if row.get("espnSourceTeamId"):
            id_index.setdefault(str(row["espnSourceTeamId"]), []).append(row)
    if state_space is not None and (state_space.get("season") != 2027 or
           state_space.get("ratingRetrievedAtUtc") != ratings["retrievedAtUtc"]):
        raise ValueError("state-space and ratings do not share source provenance")
    if opponent_model is not None and (
           opponent_model.get("season") != 2027 or
           opponent_model.get("retrievedAtUtc") != ratings["retrievedAtUtc"] or
           opponent_model.get("mode") != "research-only"):
        raise ValueError("opponent model does not match the scored-game source")
    unique: dict[str, dict] = {}
    rejection_reasons: dict[str, str] = {}
    safe_by_date: dict[str, tuple[dict[str, dict], str | None]] = {}
    counters = {"eventsSeen": 0, "notScheduled": 0, "startedOrTooClose": 0,
                "unmatchedOrAmbiguous": 0, "duplicateIds": 0,
                "unsafeSameDateRatings": 0}
    cutoff = generated_at + timedelta(minutes=BUFFER_MINUTES)
    for scoreboard in scoreboards:
        if not isinstance(scoreboard, dict) or not isinstance(scoreboard.get("events"), list):
            raise ValueError("fixture input must include events list")
        for event in scoreboard["events"]:
            counters["eventsSeen"] += 1
            event_id = str(event.get("id", "")).strip()
            status = ((event.get("status") or {}).get("type") or {})
            if not event_id or str(status.get("name", "")).upper() != "STATUS_SCHEDULED":
                counters["notScheduled"] += 1
                continue
            if status.get("completed"):
                counters["notScheduled"] += 1
                continue
            starts = parse_time(event["date"])
            if starts <= cutoff:
                counters["startedOrTooClose"] += 1
                continue
            competitions = event.get("competitions") or []
            sides = (competitions[0].get("competitors") or []) if competitions else []
            home_sides = [s for s in sides if s.get("homeAway") == "home"]
            away_sides = [s for s in sides if s.get("homeAway") == "away"]
            if len(home_sides) != 1 or len(away_sides) != 1:
                counters["unmatchedOrAmbiguous"] += 1
                rejection_reasons[event_id] = "invalid-competitor-sides"
                continue
            home = _one_team(home_sides[0], name_index, id_index)
            away = _one_team(away_sides[0], name_index, id_index)
            if not home or not away or home["teamId"] == away["teamId"]:
                counters["unmatchedOrAmbiguous"] += 1
                rejection_reasons[event_id] = "unverified-team-identity"
                continue
            if event_id in unique:
                counters["duplicateIds"] += 1
                continue
            neutral = bool(competitions[0].get("neutralSite", False))
            # The trained home/away correction is not evaluated for neutral
            # venues. Such games keep the baseline without an extrapolation.
            future_eastern_day = starts.astimezone(LOCAL).date().isoformat()
            # An upstream 2027 score snapshot may have an unverified same-day
            # nonzero in-progress row. Require the last included game's date
            # strictly earlier than the scheduled local fixture day.
            replayed = bool(ratings.get("lastGameDate") and
                            ratings["lastGameDate"] >= future_eastern_day)
            rating_through_date = ratings.get("lastGameDate")
            if replayed:
                if scored_games is None:
                    counters["unsafeSameDateRatings"] += 1
                    rejection_reasons[event_id] = "missing-verified-prior-date-replay"
                    continue
                if future_eastern_day not in safe_by_date:
                    safe_by_date[future_eastern_day] = date_frozen_ratings(
                        ratings, scored_games, future_eastern_day)
                safe, rating_through_date = safe_by_date[future_eastern_day]
                home = safe[home["name"]]
                away = safe[away["name"]]
            candidate = None
            if (not neutral and online_model and
                online_model.get("mode") in ("active","shadow")):
                # Compute the shadow candidate before outcome; the original
                # mode still controls whether it may become the actual pick.
                candidate = validate_for_pick({**online_model,"mode":"active"},
                                              ratings,future_eastern_day)
            selected = candidate if online_model and online_model.get("mode")=="active" else None
            baseline = matchup_probability(home["rating"], away["rating"], 0 if neutral else 65)
            challenger = None
            if candidate:
                form_gap=(home.get("trend",0)-away.get("trend",0))/30.0
                home_rate=(home["wins"]+1)/(home["wins"]+home["losses"]+2)
                away_rate=(away["wins"]+1)/(away["wins"]+away["losses"]+2)
                challenger=online_probability(((home["rating"]+65-away["rating"])/400,
                       max(-1.,min(1.,form_gap)),home_rate-away_rate,1.),candidate["modelWeights"])
            state_probability=None
            adaptive_probability=None
            if state_space is not None and not neutral and (
                    not state_space.get("trainedThroughDate") or
                    state_space["trainedThroughDate"] < future_eastern_day):
                strengths=state_space.get("strengths",{})
                if home["name"] in strengths and away["name"] in strengths:
                    state_probability=matchup_probability(strengths[home["name"]]["mean"],
                                      strengths[away["name"]]["mean"],65)
                adapted=state_space.get("adaptiveStrengths",{})
                if home["name"] in adapted and away["name"] in adapted:
                    adaptive_probability=matchup_probability(adapted[home["name"]]["mean"],
                                         adapted[away["name"]]["mean"],65)
            opponent_probability=None
            if opponent_model is not None and not neutral and (
                not opponent_model.get("trainedThroughDate") or
                opponent_model["trainedThroughDate"] < future_eastern_day
            ):
                skill=opponent_model.get("strengths",{})
                if home["name"] in skill and away["name"] in skill:
                    opponent_probability=matchup_probability(
                        skill[home["name"]]["opponentAdjustedElo"],
                        skill[away["name"]]["opponentAdjustedElo"],65)
            ensemble_result=None
            if ensemble_model is not None:
                weight=validate_ensemble(ensemble_model,ratings,future_eastern_day)
                if weight is not None:
                    ensemble_result=ensemble_candidate({
                        "baselineHomeWinProbability":baseline,
                        "challengerHomeWinProbability":challenger,
                        "stateSpaceHomeWinProbability":state_probability,
                        "opponentAdjustedHomeWinProbability":opponent_probability,
                        "adaptiveStateSpaceHomeWinProbability":adaptive_probability,
                    },weight)
            p=challenger if selected else baseline
            elo_version = (ratings.get("eloMethodology") or {}).get("version")
            model_name=("chronologically validated in-season logistic"
                        if selected else "ESPN-final reconciled Elo v2.4"
                        if elo_version == "source-aware-game-elo-v2-espn-final"
                        else "source-aware margin Elo v2.1"
                        if elo_version == "source-aware-game-elo-v1"
                        else "as-of regular-season Elo")
            # Frozen shadow forecast uses only source-matched NCAA final scores
            # and paired boxes from DATES BEFORE the scheduled local day.
            # It never becomes the active or automatically promoted model.
            elo3_result = (elo3_shadow.predict(home["name"],away["name"],
                                               future_eastern_day,neutral)
                           if elo3_shadow is not None else None)
            march_result=None
            if march_shadow is not None:
                try:
                    march_result=march_shadow.predict(home["name"],away["name"],future_eastern_day,neutral,round(p,7),verified_venue=type(competitions[0].get("neutralSite")) is bool)
                except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
                    # Research failure never withholds a valid production pick.
                    print("Optional March shadow withheld:",event_id,type(exc).__name__)
            conference = None
            if conference_shadow and type(competitions[0].get("neutralSite")) is bool:
                conference = conference_shadow.predict(home["name"], away["name"],
                    home_sides[0]["team"].get("id"), away_sides[0]["team"].get("id"),
                    future_eastern_day, round(baseline, 7))
                if conference:
                    notes = competitions[0].get("notes") or []
                    conference["ncaaTournament"] = ((event.get("season") or {}).get("type") == 3 and
                        any((n.get("headline") or "").split(" - ")[0] in
                            ("Men's Basketball Championship", "NCAA Men's Basketball Championship")
                            for n in notes if isinstance(n, dict)))
            unique[event_id] = {
                "conferenceResearch": conference,
                "conferenceHomeWinProbability": conference["homeWinProbability"] if conference else None,
                "eventId": event_id, "scheduledStartUtc": starts.isoformat().replace("+00:00", "Z"),
                "scheduledEasternDate": starts.astimezone(LOCAL).date().isoformat(),
                "home": home["name"], "away": away["name"],
                "homeTeamId": home["teamId"], "awayTeamId": away["teamId"],
                "homeWinProbability": round(p, 7),
                "awayWinProbability": round(1-p, 7),
                "neutralSite": neutral, "model": model_name,
                "ratingMethodVersion":elo_version,
                "baselineHomeWinProbability":round(baseline,7),
                "elo3HomeWinProbability":round(elo3_result[0],7) if elo3_result else None,
                "elo3Research":elo3_result[1] if elo3_result else None,
                "marchResearch":march_result,
                "challengerHomeWinProbability":round(challenger,7) if challenger is not None else None,
                "stateSpaceHomeWinProbability":round(state_probability,7) if state_probability is not None else None,
                "opponentAdjustedHomeWinProbability":round(opponent_probability,7) if opponent_probability is not None else None,
                "adaptiveStateSpaceHomeWinProbability":round(adaptive_probability,7) if adaptive_probability is not None else None,
                "ensembleHomeWinProbability":(ensemble_result["homeWinProbability"] if ensemble_result else None),
                "ensembleComponentCount":(ensemble_result["componentCount"] if ensemble_result else None),
                "ensembleResearchWeight":(ensemble_result["weight"] if ensemble_result else None),
                "researchScoreProjection":None if replayed else score_shadow(home,away),
                "ratingReplayMode":"prior-date-safe" if replayed else "current-source",
                "ratingCutoffExclusive":future_eastern_day,
                "ratingSourceIncludedThroughDate":rating_through_date,
                "ratingInputs":({side:{key:team.get(key) for key in _SAFE_RATING_FIELDS}
                                 for side,team in (("home",home),("away",away))}
                                if replayed else None),
                "modelId": selected.get("modelId") if selected else None,
                "modelTrainingThroughDate": selected.get("trainedThroughDate") if selected else None,
                "match": "exact canonical NCAA name to ESPN team location/display",
            }
    result = sorted(unique.values(), key=lambda p: (p["scheduledStartUtc"], p["eventId"]))
    return {
        "schemaVersion": 1, "type": "immutable-pre-tipoff-probability-snapshot",
        "generatedAtUtc": generated_at.isoformat().replace("+00:00", "Z"),
        "ratingRetrievedAtUtc": ratings["retrievedAtUtc"],
        "lastIncludedResultDate": ratings.get("lastGameDate"),
        "scheduleSource": ESPN_BASE,
        "ratingSource": ratings.get("sourceUrl", SOURCE_URL),
        "timeBufferMinutes": BUFFER_MINUTES,
        "predictions": result, "coverage": {**counters, "published": len(result)},
        "rejectionReasons": rejection_reasons,
        "limitations": [
            "Missing/ambiguous ESPN ↔ NCAA name matches are excluded, never guessed.",
            "ESPN scheduled start may change; this records its as-of state, not proof of the actual tip-off.",
            "Every actual and experimental probability is frozen before the listed start; challenger and state-space scenarios are not automatically promoted.",
            "Future score projections are independently frozen research estimates. Older snapshots are never retroactively populated.",
            "Elo 3.0 probabilities are research-only, strictly trained on prior dates and not backfilled to earlier first picks.",
            "Only forecasts generated before reported start (with 15-minute buffer) are stored.",
        ],
    }


def independently_verified_finals(scoreboards: list[dict]) -> dict[str, dict]:
    """Only ESPN's completed final, exact source scores, and date qualify."""
    verified: dict[str, dict] = {}
    for scoreboard in scoreboards:
        if not isinstance(scoreboard, dict) or not isinstance(scoreboard.get("events"), list):
            raise ValueError("ESPN finals source missing events")
        for event in scoreboard["events"]:
            status = ((event.get("status") or {}).get("type") or {})
            if str(status.get("name") or "").upper() != "STATUS_FINAL" or status.get("completed") is not True:
                continue
            event_id = str(event.get("id") or "").strip()
            if not event_id:
                raise ValueError("Completed ESPN final missing event ID")
            try:
                final_day = parse_time(event["date"]).astimezone(LOCAL).date().isoformat()
                comps = event.get("competitions") or []
                if len(comps) != 1:
                    continue
                sides = comps[0].get("competitors") or []
                home = [x for x in sides if x.get("homeAway") == "home"]
                away = [x for x in sides if x.get("homeAway") == "away"]
                if len(home) != 1 or len(away) != 1:
                    continue
                h, a = int(home[0]["score"]), int(away[0]["score"])
            except (KeyError, ValueError, TypeError):
                continue
            if h <= 0 or a <= 0 or h == a:
                continue
            row = {"date":final_day, "homeScore":h, "awayScore":a,
                   "verification":"independent ESPN completed STATUS_FINAL"}
            if event_id in verified and verified[event_id] != row:
                raise ValueError(f"Conflicting ESPN final for {event_id}")
            verified[event_id] = row
    return verified


def settle_snapshots(snapshots: list[dict], final_games: list[dict],
                     previously_settled: set[str], now: datetime,
                     verified_finals: dict[str,dict] | None = None) -> list[dict]:
    """Settle by exact matchup and Eastern scheduled date; never alter snapshot."""
    by_key: dict[tuple[str, str, str], list[dict]] = {}
    for g in final_games:
        by_key.setdefault((g["date"], canonical(g["home"]), canonical(g["away"])), []).append(g)
    records = []
    for snap in snapshots:
        created = parse_time(snap["generatedAtUtc"])
        if created >= now:
            continue
        # Do not settle an artifact even if manually inserted unless it
        # proves the ratings existed at capture time. Older archives may have
        # missing metadata; these cannot qualify as verified live forecasts.
        try:
            rated_at = parse_time(snap["ratingRetrievedAtUtc"])
        except (KeyError, TypeError, ValueError):
            continue
        if rated_at > created:
            continue
        for f in snap.get("predictions", []):
            key = snap["snapshotId"] + ":" + f["eventId"]
            scheduled = parse_time(f["scheduledStartUtc"])
            buffer = timedelta(minutes=int(snap.get("timeBufferMinutes", BUFFER_MINUTES)))
            if buffer < timedelta(minutes=BUFFER_MINUTES):
                continue
            if key in previously_settled or scheduled >= now or created + buffer >= scheduled:
                continue
            # Neutral-site events may be "home" for ESPN but "away" for
            # the NCAA schedule. Invert NCAA orientation ONLY if both
            # sources independently agree on each *named team's* final score.
            # Ambiguous repeated games and contradictory sources stay pending.
            direct = by_key.get((f["scheduledEasternDate"],
                                 canonical(f["home"]), canonical(f["away"])), [])
            inverse = by_key.get((f["scheduledEasternDate"],
                                  canonical(f["away"]), canonical(f["home"])), [])
            candidates = direct + inverse
            if len(candidates) != 1:
                continue
            game = candidates[0]
            reverse_venue = bool(inverse)
            if reverse_venue and verified_finals is None:
                # Historical/offline legacy settlement has no independent
                # ESPN identity; only the old exactly oriented rule is safe.
                continue
            home_score = game["awayScore"] if reverse_venue else game["homeScore"]
            away_score = game["homeScore"] if reverse_venue else game["awayScore"]
            if verified_finals is not None:
                check = verified_finals.get(str(f["eventId"]))
                if (check is None or check["date"] != f["scheduledEasternDate"] or
                    check["homeScore"] != home_score or
                    check["awayScore"] != away_score):
                    # A same-team score reversal is an actual source
                    # conflict, not a venue mismatch. Fail closed.
                    continue
            outcome = int(home_score > away_score)
            p = float(f["homeWinProbability"])
            if not (0 < p < 1):
                continue
            records.append({
                "predictionKey": key, "snapshotId": snap["snapshotId"],
                "eventId": f["eventId"], "forecastAtUtc": snap["generatedAtUtc"],
                "scheduledStartUtc": f["scheduledStartUtc"],
                "actualResultDate": game["date"], "ncaaContestId": game["id"],
                "home": f["home"], "away": f["away"],
                "homeScore": home_score, "awayScore": away_score,
                "predictedHome": p, "observedHome": outcome,
                "brier": round((p-outcome)**2, 7),
                "logLoss": round(-math.log(p if outcome else 1-p), 7),
                "winnerCorrect": int((p>.5 and outcome==1) or (p<.5 and outcome==0))
                                 if p != .5 else .5,
                "settlementPolicy": ("NCAA reversed venue with exact ESPN event-ID final "
                                     "and source-agreed named-team scores on original date"
                                     if reverse_venue else
                                     "exact canonical team pair + Eastern scheduled date"),
                "espnFinalVerified": verified_finals is not None,
                "independentVerification": ("ESPN STATUS_FINAL / matching NCAA score"
                                             if verified_finals is not None else
                                             "offline legacy source match only"),
            })
    return records



def detect_schedule_changes(snapshots: list[dict], scoreboards: list[dict]) -> list[dict]:
    """Flag observed changed ESPN fixture times without rewriting original picks.

    Only event IDs present in retrieved source boards are compared. If an event
    disappeared entirely, no authoritative cancellation can be inferred.
    """
    source: dict[str, set[str]] = {}
    for board in scoreboards:
        for event in board.get("events", []):
            key = str(event.get("id") or "")
            if not key or not event.get("date"):
                continue
            try:
                start = parse_time(event["date"]).isoformat()
            except (TypeError, ValueError):
                continue
            source.setdefault(key, set()).add(start)
    changes: dict[str, dict] = {}
    for snap in snapshots:
        for pred in snap.get("predictions", []):
            key = str(pred["eventId"])
            original = parse_time(pred["scheduledStartUtc"]).isoformat()
            observed = source.get(key)
            if observed is None or original in observed:
                continue
            if len(observed) != 1:
                continue
            revised = next(iter(observed))
            changes[key] = {
                "eventId": key, "home":pred["home"], "away":pred["away"],
                "originalListedStartUtc":original,"revisedListedStartUtc":revised,
                "status":"source-time-changed-review",
                "note":"Reschedule detected only where the same ESPN event ID was observed on fetched scoreboards. Earlier pregame forecast remains immutable; settlement keeps its original verification rules.",
            }
    return sorted(changes.values(),key=lambda r:r["eventId"])[:40]


def choose_espn_final_days(today: date, now: datetime,
                           unresolved_days: set[date],
                           max_backlog: int = 12) -> list[date]:
    """Always recheck the last 3 days; round-robin older unresolved dates.

    Unlike selecting the oldest twelve forever, this gives each delayed
    date a bounded opportunity for an independently verified source revisit.
    The deterministic six-hour rotation keeps the ESPN request budget fixed.
    """
    if now.tzinfo is None or max_backlog < 1:
        raise ValueError("Final source coverage requires aware time and positive budget")
    recent = {today - timedelta(days=i) for i in range(1, 4)}
    backlog = sorted(day for day in unresolved_days
                     if today-timedelta(days=45) <= day <= today and day not in recent)
    selected = []
    if backlog:
        cursor = (int(now.timestamp()//21600) * max_backlog) % len(backlog)
        selected = [backlog[(cursor+i) % len(backlog)]
                    for i in range(min(max_backlog,len(backlog)))]
    return sorted(recent | set(selected))


def review_unsettled_sources(snapshots: list[dict], final_games: list[dict],
                             settlements: list[dict], now: datetime,
                             espn: dict[str,dict] | None,
                             checked_days: list[str] | None) -> dict:
    """Classify unresolved unique events, never assert missing data is a loss.

    A conflict is only reported when both the ESPN completed event and an
    NCAA scored game with the same named team pair and date can be checked.
    This is read-only; it never creates a settlement or changes a forecast.
    """
    from collections import Counter
    if espn is None:
        return {"status":"no-independent-finals","counts":{},"examples":[],
                "checkedEspnDays":checked_days or []}
    done = {str(row["eventId"]) for row in settlements}
    first:dict[str,dict] = {}
    for snap in sorted(snapshots,key=lambda x:(x["generatedAtUtc"],x["snapshotId"])):
        for pred in snap.get("predictions",[]):
            first.setdefault(str(pred["eventId"]),pred)
    by_pair:dict[tuple[str,frozenset[str]],list[dict]] = {}
    for game in final_games:
        key=(game["date"],frozenset((canonical(game["home"]),canonical(game["away"]))))
        by_pair.setdefault(key,[]).append(game)
    checked = set(checked_days or [])
    counts=Counter()
    examples=[]
    considered=0
    for eid,pred in sorted(first.items()):
        start=parse_time(pred["scheduledStartUtc"])
        if eid in done or start+timedelta(hours=5)>now:
            continue
        considered+=1
        day=pred["scheduledEasternDate"]
        confirm=espn.get(eid)
        if confirm is None:
            category=("espnDayNotRechecked" if checked and day not in checked else
                      "espnFinalAbsentOrNotComplete")
        elif confirm["date"]!=day:
            category="espnNCAAOrScheduledDateMismatch"
        else:
            matches=by_pair.get((day,frozenset((
                canonical(pred["home"]),canonical(pred["away"])))),[])
            if len(matches)!=1:
                category=("missingNCAAResult" if not matches else
                          "ambiguousNCAAResult")
            else:
                game=matches[0]
                if canonical(game["home"])==canonical(pred["home"]) and canonical(game["away"])==canonical(pred["away"]):
                    home_score,away_score=game["homeScore"],game["awayScore"]
                    venue="aligned"
                elif canonical(game["home"])==canonical(pred["away"]) and canonical(game["away"])==canonical(pred["home"]):
                    home_score,away_score=game["awayScore"],game["homeScore"]
                    venue="reversed"
                else:
                    raise ValueError("Unordered NCAA pair failed identity check")
                category=("crossSourceTeamScoreConflict"
                          if (home_score,away_score)!=(confirm["homeScore"],confirm["awayScore"])
                          else "independentlyMatchedButPending"+venue.capitalize())
        counts[category]+=1
        if len(examples)<25 and category in (
          "crossSourceTeamScoreConflict","missingNCAAResult",
          "espnNCAAOrScheduledDateMismatch","ambiguousNCAAResult"):
            examples.append({"eventId":eid,"home":pred["home"],"away":pred["away"],
                             "originalGameDate":day,"issue":category})
    return {"status":"read-only-source-review","uniquePastGamesConsidered":considered,
            "counts":dict(sorted(counts.items())),
            "checkedEspnDays":sorted(checked),
            "examples":examples,
            "policy":"All counts are unresolved unique first-published ESPN events with listed start >=5 hours ago. Absence of a final in a checked day is not proof no game occurred. Cross-source score conflict is quarantined, not a loss or an inferred winner."}


def _existing(path: Path) -> list[dict]:
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(path.glob("*.json"))]


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation ensures an immutable snapshot/settlement stays intact.
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, sort_keys=True)
        stream.write("\n")


def write_ledger(out_dir: Path, snapshot: dict, finals: list[dict], now: datetime,
                 verified_finals: dict[str,dict] | None = None,
                 source_warnings: list[str] | None = None,
                 schedule_changes: list[dict] | None = None,
                 checked_final_dates: list[str] | None = None) -> dict:
    """Append-only source-based archives; index is a replaceable derived view."""
    folder = Path(out_dir)
    snapshot_dir, settlement_dir = folder / "snapshots", folder / "settlements"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    settlement_dir.mkdir(parents=True, exist_ok=True)
    stamp = now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if snapshot["predictions"]:
        snapshot["snapshotId"] = stamp
        _write_json(snapshot_dir / (stamp + ".json"), snapshot)
    all_snapshots = _existing(snapshot_dir)
    all_settlements = _existing(settlement_dir)
    done = {r["predictionKey"] for s in all_settlements for r in s["results"]}
    newly_done = settle_snapshots(all_snapshots, finals, done, now, verified_finals=verified_finals)
    if newly_done:
        _write_json(settlement_dir / (stamp + ".json"), {
            "generatedAtUtc": now.isoformat().replace("+00:00","Z"),
            "results": newly_done,
            "note": "Settlements are separate from immutable timestamped prediction artifacts.",
        })
    all_settlements += [{
        "results": newly_done,
    }]
    combined = [r for group in all_settlements for r in group["results"]]
    scores = {
        "settledPredictions": len(combined),
        "brier": round(sum(r["brier"] for r in combined) / len(combined), 6) if combined else None,
        "logLoss": round(sum(r["logLoss"] for r in combined) / len(combined), 6) if combined else None,
        "winnerAccuracy": round(sum(r["winnerCorrect"] for r in combined) / len(combined), 6) if combined else None,
    }
    forward = summarize_forward(all_snapshots,combined)
    source_review = review_unsettled_sources(all_snapshots,finals,combined,now,
                                           verified_finals,checked_final_dates)
    index = {
        "schemaVersion": 1, "generatedAtUtc": now.isoformat().replace("+00:00", "Z"),
        "uniqueGames": forward,
        "archiveHealth": {
            "generatedAtUtc": now.isoformat().replace("+00:00", "Z"),
            "newPredictions": len(snapshot.get("predictions", [])),
            "fixtureCoverage": snapshot.get("coverage", {}),
            "observedScheduleChanges": schedule_changes or [],
            "verifiedFixtureRun": True,
            "verifiedNewSettlements": len(newly_done),
            "everArchivedPredictions": sum(len(x["predictions"]) for x in all_snapshots),
            "independentFinalVerification": verified_finals is not None,
            "completedEspnEventsChecked": len(verified_finals or {}),
            "sourceWarnings": source_warnings or [],
            "settlementSourceReview": source_review,
            "status": ("source-partial" if source_warnings else
                       "no-pregame-forecasts" if not all_snapshots else "recording"),
            "policy": "No final settlement without completed ESPN and same-score NCAA evidence",
        },
        "snapshots": [{
            "id": s["snapshotId"],
            "generatedAtUtc": s["generatedAtUtc"],
            "count": len(s["predictions"]),
            "predictions": s["predictions"],
        } for s in all_snapshots[-60:]],
        "settlements": combined[-600:],
        "scores": scores,
        "warning": "Real pre-tipoff, timestamped scheduled-game forecasts only; no backfilled historical predictions.",
    }
    _write_index = folder / "index.json"
    _write_index.write_text(json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return index


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ratings", type=Path, default=Path("web/public/current/2027.json"))
    parser.add_argument("--elo3-boxes", type=Path,
                        help="Same-source 2027 paired boxes; activates immutable Elo3 pretipoff challenger")
    parser.add_argument("--march-boxes",type=Path,help="Optional separate native Four Factors artifact")
    parser.add_argument("--march-priors",type=Path,help="Optional season-verified prior artifact")
    parser.add_argument("--state-space-v2-report",type=Path,help="Pinned State-Space 2.0 historical report")
    parser.add_argument("--team-home-report",type=Path,help="Pinned team-home historical report")
    parser.add_argument("--conference-fit", type=Path, help="Frozen historical tournament conference fit")
    parser.add_argument("--march-optimization",type=Path,help="Pinned historical optimization report; optional research only")
    parser.add_argument("--games", type=Path, default=Path("web/public/current/2027-games.json"),
                        help="Exact accepted scored games from the same source retrieval as ratings")
    parser.add_argument("--online-model", type=Path, help="Current-source 2027 chronologically retrained model JSON")
    parser.add_argument("--state-space", type=Path, help="Optional same-source causal experimental team-state report")
    parser.add_argument("--opponent-model", type=Path, help="Optional same-source opponent-adjusted research report")
    parser.add_argument("--ensemble-model", type=Path, help="Previous-settlement trained, source-paired ensemble shadow metadata")
    parser.add_argument("--out-dir", type=Path, default=Path("web/public/forecasts"))
    parser.add_argument("--scoreboard-json", type=Path, help="Offline fixture JSON for hermetic runs")
    parser.add_argument("--finals-csv", type=Path, help="Offline results CSV")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    ratings = json.loads(args.ratings.read_text(encoding="utf-8"))
    games_file = json.loads(args.games.read_text(encoding="utf-8"))
    if (games_file.get("season") != 2027 or
        games_file.get("retrievedAtUtc") != ratings.get("retrievedAtUtc")):
        raise ValueError("Archived score ledger and ratings retrieval mismatch")
    scored_games = games_file["games"]
    elo3_shadow = (Elo3Pregame(ratings,games_file,
                   json.loads(args.elo3_boxes.read_text(encoding="utf-8")))
                   if args.elo3_boxes else None)
    conference_shadow = None
    if args.conference_fit:
        try:
            fit = json.loads(args.conference_fit.read_text())["conferenceFit"]
            conference_shadow = ConferenceShadow(ratings, games_file, fit)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print("Conference shadow unavailable:", exc)
    march_shadow=None
    if args.march_boxes and args.march_boxes.exists():
        try:
            prior=json.loads(args.march_priors.read_text()) if args.march_priors and args.march_priors.exists() else None
            rows,_,_=read_first(args.out_dir,now)
            boxes=json.loads(args.march_boxes.read_text())
            def optional_report(path):
                try:return json.loads(path.read_text()) if path and path.exists() else None
                except (OSError,ValueError):return None
            ss2=optional_report(args.state_space_v2_report);home_report=optional_report(args.team_home_report)
            try:
                optimization=json.loads(args.march_optimization.read_text()) if args.march_optimization and args.march_optimization.exists() else None
                march_shadow=MarchPregame(ratings,games_file,boxes,prior,rows,now,optimization,ss2,home_report)
            except (OSError,ValueError,KeyError,TypeError) as exc:
                print("Optional optimized score withheld:",type(exc).__name__)
                march_shadow=MarchPregame(ratings,games_file,boxes,prior,rows,now,state_space_report=ss2,home_court_report=home_report)
        except (OSError,ValueError,KeyError,TypeError,ArithmeticError) as exc:
            print("Optional March pretipoff model unavailable:",type(exc).__name__)
    online_model = json.loads(args.online_model.read_text(encoding="utf-8")) if args.online_model else None
    state_space = json.loads(args.state_space.read_text(encoding="utf-8")) if args.state_space else None
    opponent_model = json.loads(args.opponent_model.read_text(encoding="utf-8")) if args.opponent_model else None
    ensemble_model = json.loads(args.ensemble_model.read_text(encoding="utf-8")) if args.ensemble_model else None
    if online_model and online_model.get("generatedAtUtc"):
        if parse_time(online_model["generatedAtUtc"]) > now:
            raise ValueError("online training artifact is newer than archived forecast")

    today = now.astimezone(LOCAL).date()
    source_warnings: list[str] = []
    schedule_changes: list[dict] = []
    checked_final_dates:list[str] = []
    if args.scoreboard_json:
        fixture_data = json.loads(args.scoreboard_json.read_text(encoding="utf-8"))
        scoreboards = fixture_data if isinstance(fixture_data, list) else [fixture_data]
        finals_scoreboards = scoreboards
        checked_final_dates = sorted({
            parse_time(event["date"]).astimezone(LOCAL).date().isoformat()
            for board in finals_scoreboards for event in board.get("events",[])
            if event.get("date")
        })
    else:
        # Revisit unresolved scheduled dates, including previously delayed
        # independently unverified finals, with a bounded lookback and API budget.
        dates = [today + timedelta(days=i) for i in range(3)]
        all_old = _existing(args.out_dir / "snapshots")
        previously_done = {r["predictionKey"] for group in _existing(args.out_dir / "settlements")
                           for r in group.get("results", [])}
        past_days = {
            date.fromisoformat(pred["scheduledEasternDate"])
            for snap in all_old for pred in snap.get("predictions", [])
            if snap["snapshotId"] + ":" + str(pred["eventId"]) not in previously_done
            and today - timedelta(days=45) <=
                date.fromisoformat(pred["scheduledEasternDate"]) <= today
        }
        # Keep the recent three days on every run; rotate the other 12
        # checks across all unresolved older days. Old missing/conflicting
        # games no longer starve recently unresolved games indefinitely.
        completed_dates = choose_espn_final_days(today, now, past_days)
        by_date = {}
        for day in sorted(set(dates + completed_dates)):
            try:
                by_date[day] = retrieve_fixture(day)
            except (OSError, TimeoutError, ValueError, KeyError) as exc:
                source_warnings.append(f"{day.isoformat()}: {type(exc).__name__}")
        scoreboards = [by_date[day] for day in dates if day in by_date]
        finals_scoreboards = [by_date[day] for day in completed_dates if day in by_date]
        checked_final_dates = [day.isoformat() for day in completed_dates if day in by_date]
        if not scoreboards:
            raise RuntimeError("All scheduled ESPN fixture checks failed; no false archive created")
        schedule_changes = detect_schedule_changes(all_old, list(by_date.values()))
    forecast = forecast_scheduled(scoreboards, ratings, now, online_model=online_model,
                                  state_space=state_space, opponent_model=opponent_model,
                                  ensemble_model=ensemble_model, scored_games=scored_games,
                                  elo3_shadow=elo3_shadow,march_shadow=march_shadow,conference_shadow=conference_shadow)
    if args.finals_csv:
        finals_text = args.finals_csv.read_text(encoding="utf-8-sig")
    else:
        finals_text = fetch_csv()
    finals = final_games(finals_text, now.date())
    confirmations = independently_verified_finals(finals_scoreboards)
    index = write_ledger(args.out_dir, forecast, finals, now,
                         verified_finals=confirmations, source_warnings=source_warnings,
                         schedule_changes=schedule_changes,
                         checked_final_dates=checked_final_dates)
    print(f"Pregame futures: {len(forecast['predictions'])} "
          f"(unmatched {forecast['coverage']['unmatchedOrAmbiguous']}). "
          f"Settled archive predictions: {index['scores']['settledPredictions']}. "
          f"Archive: {args.out_dir}")


if __name__ == "__main__":
    main()
