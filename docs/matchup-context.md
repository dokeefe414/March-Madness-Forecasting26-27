# Matchup context and conditional ensemble (December 7, 2026)

This is a separate historical research experiment, not a live predictor. The
control is pinned venue-aware State-Space 2.0 (75,18,225,.55,0). Exact compact
and detailed score joins use existing independently pinned source blobs.
Both known and fully masked training venue regimes are examined. Historical
possession counts are estimates. Development coefficients fit on 2017–18;
conditional blend weights select on 2019; 2021–25 are evaluated separately
with no holdout fitting. 2020 is a shortened prior season only. The historical
years have already been examined elsewhere, so this is not blind confirmation.

## Five coordinated components

- Matchup: shrunken, prior-date opponent-adjusted attack and allowed profiles
  for efficiency, effective field goal percentage, three-point attempt rate,
  offensive rebound share, turnovers per estimated possession, and pace.
  Additive and multiplicative matchup gaps enter a ridge logistic correction
  to the State-Space logit. This is a proxy for style, not player tracking,
  shot quality or direct perimeter defense.
- Dynamic strength: exponentially decaying signed score-margin innovations
  and persistence direction supplement latent skill. Every observation is
  calculated against the pre-date state; same-day observations are averaged.
- Schedule: capped days of rest, back-to-back indicator and consecutive
  listed-away dates. Missing prior dates use a neutral default. Unknown
  training venue cannot create road streaks. No travel distance, altitude or
  actual arena is inferred from school addresses.
- Ensemble: independent matchup/momentum/schedule/full ablations; one convex
  blend between control and full model selected on 2019 in four predeclared
  venue/favorite groups, with sparse groups falling back to control.
- Confidence: held-out favorite reliability, upset frequency, disagreement
  and low-evidence cohorts. Descriptive; no live upset labels or guarantees.

Each group uses the same games. At least 90% paired detailed coverage is
required per evaluated season. Date-block bootstrap is descriptive and
does not remove all team dependence. The ensemble must improve Brier by
at least .001, have a positive lower interval, non-worse log loss, ECE
within .005, and improve at least four of five seasons in both venue regimes.
A failed gate is a valid result. Even passing is not live promotion.

Run `PYTHONPATH=research python -m forecast.matchup_context --out web/public/research/matchup-context.json`.
The dedicated workflow runs unit tests and generates the evidence artifact.
Pages has an optional research-only build step; missing reports are explicitly
withheld in Model Lab. Existing archived picks and active model are untouched.

## Verified result and prospective transfer

Run [47869729352](https://github.com/dokeefe414/March-Madness-Forecasting26-27/actions/runs/47869729352), artifact 16081532878, passed both historical gates across 26,050 games. Known venue: control .190008, ensemble .185600; masked venue: .188632 to .184980. The matchup-only ablation supplied most of the gain. The separate prospective candidate pins the masked coefficients and 2019 weights from that exact artifact. It deliberately masks ALL training venues, including known ones, to match that historical regime. Target neutral designation must be explicitly available. At least 300 matched prior teams, both matchup priors and three native boxes per team are required. Live native box and verified ESPN prior construction differ from historical estimated boxes and stable Kaggle priors; prospective evidence is necessary. A matched masked State-Space control is archived alongside the candidate, not confused with the verified-venue model. Receipts freeze 17 features, latent skill, probabilities, source counts and pinned configuration; arithmetic is checked by the existing archive validator. No past captures are backfilled; no production changes.

Pace enters the historical feature profiles but the shared possession estimate makes its direct additive and interaction coefficients effectively zero. No claim of independent pace or travel-distance benefit is made.

## Prospective release verification and incremental gate

The historical workflow recomputes the pinned coefficients and weights and checks numerical equality. The existing prospective source workflow additionally exercises native 2027 data, verified priors, explicit home/neutral designation and withheld venue behavior without writing the ledger. Model Lab reports identical first-pick comparisons by venue and control confidence. A matchup candidate must also pass incremental review against its exact frozen masked control: 150 paired games, 20 dates, Brier gain >= .001, positive lower date-block interval, non-worse log loss, ECE tolerance .005. The original production gate remains necessary. The masked control is diagnostic only; neither model is automatically promoted.
