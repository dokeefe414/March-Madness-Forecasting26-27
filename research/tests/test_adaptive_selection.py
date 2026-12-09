import unittest
from forecast.adaptive_selection import mix,train,selected_weights,GRID,ANCHOR,summary
def row(i,y,p,venue="home"):
    return {"id":str(i),"season":2017,"day":i//20,"venue":venue,"y":y,"models":p,"homeGames":4,"awayGames":6,"momentumGap":0}
class AdaptiveTests(unittest.TestCase):
    def test_convex_grid_and_symmetry(self):
        for w in GRID:
            self.assertAlmostEqual(sum(w),1)
            self.assertAlmostEqual(mix([.2,.4,.6,.8],w)+mix([.8,.6,.4,.2],w),1)
    def test_fallback_and_holdout_invariance(self):
        d=[row(i,int(i%5<4),[.6,.6,.6,.8]) for i in range(300)]
        a=train(d,d)
        self.assertIsNone(a["family"])
        x=row(400,0,[.3,.4,.5,.6],"neutral")
        self.assertEqual(selected_weights(x,a),a["fixedWeights"])
        self.assertEqual(summary([x],a)["routedGames"],0)
    def test_local_routes(self):
        # Global compromise, venue-specific experts are reliable in distinct
        # development regimes.
        d=[row(i,1,[.9,.6,.6,.55],"neutral") for i in range(300)]+[row(i+300,1,[.55,.6,.6,.9]) for i in range(300)]
        a=train(d,d)
        self.assertIsNotNone(a["family"])
        self.assertNotEqual(selected_weights(d[0],a),selected_weights(d[-1],a))
