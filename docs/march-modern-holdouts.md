# Modern historical holdouts

This is a retrospective test, not evidence that forecasts were published before
tipoff. The archive and production models are not touched. Current 2027 games
never enter this experiment.

The 2024 season establishes a score-only prior. 2025 and 2026 are sequential
holdouts. For each year, the NCAA team directory and season-specific provider
NCAA/ESPN crosswalk link accepted schedule rows to stable ESPN IDs. Both box
rows must match contest ID, home and away ESPN IDs, both scores, shooting
arithmetic, and plausible possession/efficiency metrics. Conflicts and
duplicates are withheld. All venues are treated neutral: schedule venue
designations cannot establish neutral-site truth. This limitation differs
from the current prospective venue policy.

The predeclared models are verified-prior Elo 2.0, Elo 3.0 score-only,
efficiency-only, native Four Factors, Four Factors plus verified prior,
and the possession score distribution. The models only see previous-date
updates. Earlier complete seasons supply carryover; 2025 can see 2024 and
2026 can see 2024/2025. The scale is fixed at 55%; exploratory 25% and 80%
versions test sensitivity and are not selected using held-out results.

The comparison reports exact common cohorts, candidate-specific paired
baseline metrics, factor-ready and early-season splits, day-block confidence
intervals, and score error and nominal 90% coverage. The two seasons are
not enough for a meaningful season-block confidence interval. Modern data
release digests are recorded, but the remote releases are mutable. Missing
source coverage suppresses results; no accuracy is assumed.

Run:
    PYTHONPATH=research python -m forecast.march_holdouts --out research/outputs/holdouts/march-holdouts.json

The dedicated holdouts workflow checks source coverage and archive integrity.
The existing Pages workflow optionally refreshes the report for Model Lab.
The new historical results cannot automatically promote any model. The
prospective competition remains the decisive gate.
