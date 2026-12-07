# Generative possession simulation

This is a historical challenger derived from box statistics, not observed
play-by-play. Each simulated game draws a common pace, removes turnovers,
allocates approximate two-shot free-throw trips, simulates two/three-point
attempts and makes, and repeats missed field goals following offensive
rebounds (maximum five shot opportunities). Vectorized binomial counts are
equivalent to independent categorical possession trials under this model.
Offense and opponent allowed rates are separately shrunk toward fixed
reference rates; update only after all predictions for a game date.

384 deterministic Monte Carlo draws per game; common tempo correlates team
scores. No actual target pace, current box, lineup, clock, fouls or overtime
is supplied. Historical finals include overtime. FT trips and possession
counts are approximate; late-game behavior and missed-FT rebounds are absent.
Ties split equally for win probabilities. Raw scores are integer apart from
fixed venue-margin adjustment; recentered empirical margin and total preserve
the analytical mean and isolate simulated variation, not physical scores.

Compare identical fixtures against default and development-selected .85-scale
analytical distributions, masked State-Space and frozen matchup ensemble.
Selection of blend weight 0/.25/.5/.75/1 uses 2017–19 only; five 2021–25
holdouts are checked separately (previously explored). Require >=.001
incremental Brier against matchup context, positive date-block CI, log loss
and calibration safeguards and 4/5 seasons. Separate score gate requires
non-worse CRPS for margin and total and 90% coverage within .05 of nominal.
No live receipt or production changes, regardless of gate outcome.

Run `python -m pip install -r research/requirements-possession.txt` then
`PYTHONPATH=research python -m forecast.possession_simulator --out web/public/research/possession-simulation.json`.
Dedicated CI installs pinned NumPy and publishes the benchmark artifact.
The Model Lab panel will display the report once published; until then it
explicitly withholds results. Optional Pages execution is isolated from
production forecasts.
