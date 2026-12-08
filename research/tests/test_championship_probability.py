import unittest,math
from forecast.championship_probability import distribution,fit,evaluate,UNIFORM,RANK_GRID,CHALLENGERS
class ProbabilityTests(unittest.TestCase):
    def teams(self):
        return {i:{"rank":i,"rating":1650-15*i,"winPct":.9-.02*i,"margin":20-i} for i in range(1,21)}
    def test_mass_and_monotonicity(self):
        t=self.teams()
        for c in (UNIFORM,*RANK_GRID,*CHALLENGERS):
            p=distribution(t,c)
            self.assertAlmostEqual(sum(p.values()),1.)
            self.assertTrue(all(0<v<1 for v in p.values()))
            self.assertGreaterEqual(p[1],p[20])
    def test_uniform_score_and_reliability(self):
        t=self.teams();y={"season":2003,"championId":1,"champion":"A","teams":t}
        d=evaluate([y],UNIFORM)
        self.assertAlmostEqual(d["logLoss"],math.log(20))
        self.assertAlmostEqual(d["brier"],1-1/20)
        self.assertAlmostEqual(sum(b["expectedTitles"] for b in d["reliability"]),1)
        self.assertEqual(sum(b["observedTitles"] for b in d["reliability"]),1)
    def test_holdout_does_not_tune_configs(self):
        t=self.teams()
        d=[{"season":y,"championId":1,"champion":"A","teams":t} for y in range(2003,2007)]
        h={**d[0],"season":2013}
        a,p=fit(d,[h],t);b,_=fit(d,[{**h,"championId":20}],t)
        self.assertEqual(a["selectedControl"],b["selectedControl"])
        self.assertEqual(a["selectedChallenger"],b["selectedChallenger"])
        self.assertAlmostEqual(sum(v["probability"] for v in p.values()),1.)
        self.assertTrue(all(v["parameterP10"]<=v["parameterP90"] for v in p.values()))
