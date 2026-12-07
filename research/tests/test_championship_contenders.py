import unittest
from forecast.core import Game
from forecast.championship_contenders import profile,passes,reasons,envelope,select,assess,current
class ChampionshipTests(unittest.TestCase):
    def test_profile_and_ties(self):
        g=[Game(2025,i,1,2,80,70,"H",str(i)) for i in range(5)]
        p=profile(g)
        self.assertEqual(p[1]["rank"],1);self.assertEqual(p[1]["wins"],5)
        self.assertEqual(p[2]["margin"],-10);self.assertEqual(profile(g[:3]),{})
    def test_envelope_and_independent_selection(self):
        def t(rank,wp,m):return {"rank":rank,"winPct":wp,"margin":m}
        a={"season":2003,"champion":"A","championId":1,"cutoffDay":40,"teams":{1:t(10,.8,8),2:t(25,.6,4)}}
        b={"season":2013,"champion":"B","championId":2,"cutoffDay":40,"teams":{1:t(10,.8,8),2:t(25,.6,4)}}
        rule=select([a]);self.assertEqual(assess([a],rule)["championsCaptured"],1)
        self.assertEqual(assess([b],rule)["championsCaptured"],0)
        self.assertEqual(assess([a,b],envelope([a,b]))["championsCaptured"],2)
        self.assertTrue(reasons(b["teams"][2],rule))
    def test_source_timestamp_guard(self):
        with self.assertRaises(ValueError):current({"season":2027,"mode":"current","retrievedAtUtc":"a"},{"season":2027,"retrievedAtUtc":"b"})
