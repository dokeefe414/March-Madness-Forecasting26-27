# v0.6 — Provisional 2027 field watchlist and seed scenarios

The 2027 men's field format is **76 teams**, with **32 automatic berths** and **44 at-large** bids, followed by 12 Opening Round games into the ordinary 64-team draw. The NCAA's committee and conference results determine selections. The watchlist is an **unofficial power-only exploratory exercise**: it does not claim to know automatic champions, Selection Sunday entrants or real 2027 seed positions.

## Gating and selection algorithm

Code: `research/forecast/selection.py`, UI: `web/components/SelectionLab.tsx`.

Require at least 76 rated programs joined by full normalized name to the 2027 NCAA-source team directory **and** independently joined to the 2027 SportsDataverse Division I subdivision group membership, with exactly **32 distinct matched conference values**. If any are missing or extra due to source conventions, return `status="insufficient-coverage"`, list no invented field, and explain why. This is a strict double-source completeness gate, not individual tournament eligibility certification. Unknown division membership is not assumed D-I.

1. For each conference, pick its *highest projected Elo* from currently scored programs as an **AQ proxy**, not a championship pick or guaranteed autobid.
2. From remaining teams, pick **44 highest projected Elo** programs as hypothetical at-large proxies.
3. Rank the 76 total scenarios by current Elo strength and show 16 more near-cutline programs from the at-large pool.
4. If fewer than 76 unique teams remain, fail instead of fabricating entrants or seeds.
5. Display their games/wins/losses and small-sample indicator. With fewer than 5 games strength is highly provisional.

## Seed tier ranges

NCAA seed positions and play-in pairings depend on actual committee decisions, which are not available until March 14, 2027. The UI uses **illustrative, uncalibrated strength tiers**, not committee seed probabilities:

```text
nominal_tier = clamp(1,16, ceil(power_position / 4))
sample_spread = 5 if <5 games else 3 if <15 games else 2
strength_tier_range = [max(1,nominal-spread), min(16,nominal+spread)]
```

These are **not actual tournament seeds** and are not used to fill the verified 76-team bracket simulator. A hypothetical ranking of 76 teams must not be translated directly into seeded four-region matchups without real source slots.

## Limitations

- NCAA-source conference membership alone does not prove Division I membership; the second 2027 subdivision source must affirm D-I. Even both matches do not independently prove a team is eligible for the postseason.
- Elo conference leader is not an official regular-season/tournament conference champion.
- Power-only at-large ranking is not an NCAA NET ranking, quadrant resume, selection committee model or bid probability.
- First-half-November samples can be small and source incomplete. Actual 2027 bracket is not yet selected.
- No historical evaluation of watchlist selection/seed placement has been established. Accuracy claims are therefore prohibited.

The status card shows conference match coverage and permits users to inspect an unavailable field rather than hallucinate one. The title "Field Watch" is intentionally distinct from the source-derived historical Bracket Lab.

## Future scientifically valid upgrade

Build a validated NCAA eligibility/NET/team-ID source, retrieve past selection results and committee resume features **as-of Selection Sunday**, establish longitudinal crosswalks, and backtest which teams and seeds the model predicts out of time. Only then report candidate bid probabilities or predicted official seed placements.

## Independent subdivision source

Selection `eligible` now requires `divisionIConfirmed is True` from `forecast.division` as well as `conferenceVerified` from `forecast.reference`. SportsDataverse [2027 team group seasons](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/mbb_groups) identifies Division I with an explicit season-specific subdivision `group_id`. When source names do not match exactly or group data is unavailable, **the field gate remains closed**. See [identity and conferences](identity-and-conferences.md) for the three-way D-I/other/unknown semantics.

### Cross-provider alias validation

The group lineage uses ESPN team IDs while our schedule uses stats.ncaa.org school names. An exact score-name to ESPN mascot-name match can be zero even when both data sources are correct. `mbb_team_aliases.csv` supplies **date-validated, provider-published NCAA school-name → ESPN group-team ID links**. The D-I group check accepts these source-authored links, but no ambiguous, expired or fuzzy school join. Coverage and the watchlist gate are recomputed from actual imported results; until sufficiently many programs have both proofs, the site stays in its conservative insufficient-coverage state.

## Production fix: group by season-2027 conference IDs

The public source bundle currently has **32 verified D-I conferenceGroupIds** but only **31 NCAA conference display-name strings**. Grouping by `conference` text was needlessly lossy and kept the field in `insufficient-coverage`. The correction requires `divisionConferenceGroupId` assigned by the verified season-2027 D-I group membership source and keys `by_conference` by that explicit ID. Team cards continue to show NCAA human-readable labels, with source group IDs available for audit. A simulation with 32 unique group IDs and 31 shared display labels remains eligible for an **unofficial** 76-team power watchlist. No missing league is guessed or created.

