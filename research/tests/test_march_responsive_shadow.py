import json,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from forecast.march_pregame import MarchPregame
from forecast.march_forward import report,validate_research
from forecast.march_responsive_shadow import LABEL,CONFIG_ID
from test_march_prospective import game,box

class ResponsiveShadowTests(unittest.TestCase):
    def inputs(self,changed=False,prior=True):
        now=datetime(2026,11,10,12,tzinfo=timezone.utc)
        stamp=now.isoformat()
        games=[game(i,f"2026-11-{i+1:02}") for i in range(5)]
        if changed:games[-1]["homeScore"]=120
        ratings=dict(mode="current",season=2027,retrievedAtUtc=stamp,regularSeasonGames=5,lastGameDate=games[-1]["date"],
                    teams=[dict(name="Alpha",teamId="a",espnSourceTeamId="1"),dict(name="Beta",teamId="b",espnSourceTeamId="2")])
        data=dict(season=2027,retrievedAtUtc=stamp,games=games)
        boxes=dict(season=2027,retrievedAtUtc=stamp,games=[box(g) for g in games])
        priors=dict(schemaVersion=1,season=2027,ratingRetrievedAtUtc=stamp,generatedAtUtc=stamp,
                    priors={"Alpha":{"espnTeamId":"1","rating":1550.},"Beta":{"espnTeamId":"2","rating":1460.}})
        return MarchPregame(ratings,data,boxes,priors if prior else None,[],now),stamp

    def test_frozen_pinned_and_venue(self):
        a,stamp=self.inputs()
        b,_=self.inputs(changed=True)
        day="2026-11-05"
        x=a.predict("Alpha","Beta",day,False,.62)
        y=b.predict("Alpha","Beta",day,False,.62)
        self.assertEqual(x,y)
        self.assertEqual(x["responsiveElo"]["configId"],CONFIG_ID)
        self.assertEqual(x["responsiveElo"]["trainedThroughDate"],"2026-11-04")
        self.assertEqual(x["probabilities"]["adaptive"],.62)
        neutral=a.predict("Alpha","Beta",day,True,.62)
        self.assertEqual(neutral["responsiveElo"]["venueAdjustment"],0)
        self.assertGreater(x["responsiveElo"]["homeWinProbability"],neutral["responsiveElo"]["homeWinProbability"])

    def test_missing_priors_abstain(self):
        a,_=self.inputs(prior=False)
        self.assertNotIn("responsiveElo",a.predict("Alpha","Beta","2026-11-05",False,.62))

    def test_tampered_probability_config_and_date_rejected(self):
        a,stamp=self.inputs();day="2026-11-05";x=a.predict("Alpha","Beta",day,False,.62)
        pred={"scheduledEasternDate":day,"homeWinProbability":.62,"neutralSite":False}
        snap={"ratingRetrievedAtUtc":stamp,"generatedAtUtc":stamp}
        for patch in ({"homeWinProbability":.1},{"configId":"wrong"},{"trainedThroughDate":day},{"venueAdjustment":0},{"homePrior":2000}):
            with self.assertRaises(ValueError):
                validate_research({**x,"responsiveElo":{**x["responsiveElo"],**patch}},pred,snap)

    def test_first_pick_only_and_paired_controls(self):
        a,stamp=self.inputs();day="2026-11-11";item=a.predict("Alpha","Beta",day,False,.62)
        base={"eventId":"1","scheduledStartUtc":"2026-11-11T20:00:00Z","scheduledEasternDate":day,"home":"Alpha","away":"Beta","homeWinProbability":.62,"neutralSite":False,"elo3HomeWinProbability":.55}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for folder in ("snapshots","settlements"):(root/folder).mkdir()
            first={**base,"marchResearch":item}
            later_only={**base,"eventId":"2"}
            for i,picks in enumerate(([first,later_only],[first,{**later_only,"marchResearch":item}])):
                snap={"snapshotId":str(i),"generatedAtUtc":f"2026-11-10T{12+i}:00:00Z","ratingRetrievedAtUtc":stamp,"predictions":picks}
                (root/"snapshots"/f"{i}.json").write_text(json.dumps(snap))
            results=[{"predictionKey":"0:"+eid,"eventId":eid,"home":"Alpha","away":"Beta","homeScore":80,"awayScore":70,"observedHome":1,"actualResultDate":day,"espnFinalVerified":True} for eid in ("1","2")]
            (root/"settlements"/"0.json").write_text(json.dumps({"generatedAtUtc":"2026-11-11T23:00:00Z","results":results}))
            out=report(root,datetime(2026,11,12,tzinfo=timezone.utc))
            c=next(x for x in out["comparisons"] if x["model"]==LABEL)
            self.assertEqual((c["firstPicks"],c["pairedGames"]),(1,1))
            ready=next(x for x in out["collectionReadiness"]["models"] if x["model"]==LABEL)
            self.assertEqual(ready["laterOnlyEvents"],1)
            self.assertEqual(ready["firstPickConfigs"],{CONFIG_ID:1})
            self.assertEqual(out["responsiveComparisons"][0]["pairedGames"],1)
            self.assertEqual(out["responsiveComparisons"][1]["pairedGames"],1)
            self.assertFalse(c["reviewEligible"])
