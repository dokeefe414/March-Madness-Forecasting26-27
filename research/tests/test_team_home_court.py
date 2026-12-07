import unittest
from datetime import datetime,timezone
from forecast.team_home_court import TeamHomeFilter,CONFIG,MIN_OBS
from forecast.state_space_v2 import Filter
from forecast.state_space_v2_shadow import make_receipt,validate,supported
class TeamHomeTests(unittest.TestCase):
    def test_shrinkage_and_venue(self):
        m=TeamHomeFilter(CONFIG,{},20.)
        for _ in range(MIN_OBS-1):m.update_day([("a","b",20,"home")])
        self.assertEqual(m.home_advantage("a"),75)
        m.update_day([("a","c",20,"home")])
        self.assertGreater(m.home_advantage("a"),75)
        self.assertEqual(m.home_advantage("b"),75)
        n=m.home_count["a"]
        m.update_day([("a","b",20,"neutral"),("a","c",20,"unknown")])
        self.assertEqual(m.home_count["a"],n)
        self.assertAlmostEqual(m.predict("a","b","neutral")+m.predict("b","a","neutral"),1.)
    def test_same_day_and_reversed_orientation(self):
        x=TeamHomeFilter(CONFIG,{},8.);y=TeamHomeFilter(CONFIG,{},8.)
        x.update_day([("a","b",10,"home")]);y.update_day([("b","a",-10,"away")])
        self.assertAlmostEqual(x.home_residual["a"],y.home_residual["a"])
        self.assertAlmostEqual(x.state("a").mean,y.state("a").mean)
    def test_frozen_receipts_and_tampering(self):
        priors={"a":1500.,"b":1500.,**{str(i):1500. for i in range(300)}}
        model=Filter(CONFIG,priors)
        model.update_day([("a","b",10,"home")])
        at="2026-12-07T12:00:00+00:00";day="2026-12-07"
        for neutral in (True,False):
            r=make_receipt((model,{"home":1},"2026-12-06"),"a","b",neutral,day,at,at)
            pred={"scheduledEasternDate":day,"neutralSite":neutral};snap={"ratingRetrievedAtUtc":at,"generatedAtUtc":at}
            outer={"trainedThroughDate":"2026-12-06","priorGeneratedAtUtc":at,"priorTeams":302,"sourceGames":1}
            validate(r,pred,snap,outer)
            self.assertEqual(r["homeAdvantage"],0 if neutral else 75)
            for patch in ({"homeWinProbability":.01},{"trainedThroughDate":day},{"homeAdvantage":100},{"priorTeams":1}):
                with self.assertRaises(ValueError):validate({**r,**patch},pred,snap,outer)
    def test_no_unsupported_config(self):
        self.assertFalse(supported({}))