Tests explicitly verify the 32-ID/31-label case, gate absent groups, require D-I status and preserve exactly 32 conference-proxy plus 44 strength-based at-large candidates. This change does not predict conference tournament winners or official bids.


## v0.8 explicitly hypothetical neutral matchup and upset lens

Field Watch now lets a user compare a selected provisional power-list program against any other source-linked provisional field or bubble candidate. The lens shows two-sided *neutral-court Elo strength* probabilities and the chance the **lower-rated** side wins that hypothetical match. It never asserts a real tournament pairing, NCAA selection/seed odds, automatic-bid qualification, or a bracket path. Existing 32 source-conference coverage and individual D-I identity requirements remain required for displaying the 76-team power-only watchlist. Real fixtures and the reason for each regular-season prediction belong to [Game Center](game-center.md).


## December 5: probabilistic field and title scenarios

The original power-only watchlist remains available. A separate optional
field-scenarios-v1 report requires an exact current source stamp, identical
team IDs and game counts, the historically checked pinned responsive Elo
configuration, 32 verified group IDs, and at least 76 D-I linked candidates.
No official eligibility is inferred from membership.

Each of 4,000 reproducible scenarios draws one persistent team power shock
(Normal SD 55 Elo) and a separate resume score shock (SD 35 Elo). Each source
conference is represented by a simplified all-member neutral knockout,
power-seeded with byes. Winners take exactly 32 proxy automatic slots.
Among remaining teams, 44 are selected by shocked power plus a resume
adjustment. The latter is 160 times the observed D-I wins above the expected
wins of a 60th-ranked responsive-power reference against those same current
opponents, divided by D-I games plus eight. This is a descriptive as-of
snapshot, not the NCAA's wins-above-bubble metric or a learned committee model.
Non-D-I and unverified opponents are excluded from resume calculations.

