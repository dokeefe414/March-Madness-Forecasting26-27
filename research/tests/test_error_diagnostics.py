import unittest
from datetime import datetime,timezone
from forecast.error_diagnostics import source_boxes,build,match_box,counts

class ErrorDiagnosticsTests(unittest.TestCase):
    def fixture(self):
        now=datetime(2026,12,7,16,tzinfo=timezone.utc);s=now.isoformat()
        h={"poss":70.,"factors":{"fgm":28,"fga":60,"fg3m":8,"fg3a":20,"ftm":6,"fta":9,"orb":10,"drb":20,"tov":11}}
        a={"poss":70.,"factors":{"fgm":25,"fga":60,"fg3m":5,"fg3a":22,"ftm":5,"fta":8,"orb":8,"drb":19,"tov":13}}
        g={"id":"ncaa","date":"2026-12-06","home":"A","away":"B","homeScore":70,"awayScore":60}
        ratings={"mode":"current","season":2027,"retrievedAtUtc":s,"regularSeasonGames":1}
        games={"season":2027,"retrievedAtUtc":s,"games":[g]}
        boxes={"season":2027,"retrievedAtUtc":s,"acceptedScoreGames":1,"games":[{**g,"homeBox":h,"awayBox":a}]}
        row={"id":"espn","date":g["date"],"home":"B","away":"A","h":60,"a":70,"y":0,"neutral":True,"p":{"Production":.9,"Other":.2}}
        return now,ratings,games,boxes,row
    def test_reversed_exact_match_and_error(self):
        now,r,g,b,row=self.fixture()
        index,source=source_boxes(r,g,b,now);box=match_box(row,index)
        self.assertEqual(sum(box["pointMargin"].values()),-10)
        self.assertIsNone(box["threePointResidualGap"])
        self.assertIsNone(match_box({**row,"a":71},index))
        result=build([row],index,source,now,1)
        prod=result["models"]["Production"]
        self.assertEqual(prod["summary"]["highConfidenceMisses"],1)
        self.assertEqual(prod["matchedAlternatives"][0]["rescues"],1)
        self.assertEqual(prod["wrongBox"]["games"],1)
        self.assertLess(prod["wrongBox"]["factors"]["efg"]["meanFavoriteGap"],0)
    def test_ties_not_losses_and_unmatched(self):
        now,r,g,b,row=self.fixture()
        result=build([{**row,"p":{"Production":.5}}],{}, {},now,1)["models"]["Production"]
        self.assertEqual(result["summary"]["wrongPicks"],0)
        self.assertEqual(result["summary"]["ties"],1)
        self.assertIsNone(result["summary"]["observedFavoriteWinRate"])
        self.assertEqual(result["boxCoverage"],0)
    def test_source_mismatch_and_ambiguous(self):
        now,r,g,b,row=self.fixture()
        with self.assertRaises(ValueError):source_boxes(r,g,{**b,"retrievedAtUtc":"bad"},now)
        g["games"].append({**g["games"][0],"id":"other"})
        r["regularSeasonGames"]=b["acceptedScoreGames"]=2
        index,_=source_boxes(r,g,b,now);self.assertEqual(index,{})
    def test_score_identity_required(self):
        now,r,g,b,row=self.fixture()
        self.assertIsNone(counts(b["games"][0]["homeBox"],71))
