import unittest
from forecast.core import Game
from forecast.residual_graph import solve,predictions,weight,replay_rows,MAX_BIAS

class ResidualGraphTests(unittest.TestCase):
    def test_graph_and_orientation(self):
        history=[(i,1,2,.5,1) for i in range(1,8)]+[(i,2,3,.5,1) for i in range(1,8)]
        a,b=solve(history,9,2.,None)
        self.assertGreater(b[1],b[2]);self.assertGreater(b[2],b[3])
        self.assertTrue(all(abs(v)<=MAX_BIAS for v in b.values()))
        self.assertAlmostEqual(predictions(.3,1,3,b)+predictions(.7,3,1,b),1.)
        _,rev=solve([(d,a,h,1-p,1-y) for d,h,a,p,y in history],9,2.,None)
        for t in b:self.assertAlmostEqual(b[t],rev[t],places=10)
    def test_strict_date_and_decay(self):
        with self.assertRaises(ValueError):solve([(7,1,2,.5,1)],7,2.,28.)
        self.assertEqual(weight(28,28),.5)
        self.assertEqual(solve([],1,2.,28.),({},{}))
    def test_causal_replay_and_cold_start(self):
        games=[Game(2025,i,1,2,80,70,"N",str(i)) for i in range(1,6)]
        rows=replay_rows(games,{}, {})
        changed=games[:-1]+[Game(2025,5,2,1,90,60,"N","5")]
        other=replay_rows(changed,{}, {})
        for i in range(4):self.assertEqual(rows[i],other[i])
        self.assertEqual(rows[-1]["graph"],other[-1]["graph"])
        for row in rows[:3]:
            self.assertTrue(all(p==row["p"] for p in row["graph"].values()))
