import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from forecast.accuracy_research import derive
from forecast.conference_shadow import ConferenceShadow
from test_v19_accuracy import write, NOW


class ConferenceShadowTests(unittest.TestCase):
    def test_matched_conferences_and_date_cutoff(self):
        teams = [{"name": str(i), "espnSourceTeamId": str(i), "divisionIConfirmed": True,
                  "divisionConferenceGroupId": str(i // 5)} for i in range(10)]
        games = [{"home": str(i), "away": str(i+5), "date": f"2026-11-{day:02d}",
                  "homeScore": 80, "awayScore": 70} for day in range(1, 6) for i in range(5)]
        ratings = {"season": 2027, "retrievedAtUtc": "2026-11-05T12:00:00Z", "teams": teams,
                   "regularSeasonGames": len(games), "lastGameDate": games[-1]["date"]}
        fit = {"version": "conference-shadow-v1", "weight": .82, "trainingSeasons": list(range(2022, 2027)),
               "games": 335, "ridge": .04}
        def model():
            return ConferenceShadow(ratings, {**ratings, "games": games}, fit)
        def predict(m):
            return m.predict("0", "5", "0", "5", "2026-11-05", .5)
        first = predict(model())
        self.assertEqual(first["home"]["observedTeams"], 4)
        self.assertGreater(first["homeWinProbability"], .5)
        games[-1]["awayScore"] = 150
        self.assertEqual(first, predict(model()))
        self.assertIsNone(model().predict("0", "5", "wrong", "5", "2026-11-05", .5))
        self.assertIsNone(model().predict("0", "5", "0", "5", "2026-11-04", .5))

    def test_only_first_receipt_counts(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            write(root)
            for name in ("late", "early"):
                path = root / "snapshots" / (name + ".json")
                snap = json.loads(path.read_text())
                pick = snap["predictions"][0]
                pick["conferenceHomeWinProbability"] = .7
                pick["conferenceResearch"] = {"homeWinProbability": .7, "baseline": .65,
                    "modelVersion": "conference-shadow-v1", "ratingRetrievedAtUtc": snap["ratingRetrievedAtUtc"],
                    "ratingCutoffExclusive": pick["scheduledEasternDate"], "trainedThroughDate": "2026-11-16",
                    "ncaaTournament": True}
                path.write_text(json.dumps(snap))
                row = derive(root, NOW)["conferenceShadow"][0]
                self.assertEqual(row["frozen"], int(name == "early"))
                self.assertEqual(row["elo"]["games"], row["frozen"])
            self.assertAlmostEqual(row["conference"]["brier"], .09)
