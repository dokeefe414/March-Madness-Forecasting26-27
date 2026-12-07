import unittest
from forecast.core import Game
from forecast.matchup_context import Team,features,season_rows,fit,predict,choose_weights,confidence_audit,WEIGHTS

class MatchupContextTests(unittest.TestCase):
    def test_feature_swap_and_rest(self):
        a,b=Team(boxes=5,last=8,road=3,momentum=.7),Team(boxes=3,last=4)
        a.attack[0]=4;b.allowed[0]=2
        x=features(a,b,10,"neutral");y=features(b,a,10,"neutral")
        self.assertEqual(len(x),17)
        for i,j in zip(x,y):self.assertAlmostEqual(i,-j)
        self.assertLess(x[14],0)
    def test_same_day_and_future_never_leak(self):
        a=Game(2025,1,1,2,80,70,"H","a")
        b=Game(2025,2,1,3,80,70,"N","b")
        c=Game(2025,2,1,4,80,70,"H","c")
        change=Game(2025,2,1,4,120,60,"H","c")
        self.assertEqual(season_rows([a,b,c],{},{} )[1],season_rows([a,b,change],{},{} )[1])
        self.assertEqual(season_rows([a,b,c],{},{} )[1]["x"],season_rows([a,b],{},{} )[1]["x"])
    def test_masked_road_observation(self):
        a=Game(2025,1,1,2,80,70,"H","a")
        b=Game(2025,2,2,3,80,70,"H","b")
        known=season_rows([a,b],{},{})[1]
        masked=season_rows([a,b],{},{},True)[1]
        self.assertGreater(known["x"][15],0)
        self.assertEqual(masked["x"][15],0)
    def test_fit_and_blend(self):
        rows=[{"p":.5,"x":[1.]*17,"y":1,"venue":"neutral","combined":.8} for _ in range(160)]
        w=fit(rows,(0,))
        self.assertGreater(predict(rows[0],(0,),w),.5)
        self.assertIn(choose_weights(rows)["neutral / close"],WEIGHTS)
        self.assertEqual(choose_weights(rows[:10])["neutral / close"],0)
        self.assertEqual(confidence_audit(rows,"combined")[0]["actualFavoriteWin"],1)
