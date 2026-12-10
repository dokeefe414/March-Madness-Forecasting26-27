# NCAA tournament context backtest

The benchmark scores all 67 completed men's NCAA tournament games in each season from 2023 through 2026, including the First Four. Each fold fits on all earlier tournaments starting with 2022 (67, 134, 201 and 268 training games). The 2021 boxes supply prior player histories for 2022. These are retrospective forecasts reconstructed from season extracts. Corrections made after games can appear in the source.

## Replay and inputs

* Tournament identity requires ESPN postseason type 3, tournament ID 22, an NCAA men's championship headline and a validated final. The run checks D-I membership and exactly 67 distinct games each season. Other completed schedule games contribute earlier team history.
* The baseline replays the production score-margin Elo engine on historical ESPN D-I matchups. It resets each season, freezes ratings before each game date, and follows the live updater's designated-home convention. The forecast uses the two pregame ratings rounded to one decimal, with a 65-point home adjustment only for games listed as non-neutral. These probabilities reconstruct the Elo method on a historical feed and are distinct from archived live picks.
* Conference strength uses the difference in the conferences' shrunk mean skill before game day, scaled per 100 rating points. Both participants are excluded from the conference means.
* Prior venue history compares arena and state changes across each team's two most recent earlier game dates. Missing locations and multiple appearances on one date can withhold a feature. The target arena is never used in this comparison.
* Rotation uses the existing eight player-profile variables based on earlier accepted boxes and previous-season production. Historical integration validates date, identity and score alignment. A target's score is the label. Its player box supplies no pregame feature.
* Each challenger uses the frozen Elo log odds plus a fitted linear correction without an intercept. The same ridge penalty (0.04) applies in every fold. Each variant trains on earlier tournaments with its required features. Missing inputs on a scored game fall back to Elo. All models score identical games.

## Results

| Variant | Covered games | Brier | Log loss |
| --- | ---: | ---: | ---: |
| Elo | 268 | 0.22009 | 0.62999 |
| Conference strength | 268 | 0.19421 | 0.57109 |
| Prior venue changes | 268 | 0.21882 | 0.62772 |
| Rotation | 268 | 0.21972 | 0.62906 |
| Combined | 268 | 0.19584 | 0.57397 |

Conference strength improved Brier in all four held-out tournaments. The separate venue and rotation variants each scored worse than Elo in at least one year. Four completed tournaments provide limited evidence about future years. The results describe individual game probabilities and do not estimate championship odds.

## Reproduction

From the repository root, install the pinned Parquet dependency and rebuild the aggregate report displayed in the Model Lab.

```sh
python -m pip install -r research/requirements-player.txt
PYTHONPATH=research python -m forecast.tournament_context
```

The command verifies the pinned schedule, player, group and membership file digests. Use `--data-dir` for a verified local cache or `--out` for a different report path.

## Prospective 2027 comparison

The pregame archive applies the conference-only correction fitted on all 335 games from 2022–26. It records a separate probability alongside baseline Elo when both teams match verified current ESPN identities and D-I conference groups. Conference means exclude the two participants and require four other members with four earlier games each. The live skill filter uses the current accepted score ledger and updates only from dates strictly before the fixture's Eastern date. Its data coverage can differ from the historical ESPN extracts.

Accuracy & Picks reports Brier and log loss on the same independently settled original predictions. Tournament games require an explicit championship headline and postseason designation at capture. Other fixtures measure transfer to a broader schedule. Later captures cannot add a missing model to an event's original pick.
