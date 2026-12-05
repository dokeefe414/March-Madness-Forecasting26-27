import unittest,random
from forecast.core import Game
from forecast.season_backtest import schedule,simulate_day,historical_slots,evaluate_simulation
from forecast.game_aware_elo import GameAwareEloEngine
class SeasonBacktestTests(unittest.TestCase):
    def test_schedule_does_not_expose_scores_or_winner(self):
        a=Game(2025,40,1,2,80,70,"H")
        b=Game(2025,40,2,1,90,60,"A")
        self.assertEqual(schedule([a]),schedule([b]))
        self.assertEqual(schedule([a,Game(2025,116,3,4,80,70)]),schedule([a]))
    def test_frozen_strength_and_compact_parity(self):
        s={1:1500.,2:1500.,3:1500.};c=dict(s)
        rows=simulate_day([(40,1,2,True),(40,1,3,True)],s,c,random.Random(9),0.,1.)
        self.assertEqual(s,{1:1500.,2:1500.,3:1500.})
        model=GameAwareEloEngine(home_advantage=0).fit(rows,{})
        for t in c:self.assertAlmostEqual(c[t],model.states[t].rating,places=9)
    def test_historical_field_slots(self):
        aq=set(range(32));al=set(range(32,68));s=historical_slots(aq,al,{i:float(i) for i in range(68)})
        slots=[x for v in s.values() for x in v.values()]
        self.assertEqual(len(slots),64)
        self.assertEqual(sum(len(x)==2 for x in slots),4)
        self.assertEqual(len({t for x in slots for t in x}),68)

    def test_end_to_end_historical_scenario(self):
        from forecast.season_backtest import prepare
        ids=list(range(1,97))
        member={2025:{i:str((i-1)//3) for i in ids}}
        observed=[Game(2025,10,i,i+1,80,70,"N") for i in range(1,97,2)]
        future=[Game(2025,50,i+1,i,75,70,"N") for i in range(1,97,2)]
        truth={2025:{i:(i-1)//4+1 if i<=64 else 16 for i in range(1,69)}}
        m={"indices":[0],"mean":[0.],"sd":[1.],"weights":[0.,1.]}
        train={"selection":m,"seed":{**m,"weights":[8.,-2.]}}
        ctx=prepare(2025,{2025:observed+future},member,truth,{"early":train,"late":train})
        config=("test",18.,25.,1.)
        out=evaluate_simulation(ctx,config,16,42,1)
        self.assertEqual(out,evaluate_simulation(ctx,config,16,42,1))
        self.assertEqual(out["remainingGames"],48)
        self.assertEqual(out["seedEvaluated"],68)
        self.assertEqual(out["actualSelected"],68)
        self.assertTrue(0<=out["brier"]<=1)

    def test_2021_played_game_count_exception_only(self):
        from forecast.season_backtest import championship_label
        truth={i:1 for i in range(1,69)}
        games=[Game(2021,136,1,2,80,70) for _ in range(65)]+[Game(2021,154,3,4,85,70)]
        self.assertEqual(championship_label(2021,games,truth),3)
        with self.assertRaises(ValueError):championship_label(2022,games,truth)
