import unittest
from forecast.core import Game
from forecast.elo_v3 import replay
from forecast.march_responsive import GRID

class ResponsiveTests(unittest.TestCase):
    def test_default_unchanged_and_responsive_margin(self):
        close=Game(2027,1,1,2,75,70,"N","a")
        blow=Game(2027,1,1,2,100,70,"N","a")
        x=replay([close],response=(36.,.5,72.))
        y=replay([blow],response=(36.,.5,72.))
        self.assertGreater(y["ratings"][1],x["ratings"][1])
        self.assertAlmostEqual(sum(y["ratings"].values()),3000)
        self.assertEqual(replay([close]),replay([close],response=None))

    def test_dominant_favorite_can_lose_rating_for_narrow_win(self):
        g=Game(2027,1,1,2,72,70,"N","a")
        p=replay([g],priors={1:1800.,2:1400.},response=(36.,.5,72.))
        self.assertLess(p["ratings"][1],1800)

    def test_prior_strength_rewards_tougher_opponent(self):
        g=Game(2027,1,1,2,90,70,"N","a")
        a=replay([g],priors={1:1500.,2:1600.},response=(36.,.5,72.))
        b=replay([g],priors={1:1500.,2:1400.},response=(36.,.5,72.))
        self.assertGreater(a["ratings"][1],b["ratings"][1])

    def test_same_day_no_leakage(self):
        g=Game(2027,1,1,2,90,70,"N","a")
        h=Game(2027,1,2,3,90,70,"N","b")
        r=replay([g,h],response=GRID[0][:3])
        self.assertEqual([v["elo3"] for v in r["rows"]],[.5,.5])
        self.assertEqual(r,replay([h,g],response=GRID[0][:3]))

    def test_smooth_efficiency_distinguishes_high_performers(self):
        def make(m):
            g=[Game(2027,i+1,1,2,90,60,"N",str(i)) for i in range(6)]
            boxes={x.contest_id:{"winnerId":1,"loserId":2,"dayNum":x.day_num,"winner":{"off":100+m,"def":80,"poss":70},"loser":{"off":80,"def":100+m,"poss":70}} for x in g}
            return replay(g,paired_boxes=boxes,response=(36.,.5,72.))["ratingComponents"][1]["efficiency"]
        self.assertGreater(make(50),make(30))
