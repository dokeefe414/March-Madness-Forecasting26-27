# Shooting and score-distribution research

Separate historical benchmark on pinned Kaggle compact/detailed regular-season
results; use the same strict score/venue/ID joins as matchup context. Development
2017–19, holdout checks 2021–25, 2020 prior only. Prior seasons have been examined
in other research, so this is not blind prospective confirmation.

Control: existing TunedScore default possession/efficiency means and residual
scales. Each team tracks prior-date 2P, 3P, FT makes and attempts and opponent
allowed rates. Fixed pseudo-count priors shrink percentages and attempt volume.
Analytic conditional binomial moments estimate scoring means and variance at
expected attempt count and pace. Empirical prior-date score residuals, pooled
toward league variance, capture additional variability. Normal marginal margin
and total distributions are not a fully correlated possession simulation; actual
attempt counts, injuries, overtime and travel are not known before a game.

27 settings select on a fixed combined objective (win Brier plus .1 normalized
margin CRPS plus .1 normalized total CRPS). Ablations isolate mean, variance,
and incremental variance with the same mean; fixed, selected and matched
State-Space / masked matchup-context win references share exact fixtures.
Reports win Brier/log loss/accuracy/ECE, score MAE, proper CRPS, central 50/90%
interval coverage and 90% widths. CRPS rewards both sharpness and calibration.
Known versus masked training venue differs in state-space observations and
residual handling; TunedScore's existing training is always venue-masked.

Require >=.001 Brier gain vs fixed score, positive lower date-block interval,
non-worse log loss and both CRPS, 90% coverage within five percentage points,
and four of five positive holdout seasons in both regimes. This is a research
screen, not permission to replace the stronger live challenger. No live
receipts or production changes in this PR.

Run `PYTHONPATH=research python -m forecast.shooting_distribution --out web/public/research/shooting-distribution.json`.
The CI job downloads pinned sources, runs unit tests, evaluates and uploads
the report. Pages optionally generates a historical research report.
