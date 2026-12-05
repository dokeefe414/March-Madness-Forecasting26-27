import unittest,random
from datetime import date,datetime,timezone,timedelta
from forecast.season_schedule import normalize,windows
from forecast.remaining_season import update_day,game_margin,run,setup
from forecast.selection_backtest import features,features_from_power
from forecast.game_aware_elo import GameAwareEloEngine
from forecast.core import Game
from forecast.learned_field import YEARS
from test_field_scenarios import fixture

class RemainingSeasonTests(unittest.TestCase):
    def test_schedule_rejects_unlinked_postseason_and_conflicts(self):
        r,g,p=fixture()
        for i,t in enumerate(r["teams"]):t["espnSourceTeamId"]=str(i+100)
        start=date(2026,12,6);end=date(2026,12,8)
        now=datetime(2026,12,5,tzinfo=timezone.utc)
        def event(eid,h,a,season=2):
            return {"id":eid,"date":"2026-12-07T20:00:00Z","season":{"type":season},
              "status":{"type":{"name":"STATUS_SCHEDULED","completed":False}},
              "competitions":[{"neutralSite":False,"competitors":[{"homeAway":"home","team":{"id":str(h)}},{"homeAway":"away","team":{"id":str(a)}}]}]}
        board={"events":[event("ok",100,101),event("bad",100,999),event("post",100,102,3),
            event("conflict",102,103),event("conflict",104,105),event("same1",106,107),event("same2",107,106)]}
        out=normalize(r,[(start,end,board,"digest")],start,end,now)
        self.assertEqual([x["eventId"] for x in out["fixtures"]],["ok"])
        self.assertEqual(out["status"],"insufficient-coverage")
        self.assertEqual(out["rejections"]["ambiguousSameDatePair"],2)
        self.assertEqual(list(windows(start,end)),[(start,end)])
    def test_frozen_day_and_compact_feature_parity(self):
        base={1:1500.,2:1500.,3:1500.}
        s=dict(base);c=dict(base)
        rows=update_day([(40,1,2,True,"a"),(40,1,3,True,"b")],s,c,random.Random(9))
        self.assertAlmostEqual(sum(s.values()),4500)
        model=GameAwareEloEngine(home_advantage=0).fit(rows,{})
        for i in c:self.assertAlmostEqual(c[i],model.states[i].rating)
        member={1:"a",2:"a",3:"b"}
        a,b=features(rows,member,40),features_from_power(rows,member,c)
        self.assertEqual([r["id"] for r in a],[r["id"] for r in b])
        for x,y in zip(a,b):
            self.assertAlmostEqual(x["power"],y["power"],places=9)
            self.assertEqual(x["games"],y["games"])
            for u,v in zip(x["x"],y["x"]):self.assertAlmostEqual(u,v,places=9)
        self.assertGreater(game_margin(400,.5),0)
        self.assertLess(game_margin(-400,.5),0)
    def test_full_synthetic_remaining_season(self):
        r,g,p=fixture()
        ids=[t["teamId"] for t in r["teams"]]
        first=date(2026,12,6)
        rows=[{"eventId":str(i),"date":first.isoformat(),"homeId":ids[i],"awayId":ids[i+1],"neutral":False} for i in range(0,len(ids),2)]
        schedule={"modelVersion":"remaining-schedule-v1","season":2027,"status":"ready","retrievedAtUtc":r["retrievedAtUtc"],
            "lastGameDate":r["lastGameDate"],"candidateCount":len(ids),"fractionMeetingMinimum":1.,"dateCoverage":1.,
            "minimumFixturesPerTeam":1,"fixtureCount":len(rows),"fixtures":rows,"firstDate":first.isoformat(),
            "lastDate":"2027-03-13","generatedAtUtc":r["retrievedAtUtc"]}
        learned={"modelVersion":"learned-field-transfer-v1","retrievedAtUtc":r["retrievedAtUtc"],"lastGameDate":r["lastGameDate"],
            "automaticPromotion":False,"teams":[{"teamId":t,"scenarioField":76/len(ids),"scenarioTitle":1/len(ids)} for t in ids]}
        model={"indices":[0],"mean":[0.],"sd":[1.],"weights":[0.,1.]}
        tr={"cutoffDay":132,"researchGate":True,"trainingSeasons":list(YEARS),"selection":model,"seed":{**model,"weights":[8.,-2.]},
            "seedResiduals":[-2.,0.,2.],"powerOnly":{},"learned":{},"positiveSeasons":6,"source":{}}
        out=run(r,g,p,schedule,learned,tr,100,12)
        self.assertEqual(out,run(r,g,p,schedule,learned,tr,100,12))
        for key,total in (("field",76),("aq",32),("atLarge",44),("title",1),("final4",4),("expectedRemainingWins",len(rows))):
            self.assertAlmostEqual(sum(t[key] for t in out["teams"]),total)
        for t in out["teams"]:
            self.assertLessEqual(t["expectedRemainingWins"],t["scheduledGames"])
        with self.assertRaises(ValueError):
            setup(r,g,p,{**schedule,"fixtures":rows+[rows[0]],"fixtureCount":len(rows)+1})

    def test_range_failure_uses_bounded_single_dates(self):
        from forecast.season_schedule import build
        r,_,_=fixture()
        for i,t in enumerate(r["teams"]):t["espnSourceTeamId"]=str(i+100)
        r["lastGameDate"]="2027-03-10"
        now=datetime(2027,3,10,20,tzinfo=timezone.utc)
        calls=[]
        def failed(a,b):raise OSError("range unsupported")
        def daily(d):
            calls.append(d)
            return {"events":[]},"digest"
        out=build(r,now,failed,daily)
        self.assertEqual(len(calls),3)
        self.assertEqual(out["retrievedDays"],3)
        self.assertEqual(out["retrievalAudit"]["dailyRetrieved"],3)
        self.assertEqual(out["status"],"insufficient-coverage")
