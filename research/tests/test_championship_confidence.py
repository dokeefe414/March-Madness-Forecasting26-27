import unittest
from forecast.championship_confidence import recent,ranked,fit,feature_rows,BASE
class ConfidenceTests(unittest.TestCase):
    def test_recent_boundary(self):
        g=[(i,1,2,80+i,70) for i in range(7)]+[(2,1,3,90,70)]
        a=recent(g)
        self.assertEqual(a[1]["games"],6)
        self.assertEqual(a[2]["games"],5)
    def test_rank_ties(self):
        a=ranked({1:{"values":[1.,0,0,0,0,0]},2:{"values":[1.,1,0,0,0,0]},3:{"values":[0.,1,0,0,0,0]}},BASE)
        self.assertEqual([a[i]["rank"] for i in (1,2,3)],[1,1,3])
    def test_no_holdout_tuning_or_exclusion(self):
        teams={i:{"rank":i,"winPct":.9,"margin":20-i} for i in range(1,21)}
        d=[{"season":y,"championId":1,"champion":"A","finalFour":{1,2,3,4},"teams":teams} for y in range(2003,2007)]
        h={**d[0],"season":2013}
        forms={y:{} for y in (2003,2004,2005,2006,2013)}
        x=fit(d,[h],forms);z=fit(d,[{**h,"championId":20,"finalFour":{17,18,19,20}}],forms)
        self.assertEqual(x["selectedWeights"],z["selectedWeights"])
        f=feature_rows(teams,d,{})
        self.assertEqual(len(f),20);self.assertTrue(all(t["boxFallback"] for t in f.values()))
        self.assertEqual(f[1]["values"][2],f[1]["values"][0])
