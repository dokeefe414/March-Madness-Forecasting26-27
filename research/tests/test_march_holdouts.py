import unittest
from forecast.march_holdouts import historical_boxes,fixtures,priors_for,score_replay,compare

def record(i="1"):
    return {"id":i,"date":"2025-11-03","home":"101","away":"102","homeScore":80,"awayScore":70}

HEADER="contest_id,season,team_espn_team_id,home_espn_team_id,away_espn_team_id,pts,d_pts,fga,fgm,tpm,tpa,fta,ftm,to,orb,drb,o_poss,d_poss,ortg,drtg\n"
HOME="1,2026,101,101,102,80,70,60,28,6,20,20,18,10,10,20,70,70,114.2857,100\n"
AWAY="1,2026,102,101,102,70,80,60,25,6,20,20,14,10,10,20,70,70,100,114.2857\n"

class HoldoutTests(unittest.TestCase):
    def test_paired_ids_and_score_arithmetic(self):
        b,a=historical_boxes(HEADER+HOME+AWAY,[record()],2026)
        self.assertEqual(a["completePairs"],1)
        self.assertEqual(b["1"]["homeBox"]["factors"]["fg3m"],6)
        games,pairs=fixtures([record()],2026,b)
        self.assertEqual(games[0].winner,101)
        self.assertEqual(pairs["1"]["winnerId"],101)

    def test_duplicate_conflicting_or_wrong_id_rejected(self):
        for raw in (HEADER+HOME+HOME+AWAY,HEADER+HOME.replace(",80,70,",",81,70,")+AWAY,
                    HEADER+HOME.replace(",101,101,102,",",999,101,102,")+AWAY):
            b,a=historical_boxes(raw,[record()],2026)
            self.assertEqual(len(b),0)

    def test_priors_strictly_before_test_and_requires_predecessor(self):
        hist={2024:{"101":1600},2025:{"101":1550},2026:{"101":1900}}
        self.assertEqual(priors_for(hist,2025,.55)[101],1555)
        self.assertEqual(priors_for({2024:{"101":1600}},2026,.55),{})
        self.assertEqual(priors_for(hist,2025,.55),priors_for({2024:hist[2024]},2025,.55))

    def test_compare_is_paired(self):
        rows=[{"season":2026,"day":1,"y":1,"efficiency":.6,"fourFactors":.8},
              {"season":2026,"day":2,"y":0,"efficiency":.9}]
        r=compare(rows,"fourFactors")
        self.assertEqual(r["pairedGames"],1)
        self.assertAlmostEqual(r["brierGain"],.12)
