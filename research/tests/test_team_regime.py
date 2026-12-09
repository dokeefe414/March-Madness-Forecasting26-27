import unittest
from forecast.team_regime import Team,trend,probability,replay_year
from forecast.state_space_v2 import Filter
from forecast.matchup_context import CONFIG
from forecast.core import Game
class RegimeTests(unittest.TestCase):
    def test_sustained_not_single_game(self):
        t=Team()
        for i,v in enumerate([0,0,0,0,1,1,1,1]):t.history.append({"day":i,"raw":v,"adjusted":v,"shooting":0})
        self.assertEqual(trend(t,4,.5)["status"],"improving")
        t.history.clear()
        for i,v in enumerate([0,0,0,0,0,0,0,3]):t.history.append({"day":i,"raw":v,"adjusted":v,"shooting":0})
        self.assertEqual(trend(t,4,.5)["status"],"stable")
    def test_shooting_proxy_and_missing(self):
        t=Team()
        for i,v in enumerate([0,0,0,0,1,1,1,1]):t.history.append({"day":i,"raw":v,"adjusted":0,"shooting":v*12.5})
        self.assertEqual(trend(t,4,.5,False)["status"],"improving")
        self.assertEqual(trend(t,4,.5)["status"],"stable")
        t.history[-1]["adjusted"]=None
        self.assertIsNone(trend(t,4,.5))
        self.assertIsNone(trend(t,4,.5,False))
    def test_same_day_order_and_symmetry(self):
        games=[Game(2027,1,"A","B",80,70,"N","1"),Game(2027,1,"A","C",85,70,"N","2")]
        _,a,_=replay_year(games,{},Filter(CONFIG))
        _,b,_=replay_year(list(reversed(games)),{},Filter(CONFIG))
        self.assertEqual(list(a["A"].history),list(b["A"].history))
        self.assertEqual(a["A"].games,2);self.assertEqual(len(a["A"].history),1)
        h={"signal":.8};x={"signal":-.3}
        self.assertAlmostEqual(probability(.7,h,x,.35)+probability(.3,x,h,.35),1.)
        self.assertEqual(probability(.7,h,None,.35),.7)
