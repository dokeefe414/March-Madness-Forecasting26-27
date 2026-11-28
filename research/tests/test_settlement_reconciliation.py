"""Independent ESPN/NCAA reconciliation: reversible venues, not conflicting scores."""
import json
import tempfile
import unittest
from datetime import date,datetime,timedelta,timezone
from pathlib import Path

from forecast.audit import audit_ledger
from forecast.snapshot import (
    settle_snapshots,write_ledger,choose_espn_final_days,
    review_unsettled_sources,
)

CAPTURE=datetime(2026,11,16,14,tzinfo=timezone.utc)
LATER=CAPTURE+timedelta(days=2)
FINAL_DAY="2026-11-16"


def pick(eid="ESPN-1",home="Duke",away="North Carolina"):
    return {"eventId":eid,"home":home,"away":away,
            "scheduledStartUtc":"2026-11-17T01:00:00Z",
            "scheduledEasternDate":FINAL_DAY,
            "homeWinProbability":.67,"awayWinProbability":.33,
            "model":"ESPN-final reconciled Elo v2.4",
            "baselineHomeWinProbability":.67}


def snapshot(predictions=None):
    return {"snapshotId":"20261116T140000Z",
            "generatedAtUtc":"2026-11-16T14:00:00Z",
            "ratingRetrievedAtUtc":"2026-11-16T13:00:00Z",
            "timeBufferMinutes":15,"predictions":predictions or [pick()]}


def ncaa(home,away,h,a,identifier="NCAA-100",day=FINAL_DAY):
    return {"id":identifier,"date":day,
            "home":home,"away":away,"homeScore":h,"awayScore":a}


def confirmations(home_score=90,away_score=79,day=FINAL_DAY):
    return {"ESPN-1":{"date":day,"homeScore":home_score,"awayScore":away_score}}


