import unittest,random,math
from forecast.championship_path import exact,shuffle,summarize
from forecast.field_scenarios import REGIONS
class PathTests(unittest.TestCase):
    def fixture(self):
        regions={r:{s:(f"{r}{s}",) for s in range(1,17)} for r in REGIONS}
        strength={t:1500. for slots in regions.values() for s in slots.values() for t in s}
        return regions,strength
    def test_equal_strength_and_opening(self):
        r,s=self.fixture();a,b,trace=exact(r,s,detail=True)
        self.assertAlmostEqual(sum(a.values()),1);self.assertAlmostEqual(sum(b.values()),4)
        self.assertAlmostEqual(a["W1"],1/64);self.assertAlmostEqual(b["W1"],1/16)
        r["W1"[:1]][1]=("W1","extra");s["extra"]=1500
        a,b,t=exact(r,s,detail=True)
        self.assertAlmostEqual(a["extra"],1/128)
        self.assertAlmostEqual(math.prod(v["conditionalWin"] for v in t["extra"].values()),a["extra"])
        self.assertEqual(len(t["extra"]),7)
    def test_shuffle_keeps_seed_and_pairs(self):
        r,s=self.fixture();r["W"][1]=("W1","extra")
        q=shuffle(r,random.Random(5))
        for n in range(1,17):self.assertEqual(sorted(r[x][n] for x in REGIONS),sorted(q[x][n] for x in REGIONS))
    def test_quantiles(self):
        d=summarize(.2,[.1,.2,.3])
        self.assertAlmostEqual(d["drawAdvantage"],0);self.assertAlmostEqual(d["percentile"],.5)
