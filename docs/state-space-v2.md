# Venue-aware State-Space 2.0

A separate diagonal Gaussian skill filter subtracts source-verified venue
advantage from score-margin observations. Historical WLoc is explicit;
live venue is only matched to previously independently settled first picks
with exact date, pair and scores. These are frozen source designations,
not independently verified physical arena facts. Unknown venue uses zero
mean advantage and extra 65² observation variance. All forecasts use
pre-day state, and repeated same-day observations are conservatively averaged.
The original state-space filter remains unchanged.

The fixed 32-setting grid varies home advantage (50/75), process SD (12/18),
observation SD (225/300), prior carryover (0/.55), and uncertainty shrinkage
(0/1). The logistic-normal moment approximation shrinks confidence using
posterior variance. Adaptive innovation noise remains the prior 2-of-3
rule; no new drift parameters selected. Stable Kaggle IDs link only the
preceding season, including shortened 2020 solely as a 2021 prior. Selection
uses equal weight on known and fully masked training-venue Brier in
2017–2019; 2021–2025 separately evaluate against a corrected fixed-parameter
control in each venue regime. A legacy-assumption proxy is not an exact
archive reproduction. The historical gate requires positive date-block
bounds, Brier gain >= .001, nonworse log loss and ECE tolerance in both
regimes, nonnegative neutral gains, and masked improvement in four seasons.
Previously examined years are not blind confirmation.

The current research preview requires a passing historical report and exact
source alignment. Existing current crosswalk priors already contain .55
shrinkage, which is undone before applying the selected scale; historical
prior construction differs from current live prior construction. Preview
probabilities are not archived first picks. No production switch.
