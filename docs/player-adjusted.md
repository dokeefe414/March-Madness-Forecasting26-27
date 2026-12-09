# Player-adjusted team strength benchmark

Use ESPN player and schedule assets (2021–26), exact ESPN game/date/team and
both-score join, completed final status. Stable athlete IDs; no name matching.
Provider SHA-256 required when available; older assets with missing digest use
release asset ID/byte count checks and record computed SHA-256 for subsequent
pinning. This is a separate provider-aligned historical cohort, not a direct
Kaggle or DI-only benchmark. No roster or injury inference.

Strong prior state-space score control (masked past venue), then team-only
offset correction from earlier accepted player-box team aggregates. Fit on
2022–23, choose regularization and blend on 2024, evaluate 2025–26. Add
observed prior-date player features to the fixed team control: returning,
incoming, unknown/ambiguous minutes, prior rotation represented, top-three
concentration, previous scoring and coverage. Three earlier box games per
side required. Same-day games are withheld; no actual target-game rotation.
No extrapolation to opening-day rosters. Both candidates see identical
fixtures, zero weight allowed. Brier gain >=.001, positive date-block lower
bound, non-worse log loss, ECE tolerance .005 and improvement both holdouts.
Historical screen only, no promotion, live receipt or production changes.

Run `PYTHONPATH=research python -m forecast.player_adjusted --out research/outputs/player-adjusted.json` with pinned pyarrow from requirements-player.txt.
Dedicated CI publishes actual source evidence; Model Lab shows the benchmark
when present. Older source hashes need pinning after the first run.

Reconciliation (December 8): older assets without publisher digests now require the exact SHA-256 observed during the successful December 7 benchmark. The report distinguishes pinned bytes from provider-published digest metadata. Historical gain .000250 Brier, below the incremental gate; no promotion.
