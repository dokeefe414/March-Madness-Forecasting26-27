import unittest
from forecast.learned_field import simulate,baseline_rows,ORIGIN,SELECTION_DAY
from forecast.selection_backtest import constrained_probabilities
class LearnedFieldTests(unittest.TestCase):
    def test_expansion_preserves_order_and_changes_mass(self):
        logits=[i/20-3 for i in range(100)]
        a=constrained_probabilities(logits,68);b=constrained_probabilities(logits,76)
        self.assertAlmostEqual(sum(a),68,places=7)
        self.assertAlmostEqual(sum(b),76,places=7)
        self.assertTrue(all(x<y for x,y in zip(a,b)))
        self.assertEqual((SELECTION_DAY-ORIGIN).days,132)
    def test_scenarios_conserve_and_repeat(self):
        teams={str(i):{"power":1500.+i} for i in range(96)}
        groups={str(i):[str(3*i+j) for j in range(3)] for i in range(32)}
        logits={t:int(t)/30 for t in teams};seeds={t:16-int(t)/8 for t in teams}
        a=simulate(teams,groups,logits,seeds,[-2.,0.,2.],100,23)
        self.assertEqual(a,simulate(teams,groups,logits,seeds,[-2.,0.,2.],100,23))
        for k,n in (("aq",32),("atLarge",44),("opening",24),("champion",1),("final4",4)):
            self.assertEqual(sum(x[k] for x in a.values()),100*n)
        for t,c in a.items():
            self.assertEqual(sum(c["seed"+str(s)] for s in range(1,17)),c["aq"]+c["atLarge"])
            self.assertLessEqual(c["aq"]+c["atLarge"],100)
    def test_stale_baseline_rejected(self):
        with self.assertRaises(ValueError):baseline_rows({},{"retrievedAtUtc":"x"},["a"])

    def test_current_feature_alignment_and_full_transfer(self):
        from test_field_scenarios import fixture
        from forecast.learned_field import current_features,build,YEARS
        from forecast.field_scenarios import build as heuristic
        r,g,p=fixture()
        original=g["games"]
        g["games"]=[{**row,"id":str(i)+":"+row["id"]} for i in range(4) for row in original]
        r["regularSeasonGames"]=len(g["games"])
        teams,groups,rows,cutoff,audit=current_features(r,g,p)
        self.assertEqual(audit["diFeatureGames"],128)
        self.assertEqual(len(rows),96)
        self.assertEqual(sum(v["games"] for v in rows.values()),256)
        baseline=heuristic(r,g,p,100,17)
        model={"indices":[0],"mean":[0.],"sd":[1.],"weights":[0.,1.]}
        seed={**model,"weights":[8.,-2.]}
        historical=dict(cutoffDay=cutoff,trainingSeasons=list(YEARS),trainingRows=1000,folds=[],powerOnly={},learned={},
                        positiveSeasons=6,researchGate=True,source={},selection=model,seed=seed,seedResiduals=[-2.,0.,2.])
        result=build(r,g,p,baseline,historical,100,17)
        for key,mass in (("wholeField68",68),("wholeField76",76),("scenarioField",76),("scenarioAQ",32),("scenarioAtLarge",44),("scenarioOpening",24),("scenarioTitle",1),("scenarioFinal4",4)):
            self.assertAlmostEqual(sum(t[key] for t in result["teams"]),mass,places=6)
        self.assertEqual(result,build(r,g,p,baseline,historical,100,17))
        with self.assertRaises(ValueError):
            build(r,g,p,baseline,{**historical,"cutoffDay":cutoff+1},100,17)
        with self.assertRaises(ValueError):
            build(r,g,p,baseline,{**historical,"researchGate":False},100,17)
