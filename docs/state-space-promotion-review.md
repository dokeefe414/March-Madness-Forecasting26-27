# Adaptive State-Space manual promotion review

December 7, 2026. The existing listed-home adaptive state-space shadow is
selected for a formal manual review, not operational promotion. The candidate
is the already published adaptive state-space probability, with the fixed
state-space control, unchanged production and no retrospective recalculation.
Use the earliest archived pre-tipoff pick and its exact independent final only.
Listed-home availability follows the existing snapshot implementation; neutral
games are out of scope. Listed-home is not a verified arena classification.
No per-game historical state training receipts exist beyond the existing
snapshot/source validation; this review does not claim to recreate latent
states from historical source snapshots.

The initial evidence informed candidate choice. A separate confirmation cohort
is locked at 2026-12-08 00:00 Eastern (05:00 UTC): only original captures at or
after that instant and result dates at or after December 8 qualify. Existing
captures settled later are never counted as fresh. Both cohorts require at
least 150 matched games and 20 game dates, Brier gain >= .002, a positive
lower date-block bootstrap bound, non-worse log loss, ECE within .01,
and positive Brier gain after omitting any single date or team. These are
manual review requirements, not an automatic selection algorithm. The
bootstrap blocks dates; residual dependence across teams may remain.
Fixed state-space comparison, confidence/venue direction, disagreement cases
and chronological halves are diagnostic and not used to select a new model.
No subgroup tuning. Existing probability archives and operational selector
are unchanged. A separate future release decision is required even if both
cohorts pass. The daily Pages report regenerates from current immutable
ledger and exposes the gates and remaining evidence in Model Lab.

## Initial verified review

The successful first review run [47865276248](https://github.com/dokeefe414/March-Madness-Forecasting26-27/actions/runs/47865276248) found 706 matched listed-home games over 20 dates, Brier 0.203615 vs 0.184161 (gain 0.019454, date-block interval [0.014029, 0.025016]); all eight initial gates passed. Positive daily gain on 19/20 dates; worst leave-one-date gain 0.017953, worst leave-one-team 0.019026. Adaptive beat production in 45 of 70 winner disagreements. Home-favorite subset (664 games) gain 0.021864; away-favorite subset (40 games) gain -0.016014 with interval crossing zero. Adaptive-specific gain vs fixed was 0.000101 with interval crossing zero. The 169 neutral games had no state-space forecasts. No subgroup policy inferred, and no fresh confirmation results yet.
