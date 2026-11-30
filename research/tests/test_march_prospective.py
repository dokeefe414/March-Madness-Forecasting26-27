import json,tempfile,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from forecast.march_identity import directory_map,crosswalk_map,historical_records
from forecast.march_pregame import ScoreDistribution,MarchPregame
from forecast.march_forward import read_first,report,learned_ensemble,validate_research,VERSION,MODELS

def game(i,day,h=80,a=70):
    return dict(id=str(i),date=day,home="Alpha",away="Beta",homeScore=h,awayScore=a)

def box(g):
    b=dict(off=114.,defence=100.,poss=70.)
    f=dict(fga=60,fgm=25,fg3m=5,fta=20,tov=10,orb=10,drb=20)
    return dict(id=g["id"],date=g["date"],home=g["home"],away=g["away"],
                homeBox={"off":114.,"def":100.,"poss":70.,"factors":f},
                awayBox={"off":100.,"def":114.,"poss":70.,"factors":f})

class MarchProspectiveTests(unittest.TestCase):
    def test_crosswalk_uses_season_and_rejects_ambiguities(self):
        directory="team,id,season\nAlpha,11,2026\nBeta,12,2026\nWrong,13,2025\n"
        self.assertEqual(directory_map(directory,2026),{"alpha":"11","beta":"12"})
        cross="season,ncaa_team_id,espn_team_id,match_method\n2025,11,999,exact\n2026,11,101,exact\n2026,12,102,exact\n2026,12,103,exact\n2026,13,104,unmatched\n"
        self.assertEqual(crosswalk_map(cross,2026)[0],{"11":"101"})

    def test_score_prediction_is_frozen_before_day(self):
        models=[ScoreDistribution(),ScoreDistribution()]
        for i in range(3):
            g=game(i,f"2026-11-0{i+1}")
            for m in models:m.update_day([g],{g["id"]:box(g)})
        self.assertEqual(models[0].predict("Alpha","Beta",False),models[1].predict("Alpha","Beta",False))
        g=game(4,"2026-11-04");changed={**g,"homeScore":110}
        for m,rec in zip(models,[g,changed]):m.update_day([rec],{g["id"]:box(g)})
        self.assertNotEqual(models[0].predict("Alpha","Beta",False)["marginSigma"],models[1].predict("Alpha","Beta",False)["marginSigma"])

    def test_real_shadow_has_separate_factor_and_score_outputs(self):
        now=datetime(2026,11,10,12,tzinfo=timezone.utc);stamp=now.isoformat()
        games=[game(i,f"2026-11-{i+1:02}") for i in range(5)]
        ratings=dict(mode="current",season=2027,retrievedAtUtc=stamp,regularSeasonGames=len(games),
                     lastGameDate=games[-1]["date"],teams=[dict(name="Alpha",teamId="a",espnSourceTeamId="1"),
                                                          dict(name="Beta",teamId="b",espnSourceTeamId="2")])
        data=dict(season=2027,retrievedAtUtc=stamp,games=games)
        boxes=dict(season=2027,retrievedAtUtc=stamp,games=[box(g) for g in games])
        model=MarchPregame(ratings,data,boxes,None,[],now)
        pred=model.predict("Alpha","Beta","2026-11-04",False,.62)
        self.assertEqual(pred["sourceGames"],3)
        self.assertEqual(pred["fourFactorGames"],3)
        self.assertEqual(pred["trainedThroughDate"],"2026-11-03")
        self.assertEqual(pred["probabilities"]["adaptive"],.62)
        self.assertIn("score",pred["probabilities"])
        self.assertNotIn("carryover",pred["probabilities"])
        with self.assertRaises(ValueError):
            validate_research({**pred,"trainedThroughDate":"2026-11-04"},
                 {"scheduledEasternDate":"2026-11-04","homeWinProbability":.62},
                 {"ratingRetrievedAtUtc":stamp,"generatedAtUtc":stamp})

    def test_delayed_settlements_never_fit_ensemble(self):
        now=datetime(2026,12,20,tzinfo=timezone.utc)
        history=[{"date":(now-timedelta(days=15-i//10)).date().isoformat(),"settled":now+timedelta(days=1),
                  "neutral":False,"y":1,"p":{"Production":.6,MODELS["factors"]:.9}} for i in range(130)]
        p,meta=learned_ensemble(history,"2026-12-20",now,.6,{"factors":.9},False)
        self.assertEqual(p,.6);self.assertEqual(meta["trainingGames"],0)
        earlier=[{**r,"settled":now-timedelta(hours=1)} for r in history]
        p,meta=learned_ensemble(earlier,"2026-12-20",now,.6,{"factors":.9},False)
        self.assertGreater(p,.6);self.assertGreaterEqual(meta["weights"]["production"],.6)

    def test_later_only_candidates_never_backfill(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for folder in ("snapshots","settlements"):(root/folder).mkdir()
            now=datetime(2026,11,10,tzinfo=timezone.utc)
            base={"eventId":"1","scheduledStartUtc":"2026-11-09T20:00:00Z","scheduledEasternDate":"2026-11-09",
                  "home":"Alpha","away":"Beta","homeWinProbability":.6}
            for i,t in enumerate(("2026-11-09T12:00:00Z","2026-11-09T13:00:00Z")):
                p=dict(base)
                if i:p["elo3HomeWinProbability"]=.8
                snap={"snapshotId":str(i),"generatedAtUtc":t,"ratingRetrievedAtUtc":"2026-11-09T10:00:00Z","predictions":[p]}
                (root/"snapshots"/f"{i}.json").write_text(json.dumps(snap))
            row={"predictionKey":"0:1","eventId":"1","home":"Alpha","away":"Beta","homeScore":80,"awayScore":70,
                 "observedHome":1,"actualResultDate":"2026-11-09","espnFinalVerified":True}
            (root/"settlements"/"0.json").write_text(json.dumps({"generatedAtUtc":"2026-11-09T23:00:00Z","results":[row]}))
            rows,coverage,n=read_first(root,now)
            self.assertEqual(n,1);self.assertEqual(len(rows),1)
            self.assertNotIn("Elo 3.0 original shadow",coverage)
            self.assertEqual(report(root,now)["fourFactorAblation"]["games"],0)
