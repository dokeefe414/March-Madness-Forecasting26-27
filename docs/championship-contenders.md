# Historical championship contender screen

Two views of the same stage-matched profiles: (1) descriptive envelope of
every 2003–2025 champion (exclude 2020, no tournament; 2026 main-draw-only
supplement not included); (2) smallest average candidate pool from a fixed
rank/win-rate/margin grid that retains all 2003–12 champions, evaluated
without retuning on 2013–25. Report every held-out exception. The first is
by construction, not independent predictive evidence.

Historical season cutoff = first recorded regular-season day + elapsed
days in current D-I score source, capped at day 132. Score-only masked
state-space BASE replay, same in both eras; ranks among programs with
at least four games, competition ties included. Current games require
both teams' source-confirmed D-I membership; unverified teams excluded
and counted, not eliminated. Raw win rate and mean scoring margin are
D-I-only. Historical compact source represents D-I matchups. No current
team-name join to Kaggle. Strict source stamp, count, date and IDs.
No true tournament eligibility, seeds, AP/NET or KenPom claims. Candidate
rank differs from displayed Elo 3.0. No absolute elimination or title
odds. Current list can change as the season progresses.

Run `PYTHONPATH=research python -m forecast.championship_contenders --ratings web/public/current/2027.json --games web/public/current/2027-games.json --out web/public/current/championship-contenders.json`.
Visible on 2027 Pulse and Field Watch. Production and immutable ledger
unchanged.

## Expanded efficiency screen

2021 contains 66 played games (one no-contest); exact season-specific counts required. Add native box-derived estimated possessions using identical historical/current formula, ridge-adjusted offense and points allowed per 100 possessions, net and schedule proxy ranks. Four boxes and 80% coverage required, no imputation. Descriptive champion envelope and development-only grid retain all development champions; compare additional shortlist reduction and holdout exceptions. Missing teams unassessed. AP not added because no validated stage-dated historical archive. Not KenPom or official NET/SOS.

## Partial box coverage and scoring milestones

When at least 20 of 22 champions and 9 development champions have supported box profiles, publish the covered-champion screen with every missing champion explicit; no claims of 22/22 efficiency coverage. Test top-20 offense AND defense descriptively. Separate pinned 2025–27 ESPN PBP audit tests scoring 40 before allowing 30: complete nondecreasing scoring sequence, no jumps over three, exact final and event/team/date verification. Historical 2025/26 championship identity and score cross-check; current independently settled D-I first picks only. Historical schedule includes non-DI, two champions insufficient for a rule. Existing dated current AP poll snapshot shown, no historical AP filter. Source for possible future dated AP archive: https://www.collegepollarchive.com/ .

## Team checklist and weekly trajectory

Each assessed team exposes separate structured pass/fail/unassessed checks for all active historical/development base and advanced rules. Counts are not title probabilities. Signed gaps use ranking places, percentage points or raw scoring margin, never aggregate incompatible units. A missing box profile remains unassessed; a disabled requirement is omitted, not automatically passed. The interface allows independent team search, clickable shortlist team names and a per-requirement trajectory.

Weekly checkpoints start at elapsed day 21, include the latest source date, and reconstruct from current accepted score/box rows truncated at the checkpoint; historical thresholds are re-estimated at each corresponding stage. Omitted checkpoints are explained. Current source membership is reused, so this is a retrospective replay, not an immutable original publication. The latest checkpoint is exactly the current checklist. No forecast archives or production models change.

## Championship stock watch

Compare prior accepted game date, prior weekly checkpoint and earlier first-published source-date captures separately. Counterfactual metric-only and threshold-only status reveals whether either change is sufficient or both are needed; not causal attribution. Relative ranks depend on the field. Newly assessed and lost assessment are distinct from entries/exits. Capture only after successful Pages deployment, separate scoped write job, first source date wins. No backfill or overwrite; interrupted captures may leave gaps. No forecast ledger or production model changes.

## Empirical championship tiers

A predeclared monotone weight grid combines power rank, win rate, capped raw margin and optional offense/defense/net efficiency ranks. Select weights on 2003–12 by equally weighted champion and Final Four percentile rank loss, penalize missing outcome teams. Choose increasing top-rank boundaries on development for cumulative title/Final Four capture targets 60/35%, 90/65%, 100/85%; report unattainable targets. Evaluate 2013–25 excluding 2020 independently of selection. Final Four identity from two semifinal games and final winner identities. 2013 Louisville follows on-court results (title vacated). Four tiers and separate unassessed status; display held-out observed team-season frequencies, cumulative capture, rank-only same-cohort comparison and season breakdown. Not individualized probabilities, no seed leakage or production changes. Includes non-tournament D-I teams. Only 12 holdout seasons; thresholds stage-specific.

