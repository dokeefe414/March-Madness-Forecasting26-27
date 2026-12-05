import unittest,copy
from forecast.field_scenarios import build,prepare,bracket_slots,select,play_bracket
import random
def fixture():
    stamp="2026-12-05T10:00:00Z";day="2026-12-04"
    teams=[];power=[];games=[]
    for c in range(32):
        for j in range(3):
            t=str(c*3+j)
            teams.append(dict(teamId=t,name="Team "+t,conference="Shared label" if c<2 else str(c),divisionConferenceGroupId=str(c),divisionIConfirmed=True,conferenceVerified=True,wins=1,losses=1))
            power.append(dict(teamId=t,name="Team "+t,rating=1500+(c*3+j)%40))
        games.append(dict(id=str(c),date=day,home="Team "+str(c*3),away="Team "+str(c*3+1),homeScore=80,awayScore=70))
    return (dict(season=2027,mode="current",retrievedAtUtc=stamp,lastGameDate=day,regularSeasonGames=len(games),teams=teams),
            dict(season=2027,retrievedAtUtc=stamp,games=games),
            dict(season=2027,retrievedAtUtc=stamp,lastGameDate=day,modelVersion="elo3-responsive-v1",historicalResearchEligible=True,automaticPromotion=False,selectedConfig=[24,.5,72,.55],teams=power))
class ScenarioTests(unittest.TestCase):
    def test_mass_and_determinism(self):
        a=build(*fixture(),runs=100,seed=7)
        self.assertEqual(a,build(*fixture(),runs=100,seed=7))
        rows=a["teams"]
        for k,n in (("fieldProbability",76),("aqProbability",32),("atLargeProbability",44),("openingProbability",24),("championProbability",1),("final4Probability",4)):
            self.assertAlmostEqual(sum(t[k] for t in rows),n)
        for t in rows:
            self.assertAlmostEqual(t["fieldProbability"],t["aqProbability"]+t["atLargeProbability"])
            self.assertLessEqual(t["championProbability"],t["final4Probability"])
            self.assertLessEqual(t["final4Probability"],t["fieldProbability"])
            self.assertEqual(sum(t["seedCounts"]),t["selectionCount"])
        for group in set(t["conferenceGroupId"] for t in rows):
            self.assertAlmostEqual(sum(t["aqProbability"] for t in rows if t["conferenceGroupId"]==group),1)
        slots=a["illustrativeField"];self.assertEqual(len(slots),64)
        pairs=[s for s in slots if len(s["teams"])==2]
        self.assertEqual(len(pairs),12)
        for cat in ("AQ scenario","At-large scenario"):
            self.assertEqual(sum(all(t["category"]==cat for t in s["teams"]) for s in pairs),6)
        self.assertEqual(len({t["teamId"] for s in slots for t in s["teams"]}),76)
    def test_reject_missing_coverage_stale_and_duplicate_scores(self):
        for change in ("group","stale","gate","score"):
            r,g,p=fixture()
            if change=="group":
                for t in r["teams"][:3]:t["divisionIConfirmed"]=False
            if change=="stale":p["retrievedAtUtc"]="wrong"
            if change=="gate":p["historicalResearchEligible"]=False
            if change=="score":g["games"][0]["id"]=g["games"][1]["id"]
            with self.assertRaises(ValueError):build(r,g,p,100)
    def test_resume_rewards_quality_and_excludes_unverified_opponents(self):
        r,g,p=fixture();p["teams"][1]["rating"]=1800
        teams,_,_=prepare(r,g,p)
        self.assertGreater(teams["0"]["resumeWinsAboveReference"],teams["3"]["resumeWinsAboveReference"])
        r["teams"][1]["divisionIConfirmed"]=False
        teams,_,_=prepare(r,g,p)
        self.assertEqual(teams["0"]["diGames"],0)
