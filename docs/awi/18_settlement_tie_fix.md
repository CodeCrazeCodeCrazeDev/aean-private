# Settlement evidence gate fix — 11 November 2026

Implemented change: the scanner defers when two delays fit equally well, including exact zero residuals. It also defers near ties within 20% of the best error (inclusive), rounding-sized differences, and fewer than three usable transitions. A no-delay candidate tied with other delays also defers. A unique supported positive delay still returns a research promotion recommendation; it does not grant execution authority or establish causal truth.

Rounding tolerance is 64 times machine epsilon times the observed inflow/revenue scale. This preserves behavior under ordinary unit rescaling and avoids a fixed currency-dependent absolute epsilon. The three-transition floor is a basic evidence requirement, not statistical confidence or proof of independent observations. The existing record format does not identify independent experiments; that remains a limitation.

Invalid grammar limits, incomplete histories and nonfinite evidence fail closed. Proposed lag remains diagnostic even when the decision is defer. Callers must check `decided == 'promote'`; the existing v1/v2/v3 composition scripts already do. A decision reason is now recorded separately from provenance. The price-latency scanner is unchanged.

Validation: 37 targeted tests passed across scanner edge cases and AWI v1/v2/v3 regressions. Coverage includes empty and excluded evidence, one/two observations, exact-zero and positive ties, near ties and the 20% boundary, roundoff, unit rescaling, all-zero evidence, unique no-delay rejection, clear positive-delay recovery and input-order invariance. Existing GRU/rollout tests retain their synthetic scope.

The first run exposed one older test that demanded promotion of delay 5 even though delays 5 and 6 both had roundoff-sized residuals. Its assertion now requires deferral; an independent synthetic history where delay 5 is distinguishable still must promote. The initial failed test report is retained in the staging workspace. No benchmark outcome was rewritten to hide the change.

Before edits, the repository's evaluation-track freeze pinned ten existing checkpoints and a ridge baseline in an isolated prechange directory. The frozen qualification-v2 delivery was hash-verified and pinned separately. No v2 files, prior results or checkpoint weights are changed by this fix. No production promotion, external messaging or new spending occurred.

The next actuator-saturation experiment is prepared separately under the shared workspace's `awi-saturation-prep` folder. It includes a simulator, discrimination tests, frozen fresh case specifications and a protocol. Its final comparison runner and evaluation remain pending. The v2 fixed-history ridge remains the default; no new architecture is promoted.
