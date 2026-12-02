import json,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from forecast.march_readiness import readiness
from forecast.march_forward import stamp,MODELS

class CollectionTests(unittest.TestCase):
    def test_first_later_only_pending_and_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"snapshots").mkdir()
            def pred(eid,start,day,with_model):
                return {"eventId":eid,"scheduledStartUtc":start,"scheduledEasternDate":day,
                        "marchResearch":{"probabilities":{"factors":.7}} if with_model else None}
            one=[pred("old","2026-12-01T21:00:00Z","2026-12-01",False),
                 pred("final","2026-12-01T21:00:00Z","2026-12-01",True),
                 pred("delay","2026-12-01T21:00:00Z","2026-12-01",True),
                 pred("future","2026-12-05T21:00:00Z","2026-12-05",True)]
            two=[{**one[0],"marchResearch":{"probabilities":{"factors":.6}}},one[1]]
            for i,p in enumerate((one,two)):
                snap={"generatedAtUtc":f"2026-12-01T1{i}:00:00Z","ratingRetrievedAtUtc":"2026-12-01T09:00:00Z",
                    "snapshotId":str(i),"predictions":p}
                (root/"snapshots"/f"{i}.json").write_text(json.dumps(snap))
            model=MODELS["factors"];now=datetime(2026,12,4,tzinfo=timezone.utc)
            rows=[{"id":"final","date":"2026-12-01","p":{model:.7}}]
            c={"model":model,"firstPicks":3,"pairedGames":1,"pairedDates":1,
                "production":{"ece":.1,"logLoss":.5},"candidate":{"ece":.1,"logLoss":.4},
                "brierGain":.01,"dateBlockGain95":None}
            out=readiness(root,now,rows,[c],MODELS,lambda *a:None,stamp)["models"][0]
            self.assertEqual((out["laterOnlyEvents"],out["nonFirstCaptureRows"],out["upcoming"],out["delayedVerification"],out["verified"]),(1,2,1,1,1))
            self.assertEqual(out["remainingGames"],149)
            self.assertFalse(out["manualReviewEligible"])
            with self.assertRaises(ValueError):
                readiness(root,now,rows,[{**c,"firstPicks":4}],MODELS,lambda *a:None,stamp)

    def test_mixed_configuration_blocks_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"snapshots").mkdir()
            model="Optimized";preds=[];rows=[]
            from datetime import timedelta
            for i in range(160):
                day=datetime(2026,11,2,tzinfo=timezone.utc)+timedelta(days=i//8)
                d=day.date().isoformat()
                preds.append({"eventId":str(i),"scheduledEasternDate":d,"scheduledStartUtc":day.isoformat(),
                              "marchResearch":{"probabilities":{},"optimizedScore":{"configId":"a" if i%2 else "b"}}})
                rows.append({"id":str(i),"date":d,"p":{model:.7}})
            snap={"generatedAtUtc":"2026-11-01T00:00:00Z","ratingRetrievedAtUtc":"2026-11-01T00:00:00Z","snapshotId":"a","predictions":preds}
            (root/"snapshots"/"a.json").write_text(json.dumps(snap))
            c={"model":model,"firstPicks":160,"pairedGames":160,"pairedDates":20,
                "production":{"ece":.1,"logLoss":.5},"candidate":{"ece":.1,"logLoss":.4},
                "brierGain":.01,"dateBlockGain95":[.005,.02],"reviewEligible":True}
            out=readiness(root,datetime(2026,12,4,tzinfo=timezone.utc),rows,[c],{"optimizedScore":model},lambda *a:None,stamp)["models"][0]
            self.assertFalse(out["gates"]["singleConfig"])
            self.assertFalse(out["manualReviewEligible"])
            self.assertFalse(c["reviewEligible"])