## Championship DNA

Compare same-stage normalized power rank, win rate, raw margin and optional offense/defense/net ranks using fixed-scale weighted RMS distance. Development leave-one-season-out selects weights, 1/3 neighbors and similarity blend (0–100%) by champion/Final Four rank loss. Holdout references only development champions, not its own or future results. Compare rank-only and pure similarity on identical eligible cohorts. Current display's descriptive nearest three uses all covered historical champions and is explicitly separate from the development-library rankings. Missing boxes unassessed, no title odds or production changes. 2013 Louisville on-court result later vacated.

## Championship path difficulty

Exact neutral-game bracket dynamic programming on the timestamp-matched illustrative 76-team field and fixed responsive Elo. Each disjoint subtree winner distribution yields unconditional advancement and conditional opponent mixtures. Verify title/Final Four mass and product of conditional wins. Compare 160 seeded alternative region allocations by permuting intact slots within seed lines; preserve opening pairs, teams, seeds, strengths, and W-X/Y-Z semifinal pairing convention. Draw advantage = illustrative conditional probability minus alternative mean; sampled 10–90% spread measures assignment variability, not uncertainty intervals. Not actual committee draw or unconditional championship probability; no remaining season/strength noise. Missing field teams unassessed, not eliminated. No production changes.

## Matchup vulnerability

Masked venue, prior-date opponent-adjusted matchup features from the existing context pipeline. Fit a six-term additive control on 2017–18, then interaction-only offset with six terms; choose blend on 2019 neutral games, evaluate 2021–25 neutral games and all venues. Require neutral gain >=.0005, positive date-block lower bound, nonworse log loss, ECE within .005, positive gains in 4/5 seasons. No automatic promotion; gate failure uses zero interaction weight in current hardest-opponent display. Separately show full exploratory style penalties and benefits relative to additive, with signed log-odds components. Current source and prior identity verified; min four boxes and 75% coverage, projected field only. No injuries, tactical causal claims, actual shot quality/perimeter defense, path probability or production changes. Historical and live source scales differ; no prospective validation.

## Championship confidence index

All assessed teams remain in a common cohort. Six bounded component qualities: power, win/margin ranks, efficiency ranks, proportion of development champion requirements met, nearest-three champion analog rank and recent last-five D-I game margin rank (ties on boundary date included). Missing efficiency uses power fallback and base profile/DNA; not a forced exclusion. Fixed convex weight grid, leave-one-development-season-out reference rules and champion library, later seasons never tune weights. Holdout champion/Final Four percentile rank loss compared to all-team power-only. Gate: gain >=.001, positive season-block interval lower bound, >=7/12 improving seasons and nonworse top-50 title capture. If not passed, effective index stays power-only and selected challenger available separately. No statistical independence claim across component families; previously explored holdouts, no prospective proof. Projected path and hardest opponent displayed as context only when exact date/source match, no comparable historical bracket projection to justify weight. Index not title probability. No forecast or archive updates.

## Championship probability calibration research

One title per season, all assessed D-I teams, normalized rank softmax/uniform floor control versus rating softmax with optional bounded win/margin and efficiency modifiers. Prespecified grid, selection by champion log loss on 2003–12, untouched-by-selection 2013–25 (excluding 2020). Categorical Brier is the sum of squared errors across team probabilities, not binary game Brier. Report reliability bins, expected/actual title counts, season-paired bootstrap, top-rank capture; gate gain >=.02, positive lower bound, nonworse Brier and >=7/12 improving seasons. Failure retains rank control. 250 development-season resamples reselect parameters within effective family; ranges measure parameter sensitivity only. Uniform floor preserves nonzero estimates; missing box profile uses power percentile. Conditional on assessed cohort containing champion; historical data covers every sampled champion, not a guarantee. No tournament seeds, field outcomes or future results in stage model. Existing fixed synthetic bracket conditional title/draw ranges displayed separately when source-matched, no probability blending. Small previously examined holdouts, no prospective calibration proof. No production/ledger changes.

## Championship Center navigation

Primary workspace `?view=championship` replaces duplicate long research stacks on Pulse and Field Watch with shortcuts. Five views: Leaderboard (title probability), Historical fit (rules, individual checklist, weekly trajectory, tiers and historical evidence), Scouting (DNA and vulnerability), Tournament path, Movement & research (stock watch, confidence and scoring milestone/AP evidence). Shared selected team ID persists across views and refresh via `champTeam`, selected view via `champPanel`; invalid IDs fall back to first assessed team and invalid view defaults to leaderboard. Child panels retain source-stamp gating and only active view mounts. No backend model or forecast archive changes. Browser fixture covers selection, deep links, lazy loading and overflow; existing historical navigation retained.
