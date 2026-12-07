import unittest
from forecast.march_forward import context_comparison,CONTEXT_LABEL,CONTEXT_CONTROL

class ContextReviewTests(unittest.TestCase):
    def test_empty_not_eligible(self):
        self.assertFalse(context_comparison([])["incrementalReviewEligible"])
    def test_control_required(self):
        rows=[{"date":"2026-12-07","p":{CONTEXT_LABEL:.9},"y":1,"neutral":False}]
        self.assertEqual(context_comparison(rows)["pairedGames"],0)
    def test_paired_gate_and_segments(self):
        rows=[{"date":f"2026-12-{i//8+1:02d}","p":{CONTEXT_LABEL:.85,CONTEXT_CONTROL:.6},"y":1,"neutral":i%2==0} for i in range(160)]
        result=context_comparison(rows)
        self.assertEqual(result["pairedGames"],160)
        self.assertEqual(result["pairedDates"],20)
        self.assertTrue(result["incrementalReviewEligible"])
        self.assertEqual(result["segments"]["neutral"]["pairedGames"],80)
        self.assertEqual(result["segments"]["closeControl"]["pairedGames"],160)
        self.assertFalse(context_comparison([{**r,"p":{CONTEXT_LABEL:.6,CONTEXT_CONTROL:.85}} for r in rows])["incrementalReviewEligible"])
