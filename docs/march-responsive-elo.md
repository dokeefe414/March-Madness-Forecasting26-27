# Responsive Elo 3.0 candidate

The displayed Elo 3.0 started all 2027 programs at 1500, applies a 24-point
hard efficiency cap, and scales down early-game Elo updates. This can favor
a weak-schedule unbeaten team over a stronger team with a difficult loss.
The new candidate is **not** a manual reranking of specific teams.

It uses verified prior-season identity and 55% carryover; stronger
prior-opponent schedule adjustment; smooth bounded, opponent-adjusted
efficiency; and a bounded zero-sum surprise-margin residual. K 24/36/48,
margin residual .2/.5, and efficiency cap 48/72 yield 12 candidates.
It can reduce a heavy favorite's rating after a narrow win. All previous
Elo 3.0 calls use the unchanged default.

2025 selects the minimum Brier configuration. The already-explored 2026
development check compares it on the same games against both neutral and
verified-prior Elo 3.0, requiring a positive lower date-block interval
and minimum improvement. Historical neutral venues are an assumption.
The current-season comparison is built with exact timestamp and team
identity matching, and shows old rank vs candidate for all teams. A model
must not be promoted merely because it ranks particular schools higher.
Production predictions and immutable first-pick archives are unchanged.

The dedicated workflow publishes the historical report and current team
comparison. Model Lab retains the comparison. The validated configuration (24, .5, 72, .55) is pinned as Elo 3.1 Responsive for DISPLAY ONLY on Teams and 2027 Pulse. Both require matching source timestamps, full exact team coverage, contiguous descending ranks, finite components and the historical gate; otherwise both fall back to original Elo 3.0, then original game-aware Elo. No public prediction is rewritten or promoted.

## Verified result

Run 46927873605 passed five targeted tests and checked 5,750 matched 2026 games. Responsive Brier .200371 vs verified-prior .204935 (gain .004564, CI [.003236,.005910]) and neutral .214868 (gain .014497). Current test snapshot (NCAA-only, no ESPN supplement): Illinois #25 -> #1, Duke #55 -> #14, Pittsburgh #1 -> #16, Texas St. #3 -> #22. These are outcomes, not targets; future source refreshes may change them. Historical performance is not prospective evidence.

## December 3: prospective forecasting challenger

The display configuration is now shared with a separate, immutable `marchResearch.responsiveElo` receipt. Each eligible game requires both team's verified historical priors and earlier-date matched possession data. The receipt stores config ID, source stamp, training cutoff, prior generation stamp, powers, temperature, venue adjustment and reproducible probability. The production probabilities and adaptive blend are unchanged. Earliest archived picks only; later-only captures are excluded. The forward report compares responsive Elo on matched verified events against production, original Elo 3.0, prior-aware Four Factors, the possession score model and optimized score model. Each comparison has its own denominator and date-block interval, and the Model Lab surfaces these without claiming a live gain before outcomes. Manual promotion review still requires the existing 150-game / 20-date evidence and calibration gates.
