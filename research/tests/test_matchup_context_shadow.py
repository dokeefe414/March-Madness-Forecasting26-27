import unittest
from forecast.matchup_context_shadow import build,receipt,validate,correction

class ContextShadowTests(unittest.TestCase):
    def fixture(self):
        priors={str(i):1500. for i in range(300)}
        records=[];boxes={}
        for i in range(4):
            gid=str(i);g={"id":gid,"date":f"2026-11-0{i+1}","home":"0","away":"1","homeScore":80,"awayScore":70}
            records.append(g)
            side={"off":110.,"poss":70.,"factors":{"fga":60,"fgm":25,"fg3m":8,"fg3a":20,"orb":10,"drb":20,"tov":12}}
            boxes[gid]={"homeBox":side,"awayBox":side}
        return records,boxes,priors
    def test_receipt_and_causality(self):
        records,boxes,priors=self.fixture()
        day="2026-11-04";stamp="2026-11-04T12:00:00+00:00"
        a=receipt(build(records,boxes,priors,day),"0","1",True,day,stamp,stamp)
        self.assertIsNotNone(a)
        records[-1]["homeScore"]=120
        self.assertEqual(a,receipt(build(records,boxes,priors,day),"0","1",True,day,stamp,stamp))
        pred={"scheduledEasternDate":day,"neutralSite":True};snap={"ratingRetrievedAtUtc":stamp,"generatedAtUtc":stamp}
        outer={"trainedThroughDate":"2026-11-03","priorGeneratedAtUtc":stamp,"priorTeams":300,"sourceGames":3,"pairedBoxGames":3}
        validate(a,pred,snap,outer)
        with self.assertRaises(ValueError):validate({**a,"homeWinProbability":.999},pred,snap,outer)
        with self.assertRaises(ValueError):validate({**a,"cutoffExclusive":"2026-11-05"},pred,snap,outer)
        self.assertIsNone(receipt(build(records,{},priors,day),"0","1",True,day,stamp,stamp))
    def test_symmetry(self):
        x=[.1]*17;x[15]=0
        self.assertAlmostEqual(correction(.3,x,True)[-1]+correction(.7,[-v for v in x],True)[-1],1.)
