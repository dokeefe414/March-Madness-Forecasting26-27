# Team-specific home court and State-Space 2.0 prospective competition

The pinned historical winner (75 home Elo, process SD 18, observation SD
225, carryover .55, uncertainty shrinkage off) now has optional first-pick
receipts for both neutral and explicitly listed-home ESPN fixtures. Live
prior coverage must include at least 300 verified teams and both matchup
teams; both need observed scores. Historical scores are strictly earlier
than the scheduled local day. Prior venue receipts must be independently
settled before capture and exactly match teams, date and scores. Old
source-designation booleans are not independent physical arena proof.
A missing target neutralSite boolean abstains only for the new models.
Receipts contain source timestamp, cutoff, training venue counts, prior
timestamp, skill, SD, team samples, and reproducible probabilities.
Original first-pick policy excludes later-only captures and old predictions
are never backfilled. These are shadow models only.

The experimental team-home variant uses a parallel fixed State-Space 2.0
skill filter for prior-date opponent-adjusted home margin residuals.
Residuals are clipped to ±250 Elo; the sum is divided by (home count +
shrinkage), with deviation bounded to ±60 Elo. Fewer than three verified
home observations returns 75. Neutral and unknown observations never
update the home effect. Same-day updates are frozen. Neutral forecasts
have zero direct home effect, though learned skill can differ.
This is a team-specific listed-home association, not a causal estimate
of crowds, travel, altitude or a specific arena. Strong teams' skill is
separated from residual home advantage but confounding remains possible.

Four shrinkage settings (8, 20, 40, 80) are selected on 2017–19 using
equal-weight known and deterministically half-masked venue Brier;
2021–25 are separately scored, though previously used in other studies.
The gate requires home-target gain >= .0005 with positive date-block
interval, nonworse log loss and ECE tolerance .005 in both regimes,
nonnegative overall gains, no material neutral degradation, and four
of five masked-home gains. Failed gate means no team-specific prospective
forecast; the fixed 75 model remains eligible independently. No automatic
promotion.

## Historical result

The selected shrinkage was 40. Across 23,149 home-target games, known training venues improved Brier from .187055 to .186830, and masked training venues from .186348 to .186236. Both gains were positive but below the predeclared .0005 threshold, and only three of five masked-home seasons improved. The gate failed; no team-specific prospective predictions are issued. Fixed-home State-Space 2.0 is independently eligible. Pinned report and original artifact provenance are retained.
