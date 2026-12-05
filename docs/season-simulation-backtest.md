# Historical remaining-season simulation benchmark

This research evaluates season simulation without fitting on the evaluation
seasons. It uses pinned Kaggle compact scores, conference membership, actual
68-team seed labels and final championship labels. At day 35, completed
scores establish a neutral compact-score Elo state. The remaining realized
matchups and venues through day 115 are stripped of winner and score
information before simulation. Days 116–132 are intentionally omitted to
limit conference-tournament contingency; some earlier realized matchups can
still be outcome-dependent. Realized schedules are hindsight information,
not a reconstructed historical as-of schedule. No actual NCAA tournament
field, seed or winner is supplied to the scenario engine.

Five fixed configurations vary strength-update K (0, 18, 36), persistent
strength SD (25 or 55) and game temperature (0.85 or 1.0). The compact-score
feature state independently uses the historical neutral K=24 margin update;
all same-day predictions are frozen. Conference knockout proxies use
simulated league standings and neutral win probabilities; independent
teams do not receive automatic proxies. The historical field has 68 teams,
with four synthetic play-in games. The learned selection/seed models are
trained exclusively on prior-year labels at the corresponding cutoff.
Whole-field logits plus Gumbel noise allocate remaining bids; seed ordering
uses conditional seed point estimates, not official seeds or fitted
historical seed-residual noise in this experiment. Championship outcomes
are simulated from the synthetic field; actual title labels only score
the finished simulation, never select a configuration.

2017–2019 development seasons select minimum field Brier, then remaining
wins MAE, then name. The 2021–2025 check compares the selected setting,
frozen-strength control, default live-parameter analog, and early-resume
model. All season results average equally. The early-resume baseline has
no wins or title estimates. Conditional seed MAE uses all actual entrants,
whether or not selected in a simulated field; it scores average predicted
seed estimates rather than scenario placement. Win intervals are empirical
10–90% simulation quantiles, not fitted confidence intervals. Finite-run
field log loss uses Jeffreys smoothing; championship log loss uses
symmetric 0.5 pseudo-counts for every source candidate. Championship
metrics are descriptive, given only five holdout champions.

The manual research gate requires improvement in field Brier over both
simulation controls and early-resume, no material win/seed MAE degradation,
and four of five seasons improved over default. No configuration is
automatically transferred. Historical compact-score ratings, hindsight
schedules, historical 68-team fields and simplified conference brackets
do not establish 2027 responsive-Elo calibration. The report is generated
by a dedicated workflow rather than recomputed on every website refresh.
Field Watch shows only a verified pinned publication report.

The pinned 2021 tournament source has 66 played games, not 67, while the full 68 selection labels and a unique championship result are present. Only that year receives the played-game-count exception; no missing outcome is invented.
