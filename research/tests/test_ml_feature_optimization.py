import unittest,importlib.util
from forecast.ml_feature_optimization import GROUPS,CORE,ALL,SUBSETS,kept,validate_indices,fit_tree,predict_tree,REFERENCE
from forecast.nonlinear_ml import mirrored
class FeatureTests(unittest.TestCase):
    def test_group_partition(self):
        flat=[i for v in GROUPS.values() for i in v]
        self.assertEqual(len(flat),len(set(flat)))
        self.assertEqual(set(flat)|set(CORE),set(ALL))
        for k in GROUPS:
            ix=kept(k);validate_indices(ix);self.assertFalse(set(ix)&set(GROUPS[k]))
        for ix in SUBSETS.values():validate_indices(ix)
        with self.assertRaises(ValueError):validate_indices((1,2))
    @unittest.skipUnless(importlib.util.find_spec("sklearn"),"Optional ML dependency")
    def test_mirror_after_feature_selection(self):
        rows=[]
        for i in range(300):
            x=[0.]*28;x[0]=(i%10-5)/3;x[2]=1.;x[23]=.5
            rows.append({"x":x,"y":int(i%10>=5)})
        ix=SUBSETS["compact"];m=fit_tree(rows,ix,REFERENCE)
        p=predict_tree(m,rows[:20],ix)
        q=predict_tree(m,[{"x":mirrored(r["x"])} for r in rows[:20]],ix)
        for a,b in zip(p,q):self.assertAlmostEqual(a+b,1.,places=12)
