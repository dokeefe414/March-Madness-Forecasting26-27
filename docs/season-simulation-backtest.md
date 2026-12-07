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

## Published December 5 result

Successful run [47549662345](https://github.com/dokeefe414/March-Madness-Forecasting26-27/actions/runs/47549662345), artifact 15945072074, produced the pinned report. Frozen strength was selected in development. On 2021–2025 the early resume Brier was 0.108163, frozen 0.115576, evolving default 0.117268; early resume beat both simulations every year. Seed MAE was 2.350, 2.938, 3.052 respectively. Frozen win interval coverage was 70.6% versus default 80.1%. Gate failed. No parameter transfer or automatic promotion; the public remaining-season simulation is a scenario, not the primary selection probability model.


## December 6: exploratory component diagnostics

The original benchmark showed early-resume selection beating both simulation
controls in all five held-out seasons. To localize the error, a separate
experiment holds frozen strength fixed and simulates the same remaining games.
For each scenario, it computes the normalized 68-slot learned probabilities
from simulated resumes, then averages them. A second variant normalizes
averaged logits; the bid proxy separately samples conference and at-large
allocations on the same simulated results. Separate game and bid RNG streams
prevent bid sampling from changing simulated games. An oracle uses actual
day-115 results only AFTER forecasting, as a diagnostic rather than a forecast.
Five convex weights on the simulated-resume mean (0, .25, .5, .75, 1) are
ranked by development field Brier and evaluated on the previously examined
five seasons. A zero weight retains early resume. Probability mass remains
68; seed errors evaluate all actual entrants. Bucket diagnostics use early
probability intervals and identical teams to localize calibration errors.
This is post-hoc exploratory research, not independent blind validation;
no live configuration, archived prediction or 2027 selection model changes.

### Verified diagnostic result

The [successful diagnostic run](https://github.com/dokeefe414/March-Madness-Forecasting26-27/actions/runs/47700070199) selected zero simulated-resume weight on development. Five-season mean Brier: early 0.108163, mean simulated logits 0.109312, average simulated probabilities 0.112546, bid proxy 0.115712; actual-later-resume oracle 0.076649 (not a forecast). The matched comparison localizes error to both future resume estimation and allocation; it does not identify a unique causal mechanism. No nonzero blend is promoted. Actual later resume contains valuable information that the current simulator cannot recover. The full report is pinned with source and workflow provenance.
