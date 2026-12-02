import unittest
from forecast.march_score_v2 import TunedScore,DEFAULT,config_id,make_receipt,validate_receipt,blend_probability,valid_config,VERSION

def game(i,h=80):
    return {"id":str(i),"home":"A","away":"B","homeScore":h,"awayScore":70}

def box(g):
    return {"homeBox":{"off":114.,"def":100.,"poss":70.},
            "awayBox":{"off":100.,"def":114.,"poss":70.}}

class TunedScoreTests(unittest.TestCase):
    def test_date_batch_order_independent(self):
        a,b=TunedScore(),TunedScore()
        for i in range(3):
            g=game(i)
            for model in (a,b):model.update_day([g],{g["id"]:box(g)})
        x,y=game(4,90),game(5,100);boxes={g["id"]:box(g) for g in (x,y)}
        a.update_day([x,y],boxes);b.update_day([y,x],boxes)
        self.assertEqual(a.predict("A","B",False),b.predict("A","B",False))

    def test_frozen_receipt_and_leakage(self):
        model=TunedScore()
        for i in range(3):
            g=game(i);model.update_day([g],{g["id"]:box(g)})
        config=(350.,.65,1.,.30);day="2026-12-02";stamp="2026-12-01T12:00:00Z"
        self.assertIsNone(make_receipt(model,config,"A","B",False,.6,day,day,stamp))
        item=make_receipt(model,config,"A","B",False,.6,day,"2026-12-01",stamp)
        march={"trainedThroughDate":"2026-12-01","probabilities":{"carryover":.6}}
        pred={"scheduledEasternDate":day};snap={"ratingRetrievedAtUtc":stamp}
        validate_receipt(item,march,pred,snap)
        with self.assertRaises(ValueError):
            validate_receipt({**item,"homeWinProbability":.1},march,pred,snap)
        with self.assertRaises(ValueError):
            validate_receipt(item,{**march,"probabilities":{"carryover":.7}},pred,snap)

    def test_config_gate(self):
        r={"schemaVersion":1,"status":"ready","modelVersion":VERSION,"selectionSeason":2025,"checkSeason":2026,
           "automaticPromotion":False,"selectedConfig":list(DEFAULT),"configId":config_id(DEFAULT),"prospectiveEligible":True}
        self.assertEqual(valid_config(r),DEFAULT)
        with self.assertRaises(ValueError):valid_config({**r,"prospectiveEligible":False})
        with self.assertRaises(ValueError):valid_config({**r,"selectionSeason":2026})
        self.assertAlmostEqual(blend_probability(.7,.5,.30),.64)
