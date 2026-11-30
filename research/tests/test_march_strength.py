import unittest
from datetime import datetime, timezone, timedelta
from forecast.march_sources import parse_summary, historical_games, header_audit, native_factors
from forecast.march_strength import replay, adaptive, current_tune, factor_signal, FIELDS, calibrate, metrics

CONFIG=(18.,40.,350.,12.,12.,.55)

def game(i,day,score=80):
    return dict(id=str(i),date=day,home="1",away="2",homeScore=score,awayScore=70,neutral=False)

def box():
    return {"homeBox":{"off":115.,"def":100.,"poss":70.},
            "awayBox":{"off":100.,"def":115.,"poss":70.}}

def summary():
    stats={"fieldGoalsMade-fieldGoalsAttempted":"25-60",
           "threePointFieldGoalsMade-threePointFieldGoalsAttempted":"5-20",
           "freeThrowsMade-freeThrowsAttempted":"15-20",
           "offensiveRebounds":"10","defensiveRebounds":"20","turnovers":"10"}
    return {"header":{"id":"101","competitions":[{"status":{"type":{"name":"STATUS_FINAL","completed":True}},
             "competitors":[{"team":{"id":"1"},"score":"70"},{"team":{"id":"2"},"score":"65"}]}]},
             "boxscore":{"teams":[{"team":{"id":i},"statistics":[{"name":k,"displayValue":v if k!="freeThrowsMade-freeThrowsAttempted" or i=="1" else "10-20"} for k,v in stats.items()]} for i in ("1","2")]}}

class MarchStrengthTests(unittest.TestCase):
    def test_exact_score_boxes(self):
        p=summary()
        b=parse_summary(p,"101",{"1":70,"2":65})
        self.assertEqual(b["1"]["fg3m"],5)
        with self.assertRaises(ValueError):
            parse_summary(p,"101",{"1":65,"2":70})
        p["boxscore"]["teams"][0]["statistics"][0]["displayValue"]="24-60"
        with self.assertRaises(ValueError):
            parse_summary(p,"101",{"1":70,"2":65})

    def test_header_reports_missing(self):
        self.assertIn("fg3m",header_audit("contest_id,team,ortg\n1,X,100\n")["missingRequiredRawFields"])

    def test_incomplete_history_abstains(self):
        alias="league,team_id,team_id_source,source,name_kind,value,valid_from,valid_to\nmbb,1,espn,ncaa,name,A,2024,2026\nmbb,2,espn,ncaa,name,B,2024,2026\n"
        raw="season,game_date,contest_id,home,away,home_score,away_score\n2026,2025-11-10,1,A,B,80,70\n"
        rows,audit=historical_games(raw,alias,2026)
        self.assertEqual(rows,[])
        self.assertEqual(audit["mappedGames"],1)
        self.assertFalse(audit["eligible"])

    def test_day_is_atomic(self):
        a=[game(1,"2026-11-01"),game(2,"2026-11-01"),game(3,"2026-11-02")]
        b=[game(1,"2026-11-01",60),a[1],a[2]]
        x,_=replay(a,{"1":box()},CONFIG)
        y,_=replay(b,{"1":box()},CONFIG)
        self.assertEqual(x[1]["candidate"],y[1]["candidate"])
        self.assertNotEqual(x[2]["candidate"],y[2]["candidate"])
        self.assertEqual(x[0]["candidate"],x[1]["candidate"])

    def test_prior_changes_prediction(self):
        x,_=replay([game(1,"2026-11-01")],{},CONFIG,{"1":1600})
        y,_=replay([game(1,"2026-11-01")],{},CONFIG)
        self.assertGreater(x[0]["candidate"],y[0]["candidate"])

    def test_factor_requires_two_sides(self):
        a=box()["homeBox"]
        a["factors"]=parse_summary(summary(),"101",{"1":70,"2":65})["1"]
        self.assertIsNone(factor_signal(a,box()["awayBox"]))
        self.assertIsNotNone(factor_signal(a,a))

    def test_nested_dates(self):
        rows=[game(i,f"2026-11-{i:02d}") for i in range(1,17)]
        result=current_tune(rows,{}, {})
        self.assertEqual(result["blocks"][0]["trainThrough"],"2026-11-07")
        self.assertEqual(result["blocks"][0]["testFrom"],"2026-11-08")
        changed=[{**r,"homeScore":60} if r["date"]>="2026-11-08" else r for r in rows]
        other=current_tune(changed,{}, {})
        self.assertEqual(result["blocks"][0]["selected"],other["blocks"][0]["selected"])
        self.assertEqual(result["blocks"][0]["temperature"],other["blocks"][0]["temperature"])

    def test_delayed_settlements_cannot_fit(self):
        now=datetime(2026,11,20,tzinfo=timezone.utc)
        rows=[]
        for i in range(90):
            day=(now-timedelta(days=10-i//10)).date().isoformat()
            rows.append(dict(id=str(i),date=day,at=now-timedelta(days=15),
                             settled=now+timedelta(days=1),y=1,home="A",away="B",neutral=True,
                             elo=.6,p={FIELDS[0]:.6,FIELDS[1]:.9}))
        test=dict(rows[-1],id="test",date="2026-11-20",at=now)
        out=adaptive(rows+[test])[-1]
        self.assertEqual(out["trainedGames"],0)
        self.assertEqual(out["candidate"],.6)
        known=[{**r,"settled":now-timedelta(days=1)} for r in rows]
        fitted=adaptive(known+[test])[-1]
        self.assertGreater(fitted["candidate"],.6)
        self.assertAlmostEqual(sum(fitted["weights"].values()),1.)
        self.assertGreaterEqual(fitted["weights"][FIELDS[0]],.6)

    def test_calibration(self):
        self.assertAlmostEqual(calibrate(.8,1),.8)
        self.assertLess(calibrate(.8,1.5),.8)
        self.assertEqual(metrics([{"p":.5,"y":1}],"p")["accuracy"],.5)

    def test_native_aliases(self):
        row=dict(fga="60",fgm="25",tpm="5",tpa="20",ftm="15",fta="20",
                 to="10",orb="10",drb="20",pts="70",d_pts="65")
        self.assertEqual(native_factors(row,70,65)["fg3m"],5)
        self.assertEqual(native_factors(row,70,65)["tov"],10)
        with self.assertRaises(ValueError):
            native_factors(row,70,66)
