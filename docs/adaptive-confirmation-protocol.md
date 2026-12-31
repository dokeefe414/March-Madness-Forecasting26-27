# Prospective test of adaptive versus fixed State-Space

Registered December 31, 2026, before January fixtures qualify. The existing December 8 adaptive-versus-production review continues under its original rules. This test asks whether adapting process variance improves forecasts over the otherwise identical fixed filter. Both probabilities already enter the immutable pregame archive.

## Eligible observations

Count each ESPN event once using its earliest timestamped forecast. Require an explicitly listed non-neutral venue, both filter probabilities in that capture, the 15-minute pregame buffer, and the exact independently verified ESPN final and matching NCAA score. Both the first capture and the Eastern result date must fall in January or February 2027. This excludes December captures of January games. Capture window is [2027-01-01 05:00 UTC, 2027-03-01 05:00 UTC). Accept settlement groups generated through 2027-03-08 05:00 UTC inclusive. Publish coverage while collecting. Release one comparison after that cutoff. Later settlements cannot change the decision.

## Decision

Use the existing review's eight requirements against the fixed filter. Require at least 150 games, 20 result dates, mean paired Brier gain of at least 0.002, and a positive lower endpoint of the existing 95% date-block bootstrap interval. Adaptive log loss must be at most fixed log loss. The ten-bin home-win ECE must be at most fixed ECE plus 0.01. Brier gain must stay positive after omitting each individual date and each team. Brier gain is fixed squared probability error minus adaptive squared probability error on the identical games. An insufficient sample closes as inconclusive. Failure is a reportable result. Passing supports a manual research review only. Any operational change requires a separate release decision.

The January/February games can also appear in the ongoing December review. The comparisons target different questions and overlap in events. This test concerns listed-home predictions and supplies no neutral-court or tournament validation.
