import unittest
from forecast.championship_tiers import ranked,choose_cuts,summarize,tier,fit,WEIGHTS
class TierTests(unittest.TestCase):
    def test_tie_and_missing(self):
        t={"rank":1,"winPct":.9,"margin":20}
        a=ranked({1:t,2:t,3:{**t,"rank":3}},WEIGHTS[0],False)
        self.assertEqual([a[i]["rank"] for i in (1,2,3)],[1,1,3])
        self.assertEqual(ranked({1:t},WEIGHTS[0],True),{})
        self.assertEqual(tier(None,[5,10,20]),"unassessed")
    def test_cutoffs_and_denominators(self):
        s=[{"season":2003,"championId":1,"finalFour":{1,2,3,4},"ranks":{i:{"rank":i} for i in (1,2,3)},"teamCount":10}]
        c,t=choose_cuts(s);self.assertEqual(c,sorted(set(c)))
        d=summarize(s,c)
        self.assertEqual(sum(x["titles"] for x in d["tiers"].values()),1)
        self.assertEqual(d["tiers"]["unassessed"]["finalFour"],1)
        self.assertEqual(sum(x["teamSeasons"] for x in d["tiers"].values()),10)
    def test_holdout_does_not_select(self):
        teams={i:{"rank":i,"winPct":.9,"margin":10.} for i in range(1,21)}
        a={"season":2003,"championId":1,"finalFour":{1,2,3,4},"teams":teams}
        b={**a,"season":2013}
        c={**b,"championId":20,"finalFour":{17,18,19,20}}
        x,_=fit([a],[b],teams,False);y,_=fit([a],[c],teams,False)
        self.assertEqual(x["weights"],y["weights"]);self.assertEqual(x["boundaries"],y["boundaries"])
