# Model error diagnostics — December 7, 2026

Read-only audit of earliest frozen first picks and independently verified
finals via the existing March ledger reader. Postgame NCAA native box pairs
must match current score retrieval timestamp, exact contest/team/date, both
final scores and integer shooting arithmetic; reverse orientation is
supported and ambiguous match keys are withheld. ESPN verifies the result,
not the detailed box counts.

Per model: Brier, accuracy, log loss, confidence bands, high-confidence
misses, venue segments, paired alternative rescues and regressions, and
team probability bias (minimum eight games/six dates; selected extremes
are descriptive). Correct/wrong favorite groups compare actual eFG,
3-point percentage, turnover avoidance, offensive rebounding, free-throw
attempt rate and 3-point scoring surprise. Actual point margin decomposes
exactly into two-point, three-point and free-throw contributions.

Three-point scoring surprise is actual makes minus expected makes at actual
attempt volume, multiplied by three; prior-date team percentage shrunk
toward 34% with 100 pseudo-attempts. Require at least three prior native
boxes and 30 attempts. Same-day games never train the reference. Historical
box retrieval is current, not frozen at capture: this is retrospective
description, not an archived model feature or evidence that luck caused
an upset. Missing factors are not zero. Rest, injuries, travel and lineups
cannot be inferred from postgame boxes. Multiple comparisons and team/date
dependence mean no causal conclusion or automatic tuning.

Run `PYTHONPATH=research python -m forecast.error_diagnostics --ratings web/public/current/2027.json --games web/public/current/2027-games.json --boxes web/public/current/2027-native-box-games.json --out web/public/current/error-diagnostics.json`.
CI fetches a separate current source sample and audits the existing archive;
the Pages build optionally publishes this read-only report. No changes to
production forecasts, first-pick archive, settlement policy or model selection.
