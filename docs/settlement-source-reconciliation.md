# Independent final-score reconciliation and delayed-settlement triage

## Problem discovered November 28, 2026

The existing archive contains source-verified, immutable pretipoff forecasts that
must not be graded without independent NCAA score + ESPN completed final evidence.
Its snapshot-entry backlog is much larger than the count of distinct pending
events: repeated snapshots are not new independent games.

Inspection of the November 28 published immutable Pages artifact revealed
two different provider behaviors:

- **Opposite home/away designation with agreeing named-team scores.** Some
  neutral-site or other games show Team A as the ESPN home and NCAA away, but
  NCAA away-score corresponds exactly to ESPN Team A home-score, and vice versa.
  A strict same-venue pair matcher misses these legitimate independently
  verified finals.
- **Genuine contradictory named-team scores.** For other reversed-venue
  records, both sources give the same raw score ordering but attach the
  scores to opposite teams. These are source conflicts and MUST NOT be
  settled or used to measure forecasting accuracy.

An earlier source comparison identified 15 potentially recoverable
opposite-venue games with agreed team-specific scores, alongside many
unresolvable conflicts. These are **potential** matches, not a promise that
every event was present in the archive job's checked ESPN date window,
nor that the figures will remain constant as provider datasets update.

## Conservative settlement rules

The new logic keeps original ESPN scheduled team identities as the
definition of a prediction's **home team**. It may reconcile an NCAA
reversed venue only when all of these checks hold:

1. The immutable forecast has a valid source retrieval time and was frozen
   at least 15 minutes before its listed ESPN tipoff.
2. The predicted ESPN event ID has an **independently retrieved**
   completed `STATUS_FINAL` event with exact scores and the same original
   scheduled Eastern game date.
3. The NCAA schedule contains **exactly one** scored contest for the
   **same two canonical team identities and same date**, considering
   either home/away orientation; multiple candidates are withheld.
4. Once scores are mapped to the **same named teams**, both final sources
   agree on the two scores exactly.
5. For a reverse-venue match, NCAA away score becomes the original
   predicted ESPN home team's score, and NCAA home score becomes its away
   score. The stored settlement keeps the snapshot's original team names,
   ESPN event ID, NCAA contest ID and an explicit reversed-venue
   reconciliation policy. The original snapshot bytes are never rewritten.

If ESPN verification is absent, the historical offline fallback remains
strict **same-orientation only**. This prevents an isolated, uncontrolled
NCAA data row from being recast as independent evidence.

**Never** settle a cross-source score conflict by guessing that one provider
has the correct home side. A 90–79 box attached to different winners by
two sources is not an acceptable "close enough" result. Changed-game-date
records also remain pending until a separate reviewed proof policy exists.

## Bounded, fair final-source coverage

Each archive run still checks the previous three local calendar dates,
and samples up to twelve older unresolved game dates from the previous
45 days. The old implementation always chose the *oldest twelve*, which
can repeatedly revisit permanently contradictory games and starve
newer older games once the queue exceeds twelve days.

The new deterministic six-hour rotation changes the selection of those
twelve backlog dates, within the same bounded API budget. It does **not**
infer game results from elapsed time, and a failed ESPN source request
produces an explicit warning rather than an invented completion.

The archive's derived index now includes
`archiveHealth.settlementSourceReview`, with:
- exact ESPNs checked local calendar days;
- unique unresolved originally published events older than five hours;
- independent-final absence versus a date that was **not rechecked**;
- missing or ambiguous NCAA result matches;
- conflicting ESPN/NCAA named-team scores;
- ESPN result-day mismatches against the original scheduled game date;
- a small capped set of source conflict examples.

The publicly displayed `current/settlement-health.json` and
`current/operations.json` carry the review findings forward from the
latest immutable archive. The Accuracy & Picks page makes clear which
source disagreements are quarantined. The review is read-only and never
creates a second source of game outcomes.

## Tests and verification

```bash
PYTHONPATH=research python -m unittest research.tests.test_settlement_reconciliation -v
PYTHONPATH=research python -m unittest discover -s research/tests -v
PYTHONPATH=research python -m forecast.audit --dir web/public/forecasts
```

Tests cover correctly inverted venue, score conflicts, duplicate NCAA
game identities, date disagreement, absent independent ESPN final, no
offline reverse venue support, append-only integrity, idempotent repeat
settlement, distinct-event review counts and bounded round-robin date
coverage. The scheduled archive already runs the audit after generation
and commits only new immutable snapshots/settlements plus derived index.

## Consequences for Elo 3.0

Eligible Elo 3.0 forward picks still count only if included in the
**earliest original** source-timestamped prediction for that ESPN event.
Both incumbent and Elo 3.0 are compared on the exact same independently
settled event IDs. Correcting verified settlement coverage can increase
the number of verified prospective results, but cannot backfill Elo 3.0
into a previously published pick. No automatic model promotion occurs.

Historical Kaggle data and NCAA/ESPN program-ID crosswalks must not be
guessed or used to invent source scores. Disagreement between two live
sources stays visible as a data quality limitation, not a model failure.
