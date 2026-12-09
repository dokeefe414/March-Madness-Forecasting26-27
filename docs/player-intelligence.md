# Player intelligence source and causal feature audit

Source: SportsDataverse hoopR ESPN-derived player box release,
https://github.com/sportsdataverse/hoopR-mbb-data and
https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/espn_mens_college_basketball_player_boxscores.
Pin 2025, 2026 and fixed 2027 Parquet asset SHA-256 and asset IDs; mutable
release replacements fail closed. Project uses ESPN athlete/team/game IDs,
not player name matching. Historical box data are postgame extracts and
do not prove data availability at a past capture. Current snapshot may
lag the score feed; report its actual last accepted game date.

Regular-season two-sided games only; validate unique athlete/team/game,
reciprocal opponent IDs, both final scores, player scoring arithmetic,
team point sums and plausible paired minutes. Reject invalid entire games.
Previous season must meet coverage/date floor. Update only after all
games of a date; current features require three prior accepted team games.
Prior-season positive-minute ownership determines returning, incoming,
unknown or ambiguous minute shares. Incoming is a prior-team difference,
not a verified transfer. Multi-team prior IDs remain ambiguous. Retained
prior team minutes measures representation in the observed current rotation,
not preseason roster continuity. Prior scoring per 40 is shrunk descriptive
scoring, not player efficiency/impact or a lineup estimate. Missing values
never represent injury. Team identities join only unique explicit ESPN IDs.

2026 historical prior-feature coverage and 2027 source-matched verified
first-pick descriptive segments are reported; production forecasts are
not refit. Date/ESPN event ID, unique team ID pair and both scores must
match original independently settled outcomes. Segments are descriptive,
not incremental forecast evidence. No true pregame lineup or timestamped
roster data; do not use future participation to infer opening-day roster.
Next step after source validation: source-aligned historical regular-season
benchmark with separate development/holdout years and fixed player model.

Run `python -m pip install -r research/requirements-player.txt`, then
`PYTHONPATH=research python -m forecast.player_intelligence --ratings web/public/current/2027.json --out web/public/research/player-intelligence.json`.
CI tests source coverage, chronological invariance and independent matching.
Optional Pages research does not alter production or the archive.

Active-season provider release is replaced as games arrive. Resolve the uniquely named current asset and require its publisher SHA-256, byte count, and expected URL; verify downloaded bytes and report asset ID/update time. Prior seasons stay fixed. A replacement during retrieval fails closed, not silently accepted.