The lowest-scoring 12 AQs and 12 at-large teams are paired within their
respective categories into six slots each, reflecting the NCAA 2027 Opening
Round format (https://www.ncaa.org/championships/march-madness/selections-101/division-i-mens-basketball-championship/).
The 64 combined seed slots are sorted by average score and placed in a
synthetic serpentine four-region bracket. One neutral tournament is simulated
per scenario, with W-X/Y-Z semifinal crossover. Title and Final Four counts
are unconditional, integrating selection, persistent strength uncertainty
and bracket/game randomness. Conditional title counts use selection as the
denominator; seed percentiles are conditional on entry. The illustrative
deterministic field is not the most likely joint field or an actual bracket.

All frequencies are conditional on model assumptions and observed source
coverage, not calibrated committee probabilities. No remaining schedule,
official conference bracket, geographic/rematch constraints, eligibility
certification or future injuries are inferred. Fixed noise parameters need
historical calibration. A team with zero sampled titles is not impossible.
Production picks and archives are untouched. If the source contract fails,
the optional report is withheld and the original watchlist still functions.

Tests exercise exact field, category, Opening Round, Final Four and
championship mass; group-level AQ conservation, deterministic replay, resume
quality, missing group and stale source rejection, and actual-source smoke.


## Historical selection and seeding walk-forward benchmark

The selection backtest uses the existing pinned Kaggle compact scores and
official-field seed labels together with a separately pinned historical
conference-membership CSV (same Kaggle MTeams blob verified in both mirrors).
Every season from 2011–2025, excluding canceled 2020, must have all 68
seeded teams matched. No guessed names or automatic/at-large labels.
Features use only games through the cutoff (day 35, 85, 132); day 132 is
a Selection Sunday retrospective nowcast, not a December forecast.
All teams in the corresponding season membership enter the candidate
cohort, including teams with no games yet. Missing identity fails closed.

For each of 2019 and 2021–2025, models are fitted on earlier seasons
only, independently at each horizon. A regularized logistic model
predicts whole-field inclusion from neutral margin-aware Elo alone or
from Elo, shrunk win rate, opponent strength, quality wins/bad losses,
wins above reference, conference strength, intra-conference position and
sample size. Features are standardized on training rows only. A common
intercept is adjusted so the sum of inclusion probabilities equals the
known historical 68-slot field size; this uses no individual test labels.
Ridge regression estimates seed number conditional on actual selection,
trained exclusively on selected teams from earlier seasons. Reported
seed MAE evaluates all actual entrants (including those missed by top-68),
not just correctly selected teams. Top-68 field overlap, Brier, log loss,
ECE, conditional seed MAE and within-one-seed rate are shown by horizon
and held-out year. No tournament game outcomes enter the features.

This is a historical whole-field benchmark, NOT a model of automatic vs
at-large qualification or a proof that the 2027 76-team projection is
calibrated. The transfer from neutral compact-score Elo to live responsive
Elo, the new field size, eligibility changes and early-season uncertainty
require independent validation before altering the live scenario model.
No forecast or official seed is changed. The dedicated workflow checks
actual data and records the source digests.


## Exact-horizon learned 2027 field challenger

The transfer module reconstructs the very same neutral margin-aware
score-only features used in the historical selection benchmark, using
current scores only between season-member teams with verified D-I and
conference-group identity. Calendar day zero is March 14, 2027 minus
132 days. The current date determines the exact training horizon, not
one of the three coarse historical display horizons. It checks six
prior-year-only historical folds at that exact cutoff, and withholds
the report if Brier, log loss, four positive seasons and seed MAE gates
are not met. The final transfer fit uses all 14 complete 2011–2025
seasons except canceled 2020. The original source hashes are rechecked.

Two distinct outputs are deliberately not conflated:
* Logistic whole-field propensity: the same logits receive separate
  intercept adjustments to sum to 68 and 76. This is an expansion
  sensitivity experiment, not evidence of calibrated individual 2027 odds.
* Joint field/title scenarios: 32 neutral conference knockout proxy
  champions, 44 remaining teams by learned whole-field logit plus
  unit-scale Gumbel noise. This reuse of whole-field logits is NOT an
  estimated conditional at-large probability. Conditional historical
  seed predictions are perturbed with historical out-of-fold residuals
  and used to order the 64 synthetic slots. The prior engine's 12 Opening
  Round slots and crossover assumptions remain; responsive Elo with
  persistent 55-point SD is used only for simulated game outcomes.

The same-source original field-scenarios-v1 report is required for
comparison. Simulation draws are not paired; changes are descriptive,
not a significance test. The Field Watch challenger reports both
whole-field scores and joint field/title frequencies and seed scenarios.
The 76-team transfer, eligibility and bid allocation remain unvalidated.
Production game predictions, historical reports and existing field
scenario model are not replaced. No new navigation tab.


## Remaining-season scenario challenger

The optional ESPN schedule importer requests three-day windows (four
parallel workers, bounded responses) after the current Eastern date and
through March 13. Only explicit scheduled regular-season events with a
known home/away pair, independently linked unique ESPN IDs, boolean
neutral venue and a future UTC start are accepted. Conflicting event IDs
and ambiguous same-day matchups are withheld. Tournament-note games are
excluded because the conference tournament is modeled separately. A
date retrieval rate of at least 95%, at least 80% of linked candidates
with a horizon-dependent minimum number of games, and near-end horizon
coverage are required. These are minimum signal checks, not completeness
guarantees. Unlisted games, the current day and unknown opponents are
never filled with fabricated fixtures.

In each of 1,000 reproducible scenarios a persistent 55-Elo team shock
initializes responsive strength. Logistic margin noise has the same
winner-sign probability as neutral Elo with an assumed 55-point home
adjustment. All games on the same date use frozen state; an approximate
bounded zero-sum K=18 update evolves responsive power (not a full
possession-aware Elo 3.1 replay). A separate neutral K=24 margin-aware
compact score state uses the identical update and feature transform as
the historical selection model. Future games and ratings are simulated
only in memory; score pairs are synthetic margin carriers, not predicted
box scores. Observed and simulated verified intra-league results seed
simplified conference knockout brackets by win rate, then strength.
The selection-day historical model is checked on earlier seasons and
refitted on complete 2011–2025 labels; its learned whole-field logits
are reused as an unvalidated at-large proxy. Historical seed residuals
supply seed-order uncertainty. Exactly 32 automatic, 44 at-large,
12 Opening Round games and one national champion are conserved.

The UI reports remaining wins, projected D-I wins and league records,
scenario seed ranges and selection/title frequency alongside the
source-aligned current-resume challenger. The calendar coverage report
remains visible even when the model is withheld. No official standings,
complete future schedule, calibrated 76-team bids or real future
results are claimed. Simulation assumptions (margin scale, home
advantage, update K, strength drift, league seeding) still need
historical end-to-end testing. Neither the production game predictor
nor the existing current-resume projections or public archive changes.

The initial ESPN range retrieval returned zero successful windows. A bounded single-day scoreboard fallback now retries failed/empty three-day windows, using the same identity checks and coverage gate. Retrieval counts distinguish successful date requests from actual usable fixtures; empty dates do not imply a complete schedule.
