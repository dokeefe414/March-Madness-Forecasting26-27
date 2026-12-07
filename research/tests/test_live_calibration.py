import unittest
from datetime import datetime,timedelta,timezone
from forecast.live_calibration import choose,receipt,validate,transform
from forecast.calibration_audit import segments

class CalibrationTests(unittest.TestCase):
    def rows(self):
        base=datetime(2026,11,1,tzinfo=timezone.utc)
        out=[]
        for d in range(15):
            at=base+timedelta(days=d,hours=10)
            for i in range(40):
                p=.9 if i<20 else .1
                y=int(i%20<14) if i<20 else int(i%20<6)
                out.append({"id":f"{d}-{i}","date":at.date().isoformat(),"at":at,"settled":at+timedelta(hours=6),"neutral":True,"y":y,"p":{"Production":p}})
        return out
    def test_asof_gate_and_future_invariance(self):
        rows=self.rows();at=datetime(2026,11,16,12,tzinfo=timezone.utc);day="2026-11-16"
        a=choose(rows,day,at)
        self.assertEqual(a["status"],"adjusted")
        self.assertGreater(a["temperature"],1.)
        fake={**rows[0],"id":"future","settled":at}
        self.assertEqual(a,choose(rows+[fake],day,at))
        self.assertIsNone(choose(rows, "2026-11-05",at))
    def test_receipt_arithmetic_and_chronology(self):
        at=datetime(2026,11,16,12,tzinfo=timezone.utc);day="2026-11-16";source=at.isoformat()
        a=choose(self.rows(),day,at);r=receipt(a,.8,True,day,source)
        pred={"scheduledEasternDate":day,"homeWinProbability":.8,"neutralSite":True}
        snap={"ratingRetrievedAtUtc":source,"generatedAtUtc":source}
        validate(r,pred,snap)
        for patch in ({"homeWinProbability":.2},{"checkThrough":day},{"lastSettlementAtUtc":source},{"temperature":2}):
            with self.assertRaises(ValueError):validate({**r,**patch},pred,snap)
    def test_neutral_symmetry_and_segments(self):
        self.assertAlmostEqual(transform(.8,True,1.2,.2)+transform(.2,True,1.2,.2),1.)
        self.assertGreater(transform(.5,False,1.,.2),.5)
        self.assertEqual(sum(x["games"] for x in segments(self.rows()) if x["segment"].startswith("confidence ")),600)
