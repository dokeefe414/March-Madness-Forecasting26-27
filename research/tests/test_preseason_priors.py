import unittest
from forecast.core import Game
from forecast.preseason_priors import initial_state,replay_year,PriorFilter,BASE_CONFIG
from forecast.matchup_context import season_rows
from forecast.matchup_context_shadow import correction

class PreseasonPriorTests(unittest.TestCase):
    def fixture(self):
        h={2024:{1:{"rating":1800,"games":30},2:{"rating":1400,"games":20}},2023:{1:{"rating":1300,"games":30}},2022:{1:{"rating":1700,"games":25}},2025:{1:{"rating":2000,"games":30}}}
        games=[Game(2025,i,1,2,80,70,"N",str(i)) for i in range(1,7)]
        return h,games
    def test_baseline_and_no_future(self):
        h,g=self.fixture()
        self.assertEqual(initial_state(h,2025,1,BASE_CONFIG),(1588.,150.,True))
        self.assertEqual(initial_state(h,2025,3,(3,1.15,320.,True)),(1500.,150.,False))
        c=(3,.85,320.,True)
        self.assertEqual(initial_state(h,2025,1,c),initial_state({k:v for k,v in h.items() if k<2025},2025,1,c))
        self.assertLess(initial_state(h,2025,1,c)[0],initial_state(h,2025,1,(1,.85,320.,False))[0])
    def test_baseline_exact_and_day_frozen(self):
        h,g=self.fixture()
        a=replay_year(g,{},h,2025,BASE_CONFIG)
        b=season_rows(g,{}, {t:x["rating"] for t,x in h[2024].items()},True)
        self.assertEqual([r["p"] for r in a],[correction(r["p"],r["x"],True)[-1] for r in b])
        cfg=(3,.85,320.,True)
        a=replay_year(g,{},h,2025,cfg)
        changed=g[:-1]+[Game(2025,6,2,1,90,60,"N","6")]
        b=replay_year(changed,{},h,2025,cfg)
        self.assertEqual(a[:-1],b[:-1])
        self.assertEqual(a[-1]["p"],b[-1]["p"])
        self.assertEqual(a[-1]["homeGames"],5)
    def test_missing_last_year(self):
        h,_=self.fixture();h[2024].pop(1)
        self.assertEqual(initial_state(h,2025,1,(3,.85,320.,True)),(1500.,150.,False))
