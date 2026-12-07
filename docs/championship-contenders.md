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
