import unittest
from forecast.championship_checklist import checklist
from forecast.championship_movement import transition,status,compare
def point(day,rank,limit,missing=False):
    r={"maxRank":limit,"minWinPct":.8,"minMargin":10.}
    c=checklist({"rank":rank,"winPct":.9,"margin":15.},r)
    teams={} if missing else {"A":{"rank":rank,"checks":{"historical":{**c,"metrics":{m["key"]:{"value":m["value"],"status":m["status"]} for m in c["checks"]}}}}}
    return {"date":day,"historicalRule":r,"developmentRule":r,"counts":{"historical":int(not missing and c["status"]=="matches")},"teams":teams}
class MovementTests(unittest.TestCase):
    def test_attribution(self):
        for a,b,c,d,cause in ((25,20,19,20,"metrics-sufficient"),(25,20,25,30,"thresholds-sufficient"),(30,20,25,25,"joint-change"),(25,20,19,30,"either-sufficient")):
            x=transition(point("2026-12-05",a,b),point("2026-12-06",c,d),"historical",{"A":"A"})
            self.assertEqual(x["entered"][0]["cause"],cause)
    def test_missing_not_exit(self):
        x=transition(point("2026-12-05",10,20),point("2026-12-06",10,20,True),"historical",{})
        self.assertEqual(len(x["exited"]),0);self.assertEqual(len(x["lostAssessment"]),1)
    def test_missing_values(self):
        self.assertEqual(status({"rank":1},{"maxRank":20,"minWinPct":.8}),"unassessed")
        a=point("2026-12-05",10,20)
        with self.assertRaises(ValueError):compare(a,a,{},"weekly")
