# Shared current-season power rankings

Teams and 2027 Pulse now use the same display-only resolver and the same `current/2027.json` and `current/elo-v3-teams.json` assets. The latter must have the correct schema, season, model, source retrieval timestamp, matching cutoff when supplied, identical team identity set, finite ratings, and a unique contiguous descending rank sequence. Invalid or missing research assets cause an atomic, clearly labeled original game-aware Elo fallback on both pages; no mixture of ratings.

The resolver retains original `rating`, `projectedRating`, `rank`, game history, and all model inputs unchanged. Display-only `displayRating` and `displayRank` drive both boards. Original game-aware matchup scenarios on Pulse still use the original inputs. Original Elo and Elo 2.0 comparisons remain in Model Lab; published picks, bracket predictions, prediction snapshots, and promotion policy are unchanged. The original game-by-game curve and change metrics are explicitly labeled. Independent page visits retrieve current published artifacts; a new deployment between visits may advance the source date.

Browser regression: `cd web && npm run test:e2e -- --grep "Teams and Pulse share"`. The test deliberately reverses original versus Elo 3.0 rank order, checks both pages, checks original-model scenario probability and verifies stale asset fallback.
