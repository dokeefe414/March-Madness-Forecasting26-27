"""Prior-date conference forecast for new 2027 first-pick receipts."""
import math
from collections import Counter, defaultdict

from .historical_integration import conference_mean
from .matchup_context import logistic, logit
from .state_space_v2 import BASE, Filter

VERSION = "conference-shadow-v1"


class ConferenceShadow:
    def __init__(self, ratings, ledger, fit):
        self.stamp = ratings["retrievedAtUtc"]
        games = ledger["games"]
        if (ratings.get("season") != 2027 or ledger.get("season") != 2027
                or self.stamp != ledger.get("retrievedAtUtc")
                or len(games) != ratings.get("regularSeasonGames")
                or max((g["date"] for g in games), default=None) != ratings.get("lastGameDate")):
            raise ValueError("Conference shadow score ledger mismatch")
        if (fit["version"] != VERSION or fit["trainingSeasons"] != list(range(2022, 2027))
                or fit["games"] != 335 or fit["ridge"] != .04 or not math.isfinite(fit["weight"])):
            raise ValueError("Invalid historical conference fit")
        self.weight = fit["weight"]
        self.days = defaultdict(list)
        for g in games:
            self.days[g["date"]].append((g["home"], g["away"], g["homeScore"]-g["awayScore"], "unknown"))
        self.members = {}
        self.ids = {}
        counts = Counter(t.get("espnSourceTeamId") for t in ratings["teams"])
        for team in ratings["teams"]:
            tid = team.get("espnSourceTeamId")
            group = team.get("divisionConferenceGroupId")
            if team.get("divisionIConfirmed") is True and tid and counts[tid] == 1 and group:
                self.members[team["name"]] = {"di": True, "conferenceId": group}
                self.ids[team["name"]] = str(tid)
        self.cache = {}

    def predict(self, home, away, home_id, away_id, cutoff, baseline):
        if (not home_id or not away_id or home == away or self.ids.get(home) != str(home_id)
                or self.ids.get(away) != str(away_id)):
            return None
        if cutoff not in self.cache:
            model = Filter(BASE)
            dates = sorted(day for day in self.days if day < cutoff)
            for day in dates:
                model.update_day(self.days[day])
            self.cache[cutoff] = model, dates[-1] if dates else None
        model, through = self.cache[cutoff]
        summaries = []
        for team in (home, away):
            group = self.members[team]["conferenceId"]
            evidence = conference_mean(model, self.members, group, {home, away})
            if evidence is None:
                return None
            summaries.append({"conferenceId": group, **evidence})
        gap = (summaries[0]["meanSkill"] - summaries[1]["meanSkill"]) / 100
        return {"modelVersion": VERSION, "ratingRetrievedAtUtc": self.stamp,
                "ratingCutoffExclusive": cutoff, "trainedThroughDate": through,
                "weight": self.weight, "home": summaries[0], "away": summaries[1],
                "baseline": baseline, "homeWinProbability": round(logistic(logit(baseline) + self.weight*gap), 7)}
