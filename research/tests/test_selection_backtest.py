import unittest,math
from forecast.core import Game
from forecast.selection_backtest import features,constrained_probabilities,fit,linear,labeled,score
class SelectionBacktestTests(unittest.TestCase):
    def test_future_game_cannot_change_features(self):
        members={1:"a",2:"a",3:"b"}
        a=[Game(2025,10,1,2,80,70)]
        b=a+[Game(2025,90,2,3,90,60)]
        self.assertEqual(features(a,members,35),features(b,members,35))
        self.assertEqual(len(features(a,members,35)),3)
        self.assertEqual(next(r["games"] for r in features(a,members,35) if r["id"]==3),0)
    def test_known_total_constrained(self):
        p=constrained_probabilities([i/10 for i in range(100)],68)
        self.assertAlmostEqual(sum(p),68,places=7)
        self.assertTrue(all(a<b for a,b in zip(p,p[1:])))
    def test_fit_only_given_labels_and_seed_conditional(self):
        rows=[{"id":i,"x":[i/50],"y":int(i>=40),"seed":max(1,16-i//5) if i>=40 else None} for i in range(100)]
        m=fit(rows,(0,));s=fit(rows,(0,),True)
        self.assertGreater(linear(m,rows[-1]),linear(m,rows[0]))
        self.assertLess(linear(s,rows[-1]),linear(s,rows[40]))
        self.assertEqual(s["trainingRows"],60)
    def test_incomplete_truth_rejected(self):
        with self.assertRaises(ValueError):labeled([{"id":1}],{1:1})
