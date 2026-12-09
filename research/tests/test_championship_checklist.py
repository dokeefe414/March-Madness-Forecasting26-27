import unittest
from forecast.championship_checklist import checklist,add_checklists,prefix_inputs,compact

class ChecklistTests(unittest.TestCase):
    def test_boundaries_unknown_and_inactive(self):
        t={"rank":39,"winPct":.8,"margin":13.666666666666666}
        r={"maxRank":39,"minWinPct":.8,"minMargin":13.666666666666666}
        c=checklist(t,r)
        self.assertEqual((c["status"],c["passed"],c["total"]),("matches",3,3))
        e={"adjOffenseRank":31,"adjDefenseRank":72,"adjNetRank":33,"scheduleNetRank":314}
        a=checklist(t,r,e)
        self.assertEqual((a["status"],a["unassessed"],a["total"]),("unassessed",4,7))
        t["efficiency"]={**e,"adjDefenseRank":73}
        a=checklist(t,r,e)
        self.assertEqual((a["status"],a["passed"],a["failed"]),("outside",6,1))
        self.assertEqual(a["checks"][4]["gap"],-1)
        self.assertEqual(checklist(t,{**r,"minMargin":None})["total"],2)
    def test_prefix_does_not_mutate(self):
        r={"lastGameDate":"2026-12-06","regularSeasonGames":2,"retrievedAtUtc":"x"}
        s={"games":[{"id":"a","date":"2026-12-05"},{"id":"b","date":"2026-12-06"}]}
        b={"acceptedScoreGames":2,"games":[{"id":"a","date":"2026-12-05"},{"id":"b","date":"2026-12-06"}]}
        rr,ss,bb=prefix_inputs(r,s,b,"2026-12-05")
        self.assertEqual(rr["regularSeasonGames"],1)
        self.assertEqual(rr["lastGameDate"],"2026-12-05")
        self.assertEqual([g["id"] for g in ss["games"]],["a"])
        self.assertEqual([g["id"] for g in bb["games"]],["a"])
        self.assertEqual(len(s["games"]),2)
    def test_compact_and_add(self):
        t={"teamId":"A","rank":1,"games":4,"wins":4,"losses":0,"winPct":1.,"margin":20.}
        r={"maxRank":39,"minWinPct":.8,"minMargin":13.}
        add_checklists([t],r,r,None)
        report={"stage":{"asOf":"2026-12-06","elapsedDays":35,"eligibleTeams":1},"historicalRule":r,"developmentRule":r,"teams":[t]}
        c=compact(report)
        self.assertEqual(c["counts"]["historical"],1)
        self.assertIsNone(c["counts"]["advancedHistorical"])
        self.assertEqual(c["teams"]["A"]["checks"]["historical"]["metrics"]["rank"]["value"],1)
