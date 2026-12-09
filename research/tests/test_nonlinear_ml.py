import unittest,importlib.util
from forecast.nonlinear_ml import FEATURES,mirrored,vector,fit_model,predict,blend,selection
def row(i):
    r={"p":.65,"x":[0.]*17,"venue":"home","boxEligible":True,"scheduleEligible":True}
    p,x=vector(r,5,3,(1550,125,True),(1500,150,True))
    x[0]=(i%10-5)/3
    return {"p":p,"x":x,"y":int(i%10>=5),"season":2017,"day":i//10,"venue":"home"}
class MLTests(unittest.TestCase):
    def test_feature_width_and_mirror(self):
        r=row(1);x=r["x"];self.assertEqual(len(x),28)
        self.assertEqual(mirrored(mirrored(x)),x)
        self.assertEqual(mirrored(x)[2],-1.)
        self.assertEqual(mirrored(x)[23:],x[23:])
        self.assertEqual(blend([r],[.2],0)[0]["p"],r["p"])
    @unittest.skipUnless(importlib.util.find_spec("sklearn"),"Optional ML dependency; dedicated workflow installs it")
    def test_symmetric_estimator(self):
        rows=[row(i) for i in range(200)]
        m=fit_model(rows,"logistic",.1)
        a=rows[:10];b=[{**r,"x":mirrored(r["x"])} for r in a]
        for p,q in zip(predict(m,a,"logistic"),predict(m,b,"logistic")):self.assertAlmostEqual(p+q,1.,places=12)
        self.assertTrue(all(0<p<1 for p in predict(m,a,"logistic")))