class FinalSourceReconciliationTests(unittest.TestCase):
    def test_opposite_venue_correct_named_team_scores_settle_with_independent_espn(self):
        # Source names refer to the same teams in opposite home/away order.
        # NCAA: UNC home79, Duke away90; ESPN: Duke home90, UNC away79.
        rows=settle_snapshots([snapshot()],
                             [ncaa("North Carolina","Duke",79,90)],set(),
                             LATER,verified_finals=confirmations())
        self.assertEqual(len(rows),1)
        result=rows[0]
        self.assertEqual((result["home"],result["away"]),("Duke","North Carolina"))
        self.assertEqual((result["homeScore"],result["awayScore"]),(90,79))
        self.assertEqual(result["observedHome"],1)
        self.assertEqual(result["ncaaContestId"],"NCAA-100")
        self.assertTrue(result["espnFinalVerified"])
        self.assertIn("reversed venue",result["settlementPolicy"])
        self.assertAlmostEqual(result["brier"],(1-.67)**2,places=7)

    def test_reversed_venue_does_not_bypass_espn_final(self):
        rows=settle_snapshots([snapshot()],
                             [ncaa("North Carolina","Duke",79,90)],set(),
                             LATER,verified_finals={})
        self.assertEqual(rows,[])
        # When no independent final was given at all, legacy/offline behavior
        # remains strict same-side-only rather than expanding the evidence.
        rows=settle_snapshots([snapshot()],
                             [ncaa("North Carolina","Duke",79,90)],set(),LATER)
        self.assertEqual(rows,[])

    def test_reversed_venue_but_scores_conflict_refuses_to_grade(self):
        # NCAA attributes 90 to UNC (not Duke); ESPN attributes 90 to Duke.
        result=settle_snapshots([snapshot()],
                                [ncaa("North Carolina","Duke",90,79)],
                                set(),LATER,verified_finals=confirmations())
        self.assertEqual(result,[])

    def test_matching_venue_but_inverted_scores_stays_unverified(self):
        result=settle_snapshots([snapshot()],
                                [ncaa("Duke","North Carolina",79,90)],
                                set(),LATER,verified_finals=confirmations())
        self.assertEqual(result,[])

    def test_multiple_ncaa_contests_same_date_pair_are_ambiguous(self):
        final=[ncaa("North Carolina","Duke",79,90,"a"),
               ncaa("Duke","North Carolina",90,79,"b")]
        result=settle_snapshots([snapshot()],final,set(),LATER,
                                verified_finals=confirmations())
        self.assertEqual(result,[])

    def test_changed_result_date_is_not_automatically_backdated(self):
        result=settle_snapshots([snapshot()],
            [ncaa("North Carolina","Duke",79,90,day="2026-11-17")],set(),LATER,
            verified_finals=confirmations(day="2026-11-17"))
        self.assertEqual(result,[])

    def test_accepted_reversed_final_passes_immutable_archive_integrity(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            doc=write_ledger(root,snapshot(),[],CAPTURE,verified_finals={})
            self.assertEqual(doc["scores"]["settledPredictions"],0)
            original=(root/"snapshots"/"20261116T140000Z.json").read_bytes()
            report=write_ledger(root,{"predictions":[]},
                [ncaa("North Carolina","Duke",79,90)],LATER,
                verified_finals=confirmations(),checked_final_dates=[FINAL_DAY])
            self.assertEqual(report["scores"]["settledPredictions"],1)
            self.assertEqual((root/"snapshots"/"20261116T140000Z.json").read_bytes(),original)
            self.assertEqual(audit_ledger(root)["settledPredictions"],1)
            # Next run is idempotent: no duplicates or archive mutation.
            twice=write_ledger(root,{"predictions":[]},
                [ncaa("North Carolina","Duke",79,90)],
                LATER+timedelta(hours=1),verified_finals=confirmations(),
                checked_final_dates=[FINAL_DAY])
            self.assertEqual(twice["scores"]["settledPredictions"],1)

    def test_independent_source_review_never_counts_conflict_as_model_loss(self):
        s=snapshot([pick("ESPN-1"),pick("ESPN-2"),pick("ESPN-3"),
                    pick("ESPN-4"),pick("ESPN-5")])
        finals=[ncaa("North Carolina","Duke",90,79)]
        verified={
            "ESPN-1":{"date":FINAL_DAY,"homeScore":90,"awayScore":79},
            "ESPN-2":{"date":FINAL_DAY,"homeScore":90,"awayScore":79},
            "ESPN-3":{"date":"2026-11-17","homeScore":90,"awayScore":79},
            "ESPN-4":{"date":FINAL_DAY,"homeScore":90,"awayScore":79},
        }
        result=review_unsettled_sources([s],finals,[],LATER,verified,[FINAL_DAY])
        self.assertEqual(result["uniquePastGamesConsidered"],5)
        self.assertEqual(result["counts"]["crossSourceTeamScoreConflict"],3)
        self.assertEqual(result["counts"]["espnNCAAOrScheduledDateMismatch"],1)
        self.assertEqual(result["counts"]["espnFinalAbsentOrNotComplete"],1)
        self.assertEqual(len(result["examples"]),4)
        self.assertIn("not a loss",result["policy"])

    def test_round_robin_checks_every_backlog_day_with_bounded_requests(self):
        today=date(2026,11,28)
        unresolved={today-timedelta(days=i) for i in range(1,23)}
        recent={today-timedelta(days=i) for i in (1,2,3)}
        tested=set()
        for i in range(16):
            now=datetime(2026,11,28,0,tzinfo=timezone.utc)+timedelta(hours=6*i)
            selected=choose_espn_final_days(today,now,unresolved,max_backlog=5)
            self.assertTrue(recent.issubset(selected))
            self.assertLessEqual(len(selected),8)
            tested.update(selected)
        self.assertEqual(tested,unresolved)

    def test_round_robin_rejects_unaware_clock(self):
        with self.assertRaisesRegex(ValueError,"aware time"):
            choose_espn_final_days(date(2026,11,28),
                                   datetime(2026,11,28),set())


if __name__=="__main__":
    unittest.main()
