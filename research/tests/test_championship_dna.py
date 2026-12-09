import unittest
from forecast.championship_dna import distance,rank_scores,library,fit,neighbors
class DNATests(unittest.TestCase):
    def test_distance_and_ties(self):
        self.assertEqual(distance([.1,.9,20],[.1,.9,20],[1,1,1]),0)
        self.assertGreater(distance([.2,.9,20],[.1,.9,20],[1,1,1]),0)
        self.assertEqual([rank_scores({1:1,2:1,3:2})[i]["rank"] for i in (1,2,3)],[1,1,3])
    def test_holdout_selection_independent(self):
        teams={i:{"rank":i,"winPct":.9,"margin":20-i} for i in range(1,12)}
        d=[{"season":y,"championId":1,"champion":"A","finalFour":{1,2,3,4},"teams":teams} for y in (2003,2004,2005,2006)]
        h={**d[0],"season":2013}
        x=fit(d,[h],False);y=fit(d,[{**h,"championId":11,"finalFour":{8,9,10,11}}],False)
        self.assertEqual(x["selected"],y["selected"])
        self.assertEqual(x["developmentReferenceCount"],4)
        self.assertEqual(library(d,True),[])
        self.assertTrue(all(r["season"]<2013 for r in library(d,False)))
