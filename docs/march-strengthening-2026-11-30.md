# March 2027 strengthening research

This isolated experiment does not replace the active predictor or modify the
immutable forecast archive. Run the Isolated March 2027 research Action or:

    PYTHONPATH=research python -m unittest discover -s research/tests -p test_march_strength.py -v
    PYTHONPATH=research python -m forecast.live --out research/outputs/march/2027.json --games-out research/outputs/march/2027-games.json --box-out research/outputs/march/2027-source-game-boxes.json --skip-espn
    PYTHONPATH=research python -m forecast.march_strength --current research/outputs/march --out research/outputs/march/march-strength.json --summary-limit 24

## Six changes
1. Audit the exact CSV header and source digest. Supplement up to 24 missing
   Four Factors games with ESPN event summaries only if the independently
   verified NCAA contest ID, named-team scores, and unique ESPN team IDs
   match. Require both completed team boxes and point-total arithmetic.
   Report receipts and rejections, never fabricate stats. This is a bounded
   pilot, not full season-wide raw coverage.
2. Use 2024–26 NCAA source schedules and season-valid NCAA-to-ESPN alias
   lineage. Require 3,000 mapped fixtures, 80% match rate and November to
   March date span; these are completeness heuristics. No cross-year NCAA
   ID or Kaggle name guessing. Previous accepted 2026 season supplies a
   regressed prior; missing data leaves neutral ratings. Record SHA-256
   digests. Roster adjustments require separately verified roster data.
3. Independently estimate attack, defense, pace and posterior uncertainty;
   remove prior opponent effects from possession-weighted observations.
   Freeze same-date predictions before any update. A bounded Four Factors
   residual needs three earlier paired boxes per team. Unknown venue is
   neutral for model purposes, not a claim that the contest was neutral.
4. Optimize Elo update rate, carryover, latent shrinkage, observation
   noise and latent weight in expanding seasonal/date blocks. Temperature
   calibration is fitted on prior rows only. Hold home advantage fixed
   when actual venue is unknown. Report paired Brier, log loss, accuracy
   and ECE. Retrospective current data is not originally captured evidence.
5. Reconstruct adaptive ensembles from original first-pick components only;
   train on prior dates whose settlement was published before capture.
   Match component availability, minimum 80 games/eight dates, regime
   fallback, and a 60% incumbent floor. Not a new prospective frozen model.
6. Generate failure diagnostics by venue and confidence, largest verified
   misses and recurring team probability bias; small samples are exploratory.

## Verification and limitations
The separate read-only workflow uploads research artifacts, never publishes
Pages or writes forecasts. Historical schedule and alias releases may lack
coverage or be unavailable; missing sources abstain. No roster adjustments,
production model replacement, or guaranteed accuracy improvement. Before
promotion, expand verified box coverage, inspect identity proof and evaluate
candidate-specific live first picks with existing model-readiness gates.
Historical replay and reconstructed ensembles are not live prospective scores.

## Real-source follow-up
The initial run exposed the observed NCAA columns `tpm` and `to`, not `fg3m`
and `tov`. The independent research path now validates and maps the native
columns against both teams' exact points before using ESPN as a fallback.
Historical schedules also audit direct source-provided ESPN IDs if present;
conflicts with season-valid alias evidence are excluded. These source-linked
statistics remain distinct from independently verified ESPN final receipts.
