# Live probability calibration

The production prediction is preserved verbatim. A fixed algorithm adjusts
logit(p)/temperature + listed-home offset (zero offset at neutral sites).
Temperatures .7/.85/1/1.15/1.3/1.5 and listed-home offsets -.2/-.1/0/.1/.2
are fitted using penalized Brier score on older independently verified first
picks. Offsets require at least 150 listed-home fit rows. Two candidates
(temperature only and temperature plus offset) are fit on older dates and
checked on the latest four distinct known dates. Fit requires 200 games and
seven dates, check 80 games; all result dates precede target scheduled day,
all settlement times and captures precede the capture timestamp. Candidate
check gain must be at least .001 with no worsening log loss. Identity
fallback otherwise; abstain when sample insufficient. This is a fixed
adaptive algorithm ID, not a fixed temperature. The check block is used
for model selection, not independent prospective evidence.

New March shadow receipts include exact base probability, source stamp,
target cutoff, fit/check boundaries and counts, last settlement, training
cohort SHA-256, parameters and arithmetic-reproducible probability. The
original production pick and all earlier snapshots remain untouched.
The read-only audit reconstructs each eligible settled original forecast
using only outcomes known at its original capture, and independently
reconstructs actual calibration receipts. Any mismatch fails closed.
The replay is retrospective and not a new prospective forecast; the
original archive first-pick policy and manual promotion gates still apply
to new calibration receipts. No automatic promotion.

The report displays favorite-confidence vs observed success by probability
band and listed-home/neutral venue, paired Brier, log loss, ECE and accuracy,
date-block gain interval, daily replay, and prospective receipt counts.
Small groups are descriptive. Listed-home denotes the source designation,
not verified physical home-court advantage. All candidate comparisons
use the same games as the production comparator. No unpaired ranking.

## Regime-aware calibration challenger

Fixed monotone piecewise logit slopes below/above 65% favorite confidence, limited listed-home slope/offset with support requirements, recency half-lives 14/28 days or uniform. Fit candidate grid with shrinkage and a mixed recency/unweighted objective on earlier known fit dates. Last four prior dates are a separate check against V1 (which itself uses those check dates conservatively); require incremental .001 Brier and nonworse log loss, else exact V1 fallback. Outer original captures are replay-only, matched cohort, separate raw candidate, neutral/home and confidence segments, day-block intervals, minimum 20 outer dates for research review. No V2 prospective receipts yet. Opponent quality excluded because frozen ratingInputs are not consistently present; never substitute current ratings. No changes to first picks or production.

First verified replay: 328 eligible first picks, seven dates, 248 guarded adjustments. Original .210812, V1 .206614, V2 .207337, raw .206915 Brier. V2 incremental gain -.000723 (date-block interval [-.002835,.001571]); gate false. V1 remains preferred; neutral segment only 16 games. No prospective V2 receipts.
