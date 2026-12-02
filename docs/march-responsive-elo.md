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
comparison. Model Lab shows these as a separate candidate, not a replacement
of the primary ranking. A subsequent decision can adopt a validated
candidate as the shared display ranking while leaving production alone.
