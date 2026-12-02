# Score model optimization

The historical model competition identified possession-based scoring and
verified previous-year carryover as the promising components. This experiment
selects one of 108 fixed configurations on the 2025 development season:
regularizer 175/350/700 possessions, accumulated evidence coefficient
.35/.65/1.0, margin uncertainty scale .85/1/1.15, and carryover probability
blend 0/.15/.30/.45. All score and residual updates are prior-date only.
The default is 350/.65/1/0. The same verified source identity/score matching
and neutral venue assumption as the modern holdout experiment applies.

2024 is prior warmup; 2025 alone selects the minimum Brier candidate, then
2026 checks that locked candidate and original default on an identical
cohort. 2026 has been inspected in previous research, so this is a
chronological development check, NOT a blind final test. Release to shadow
requires at least 3000 check games, no Brier degradation and bounded log
loss and calibration deterioration. No production promotion occurs.

The exact research report is pinned at
web/public/research/march-score-optimization.json when source validation
succeeds. It includes source digests and configuration fingerprint.
Archive captures optionally freeze optimizedScore inside marchResearch,
with the same prior-date training cutoff and original carryover expert;
the original score, production and other probabilities remain unchanged.
Invalid or absent config suppresses this candidate. The validator recomputes
its blend, score arithmetic and source metadata. Model Lab reports historical
selection separately from actual independent first-pick outcomes. No backfill.

Run the isolated March score model optimization workflow or
PYTHONPATH=research python -m forecast.march_optimize --out research/outputs/optimization/score-optimization.json.

## Prospective collection diagnostics

The Model Lab competition additionally reconciles every candidate's first-pick
coverage with verified outcomes and separates upcoming, started, unverified
and delayed (>48h) original captures from later-only events and non-first
capture rows. These counts are computed from the archive, not inferred from
scheduled scores. Manual review still requires 150 games and 20 dates plus
Brier, confidence, calibration and log-loss gates; mixed optimized config
fingerprints cannot pass review. The workflow checks the actual archive
without mutating it. The selected config is not enabled until the verified
report is explicitly pinned; an absent or rejected config is intentional
abstention, not a replacement forecast.

## Pinned result (December 2)

[Run 46926603470](https://github.com/dokeefe414/March-Madness-Forecasting26-27/actions/runs/46926603470) passed five focused tests, the actual-ledger audit, and the historical evaluation. The compact report pins 175/.65/.85/.30, ID 56c57a06d2a8e7ed. On 5,129 matched 2026 games, Brier 0.197974 -> 0.196908 (gain .001066, date-block interval [.000170,.001945]), log loss .576137 -> .573073. ECE worsened .021464 -> .026197 and margin 90% interval coverage fell from 92.67% to 87.58%; total MAE increased. Research eligibility only, not production. Full artifact 15630173971 retains detailed source digests and calibration bins.
