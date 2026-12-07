# Opponent-linked residual calibration

The possession simulator failed both historical gates (22,878 paired games;
raw Brier .195676, recentered .190940, frozen context .187896, selected blend
zero). This experiment instead addresses persistent team-level probability
bias, suggested by the error diagnostics.

A paired-comparison logistic graph uses the frozen masked matchup-context
probability from each earlier game as its logit offset. Each team has an
additive bounded correction; ridge penalty anchors disconnected groups.
Eight deterministic damped coordinate Newton sweeps fit earlier outcomes,
weighted by elapsed-day half-life. An independent per-team one-step residual
approximation controls for whether opponent coupling itself helps. Predict
the entire day before appending outcomes. No actual current box, later
forecast, season-end rating or outcome enters a pregame feature.

Development 2017–19 selects nine regularization/decay settings and five
blend weights independently for each correction, including zero. Holdouts
2021–25 are historical, previously examined, not prospective. Three prior
games on both sides required; cold starts retain the exact context
probability. Paired metrics, date-block intervals and early/established,
venue and favorite segments are reported. Require Brier gain >=.001, positive
lower date-block bound, non-worse log loss, ECE tolerance .005, four of five
positive seasons. Graph additionally needs >=.0005 gain and positive lower
bound vs the independently selected simple correction, non-worse log loss.
No live receipt or production selection changes.

Run `PYTHONPATH=research python -m forecast.residual_graph --out web/public/research/residual-graph.json`.
Dedicated workflow tests chronology, orientation, caps and cold-start
fallback, uses pinned compact/detailed data and publishes the benchmark.
