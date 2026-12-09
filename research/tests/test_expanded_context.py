import unittest
from forecast.expanded_context import Team,features,profile,KEYS,contexts
from forecast.core import Game
class ContextTests(unittest.TestCase):
    def test_symmetry_and_coverage(self):
        a=Team([1.]*5,[.5]*5,[1.]*5);b=Team([-.5]*5,[0.]*5,[0.]*5)
        x,e=features(a,b,[1.]);y,_=features(b,a,[-1.])
        self.assertEqual(len(x),len(KEYS))
        for p,q in zip(x,y):self.assertAlmostEqual(p,-q)
        self.assertTrue(all(e.values()))
        z,e=features(Team(),b,[])
        self.assertEqual(z,[0.]*len(KEYS));self.assertFalse(any(e.values()))
    def test_same_date_and_future_invariance(self):
        history={2026:{}}
        g=[Game(2027,1,1,2,80,70,"N","1"),Game(2027,1,1,2,85,70,"N","2"),Game(2027,2,1,2,80,70,"N","3")]
        a=contexts(g,history,2027);b=contexts(g[:2],history,2027)
        self.assertEqual(a["1"],b["1"]);self.assertEqual(a["2"],b["2"])
        self.assertEqual(a["1"]["pairGames"],0);self.assertEqual(a["2"]["pairGames"],0)
        self.assertEqual(a["3"]["pairGames"],2)
