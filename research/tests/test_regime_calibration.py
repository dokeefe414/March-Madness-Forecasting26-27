import unittest
from datetime import datetime,timedelta,timezone
from forecast.regime_calibration import transform,choose,grid,BASE,IDENTITY,replay,V1,V2
class RegimeTests(unittest.TestCase):
    def test_monotonic_neutral_symmetry(self):
        for c in ((1.5,1.8,.15,.15,14),(.8,1.25,-.3,-.15,0),IDENTITY):
            for neutral in (True,False):
                values=[transform(i/100,neutral,c) for i in range(1,100)]
                self.assertEqual(values,sorted(values))
            self.assertAlmostEqual(transform(.2,True,c)+transform(.8,True,c),1.)
        self.assertAlmostEqual(transform(.65,True,IDENTITY),.65)
    def test_chronology_and_fallback(self):
        start=datetime(2026,11,1,tzinfo=timezone.utc);rows=[]
        for d in range(12):
            t=start+timedelta(days=d)
            for i in range(30):
                rows.append({"id":f"{d}-{i}","date":t.date().isoformat(),"scheduledDay":t.date().isoformat(),"at":t,"settled":t+timedelta(hours=4),"neutral":False,"p":{BASE:.6},"y":int(i<22)})
        at=start+timedelta(days=12);day=at.date().isoformat()
        a=choose(rows,day,at)
        self.assertIsNotNone(a)
        self.assertLess(a["checkThrough"],day)
        self.assertLess(a["fitThrough"],a["checkFrom"])
        future={**rows[-1],"id":"future","date":day,"at":at,"settled":at+timedelta(hours=3),"y":0}
        self.assertEqual(a,choose(rows+[future],day,at))
        self.assertIsNone(choose(rows[:90],day,at))
        for r in replay(rows):
            if not r["calibration"]["adjusted"]:self.assertEqual(r["p"][V1],r["p"][V2])
