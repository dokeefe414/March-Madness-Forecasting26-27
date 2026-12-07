import unittest
from forecast.championship_milestones import crossing,stats
class MilestoneTests(unittest.TestCase):
    def test_crossing_and_loss(self):
        seq=[(i,2*i,0) for i in range(21)]
        seq += [(20+i,40,2*i) for i in range(1,26)]
        self.assertEqual(crossing(seq,(40,50)),"home")
        self.assertEqual(stats([{"home":1,"away":2,"h":40,"a":50,"milestone":"home"}],1)["lossesAfterHit"],1)
    def test_no_crossing_and_invalid(self):
        seq=[(2*i,2*i,2*i-2) for i in range(1,21)]
        seq=[(0,0,0)]+[v for i in range(1,21) for v in [(2*i-1,2*i,2*i-2),(2*i,2*i,2*i)]]
        self.assertIsNone(crossing(seq,(40,40)))
        with self.assertRaises(ValueError):crossing([(1,40,0)],(40,0))
        with self.assertRaises(ValueError):crossing([(1,2,0)],(4,0))
