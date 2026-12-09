# Preseason skill initialization

Test early-season carryover using only earlier seasons of the same stable
historical Kaggle team ID. The control is the exact existing masked
State-Space/matchup pipeline: previous-season final rating, +/-160 Elo cap
and .55 carryover. Preserve the default filter and all live paths.
Alternative filters only change the initial skill mean and variance;
daily score updates, matchup profiles, frozen correction and venue remain
identical. No current-season information enters initialization.

24 configurations cross one/three seasons, .55/.85/1.15 strength, 160/320
cap and fixed versus reliability-aware initialization. Reliability downweights
low historical coverage, shrinks cross-season inconsistent means and adjusts
initial variance, allowing faster adaptation when historical evidence is
weak. Missing immediately preceding season means league-average fallback,
even if older team history exists. This is not a transfer/roster continuity
estimate; no such source is available or used. Prior 2020 season is accepted
with a shorter date floor, consistent with the existing baseline.

Development 2017–19 minimizes .65 early Brier + .35 overall Brier. Early
means either side has fewer than five prior games, separately report first
30 elapsed game-season days. Holdouts 2021–25 are previously explored,
not fresh prospective results. Review gate requires early Brier gain .002,
positive lower paired date-block interval, nonnegative overall gain,
non-worse overall log loss, ECE tolerance .005, established gain >=-.0005,
and four positive early holdout seasons. Compare selected reliability
against best independently selected fixed initialization. No production
changes, live identity assumptions or archived predictions.

Run `PYTHONPATH=research python -m forecast.preseason_priors --out web/public/research/preseason-priors.json`.
Dedicated CI checks exact baseline parity, chronological invariance and
unknown-team fallback, and publishes the pinned-source benchmark.
