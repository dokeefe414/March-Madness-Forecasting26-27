import unittest
from forecast.season_selection_diagnostics import blend,paired_buckets,evaluate
from forecast.season_backtest import prepare
from forecast.core import Game

class DiagnosticTests(unittest.TestCase):
    def test_blend_mass_endpoints(self):
        a=[.68]*100;b=[.8]*50+[.56]*50
        self.assertEqual(blend(a,b,0),a)
        self.assertEqual(blend(a,b,1),b)
        self.assertAlmostEqual(sum(blend(a,b,.25)),68)
        with self.assertRaises(ValueError):blend(a,b,2)
    def test_bucket_mass(self):
        rows=[{"y":0},{"y":1}];out=paired_buckets(rows,[.2,.8],{"early":[.2,.8]})
        self.assertEqual(sum(r["teams"] for r in out),2)
        self.assertEqual(sum(r["actualSelected"] for r in out),1)
    def test_oracle_actual_scores_do_not_change_forecast(self):
        ids=list(range(1,97))
        member={2025:{i:str((i-1)//3) for i in ids}}
        observed=[Game(2025,10,i,i+1,80,70,"N") for i in range(1,97,2)]
        future=[Game(2025,50,i+1,i,75,70,"N") for i in range(1,97,2)]
        alternative=[Game(2025,50,i,i+1,95,70,"N") for i in range(1,97,2)]
        truth={2025:{i:8 for i in range(1,69)}}
        m={"indices":[0],"mean":[0.],"sd":[1.],"weights":[0.,1.]}
        tr={"selection":m,"seed":{**m,"weights":[8.,-2.]}}
        ctx=prepare(2025,{2025:observed+future},member,truth,{"early":tr,"late":tr})
        a=evaluate(ctx,observed+future,16,7)
        b=evaluate(ctx,observed+alternative,16,7)
        for key in ("early","simulatedResume","meanLogit","bidProxy"):
            self.assertEqual(a["models"][key],b["models"][key])
        self.assertEqual(a["blends"],b["blends"])
        self.assertNotEqual(a["models"]["oracleActualResume"],b["models"]["oracleActualResume"])
