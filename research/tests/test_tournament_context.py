import unittest

from forecast.tournament_context import evaluate, is_tournament, venue_history


class TournamentContextTests(unittest.TestCase):
    def test_postseason_identity(self):
        final = {"notes_headline": "Men's Basketball Championship - Final Four",
                 "tournament_id": 22, "season_type": 3}
        self.assertTrue(is_tournament(final))
        for override in ({"tournament_id": 21}, {"season_type": 2}, {"notes_headline": "NIT - Final"}):
            self.assertFalse(is_tournament({**final, **override}))

    def test_venue_history_excludes_target_and_same_day(self):
        games = {gid: {"id": gid, "date": day, "home": "A", "away": opponent}
                 for gid, day, opponent in [("1", "01", "B"), ("2", "02", "C"),
                                             ("3", "02", "B"), ("4", "03", "B")]}
        venues = {gid: {"id": gid, "state": gid} for gid in games}
        self.assertIsNone(venue_history(games, venues, {"4"})["4"])
        del games["2"]
        first = venue_history(games, venues, {"4"})
        self.assertEqual(first["4"], [0, 0])
        venues["4"] = None
        self.assertEqual(first, venue_history(games, venues, {"4"}))

    def test_future_invariance_and_matched_fallback(self):
        row = {"p": .6, "y": 1, "venue": None, "conference": [.8], "rotation": [.3]}
        seasons = {year: [row] for year in range(2022, 2025)}
        result = evaluate(seasons)
        fold = result["bySeason"][0]["models"]
        for name in ("venue", "combined"):
            self.assertEqual(fold[name]["covered"], 0)
            self.assertEqual(fold[name]["brier"], fold["baseline"]["brier"])
        seasons[2024] = [{**row, "y": 0}]
        self.assertEqual(result["bySeason"][0], evaluate(seasons)["bySeason"][0])
