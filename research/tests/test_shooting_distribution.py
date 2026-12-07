import unittest
from forecast.core import Game
from forecast.shooting_distribution import ShotState,shot_moments,forecast,crps,season_rows,BASELINE,score_metrics

class ShootingTests(unittest.TestCase):
    def test_shooting_rates_and_variance(self):
        a,b=ShotState(),ShotState()
        x=shot_moments(a,b,70)
        self.assertGreater(x[0],0)
        self.assertGreater(x[1],0)
        for _ in range(12):a.add(((20,12,10),(35,20,12),70))
        self.assertGreater(shot_moments(a,b,70)[0],x[0])
    def test_fixed_mean_variance_ablation(self):
        row={"baseMargin":5,"baseTotal":145,"baseMS":15,"baseTS":19,"shotMargin":8,"shotTotal":150,"adaptiveMV":400,"adaptiveTV":625}
        x,y=forecast(row,BASELINE),forecast(row,(0,1,1))
        self.assertEqual(x["margin"],y["margin"])
        self.assertEqual(x["total"],y["total"])
        self.assertLess(y["p"],x["p"])
        self.assertLess(crps(0,0,10),crps(0,15,10))
    def test_prior_day_and_current_box_invariance(self):
        games=[Game(2025,i,1,2,80,70,"N",str(i)) for i in range(1,6)]
        def side(sc):
            return {"poss":70,"off":sc/70*100,"def":100,"factors":{"fga":60,"fgm":30 if sc==80 else 25,"fg3m":10,"fta":15,"tov":12,"orb":9,"drb":22},"extras":{"fg3a":25,"ftm":10}}
        pairs={g.contest_id:{"winner":side(80),"loser":side(70)} for g in games}
        rows=season_rows(games,pairs,{},True)
        self.assertEqual([r["day"] for r in rows],[4,5])
        other=dict(pairs);other["4"]={"winner":side(70),"loser":side(80)}
        self.assertEqual(rows[0],season_rows(games,other,{},True)[0])
        self.assertEqual(rows[0],season_rows(games[:4],pairs,{},True)[0])
        self.assertEqual(score_metrics(rows,BASELINE)["games"],2)
