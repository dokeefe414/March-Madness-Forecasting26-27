import unittest
from datetime import datetime,timedelta,timezone
from forecast.state_space_review import evaluate,FRESH_START,ADAPTIVE,FIXED,BASE,fresh_eligible

class StateSpaceReviewTests(unittest.TestCase):
    def rows(self):
        out=[]
        for d in range(20):
            at=FRESH_START-timedelta(days=21-d)
            for i in range(10):
                y=i%2
                out.append({"id":f"{d}-{i}","date":at.date().isoformat(),"at":at,"settled":at+timedelta(hours=18),"listedHome":True,"neutral":False,
                            "home":f"H{i}","away":f"A{i}","y":y,"p":{BASE:.55 if y else .45,ADAPTIVE:.8 if y else .2,FIXED:.8 if y else .2}})
        return out
    def test_historical_pass_not_fresh(self):
        r=self.rows();d=evaluate(r,{ADAPTIVE:200},200,FRESH_START)
        self.assertTrue(d["historicalReview"]["allPassed"])
        self.assertEqual(d["historicalReview"]["adaptiveVsFixed"]["gain"],0)
        self.assertFalse(d["manualReviewEligible"])
        self.assertEqual(d["freshConfirmation"]["remainingDates"],20)
    def test_fresh_original_capture_not_settlement_date(self):
        r=self.rows()[0]
        self.assertFalse(fresh_eligible({**r,"date":"2026-12-10"}))
        self.assertTrue(fresh_eligible({**r,"at":FRESH_START,"date":"2026-12-08"}))
    def test_neutral_and_missing_excluded(self):
        r=self.rows()
        r.extend([{**r[0],"neutral":True},{"id":"x","date":"2026-12-09","at":FRESH_START,"neutral":False,"p":{BASE:.5},"y":1,"home":"X","away":"Y"}])
        d=evaluate(r,{},len(r),FRESH_START)
        self.assertEqual(d["historicalReview"]["comparison"]["games"],200)
        self.assertEqual(d["availability"]["neutralMatched"],1)
        self.assertEqual(d["availability"]["listedHomeVerified"],201)
    def test_fresh_confirmation_can_be_reviewable_without_promotion(self):
        r=self.rows()
        fresh=[{**x,"id":"fresh-"+x["id"],"at":x["at"]+timedelta(days=30),"settled":x["settled"]+timedelta(days=30),"date":(x["at"]+timedelta(days=30)).date().isoformat()} for x in r]
        # all dates of this new cohort must be beyond the lock
        fresh=[{**x,"at":x["at"]+timedelta(days=30),"settled":x["settled"]+timedelta(days=30),"date":(x["at"]+timedelta(days=30)).date().isoformat()} for x in fresh]
        d=evaluate(r+fresh,{},400,FRESH_START+timedelta(days=60))
        self.assertTrue(d["manualReviewEligible"])
        self.assertFalse(d["automaticPromotion"])
