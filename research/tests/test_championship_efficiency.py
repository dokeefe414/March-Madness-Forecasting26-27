import unittest
from forecast.core import Game
from forecast.championship_efficiency import adjusted_profiles,eff_pass,native_possessions
from forecast.championship_contenders import profile,champion
class EfficiencyTests(unittest.TestCase):
    def test_sign_and_missing(self):
        g=[Game(2025,i,1,2,90,60,"N",str(i)) for i in range(5)]
        pairs={x.contest_id:{"winner":{"poss":70},"loser":{"poss":70}} for x in g}
        a=adjusted_profiles(g,pairs,profile(g))
        self.assertGreater(a[1]["adjNet"],a[2]["adjNet"])
        self.assertLess(a[1]["adjDefense"],a[2]["adjDefense"])
        self.assertEqual(adjusted_profiles(g,{},profile(g)),{})
        self.assertIsNone(eff_pass({},(10,10,10,10)))
        self.assertAlmostEqual(native_possessions({"factors":{"fga":60,"orb":10,"tov":12,"fta":20}}),71.5)
    def test_2021_no_contest_count(self):
        g=[Game(2021,140+i//8,1,2,80,60,"N",str(i)) for i in range(65)]+[Game(2021,154,3,4,80,70,"N","final")]
        self.assertEqual(champion(g),3)
        with self.assertRaises(ValueError):champion(g[:-1])
