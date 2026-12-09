import unittest
from forecast.expanded_features import team_profile,rotation_profile,TEAM_GROUPS,apply,design
from forecast.player_intelligence import empty
class ExpandedTests(unittest.TestCase):
    def test_schedule_profile_and_cutoff(self):
        h=[{"day":i*2,"opp":100,"oppPrior":50,"residual":(-1)**i,"points":70+i,"away":i%2} for i in range(5)]
        self.assertIsNone(team_profile(h[:4],12))
        p=team_profile(h,12)
        self.assertAlmostEqual(p["scheduleStrength"][0],.5)
        self.assertEqual(p["congestion"][2],4/7)
        self.assertEqual(set(p),set(TEAM_GROUPS))
    def test_missing_rotation_and_baseline(self):
        self.assertIsNone(rotation_profile("A",{}, {}, {}, []))
        rows=[{"p":.7,"y":1,"eligible":False,"groups":{"a":[1.]}}]
        self.assertEqual(apply(design(rows,("a",)),[10.],1.)[0]["p"],.7)
    def test_rotation_prior_production(self):
        old={**empty(),"minutes":200.,"points":100,"field_goals_attempted":80,"field_goals_made":35,"assists":20}
        now={**empty(),"minutes":100.}
        p=rotation_profile("A",{"1":now},{"A":{"1":old}},{"1":{"A"}},[{"1":30}]*3)
        self.assertEqual(p["returningProduction"],[1.,1.,1.,1.])
        self.assertEqual(p["rotationChanges"][0],1.)
