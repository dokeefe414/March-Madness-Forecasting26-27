import unittest
try:
    import numpy as np
except ImportError:
    np=None
from forecast.possession_simulator import Profile,matchup,sample_game,empirical_crps,simulate_side,measure,seed_for

@unittest.skipIf(np is None,"NumPy installed by dedicated simulator workflow")
class PossessionTests(unittest.TestCase):
    def test_seed_and_scores(self):
        rates=matchup(Profile(),Profile())
        a,b=sample_game(seed_for("game"),70,6,rates,rates,1024)
        c,d=sample_game(seed_for("game"),70,6,rates,rates,1024)
        self.assertTrue(np.array_equal(a,c) and np.array_equal(b,d))
        self.assertTrue(np.all(a>=0) and np.all(b>=0))
        self.assertGreater(np.corrcoef(a,b)[0,1],0)
    def test_turnovers_and_makes(self):
        rng=np.random.default_rng(7)
        n=np.full(2048,70)
        self.assertTrue(np.all(simulate_side(rng,n,(1.,0.,.4,.5,.35,.7,.3))==0))
        a=simulate_side(rng,n,(0.,0.,0.,1.,0.,0.,0.))
        self.assertTrue(np.all(a==140))
    def test_crps_and_ties(self):
        self.assertAlmostEqual(empirical_crps([0,2],1),.5)
        x=measure(np.zeros(10),np.full(10,140),{"margin":0,"total":140})
        self.assertEqual(x["p"],.5)
        self.assertEqual(x["totalCRPS"],0)
    def test_recenter(self):
        m=np.array([-10.,2.,15.]);x=m-np.mean(m)+4
        self.assertAlmostEqual(float(np.mean(x)),4)
        self.assertAlmostEqual(float(np.std(x)),float(np.std(m)))
