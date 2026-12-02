# Phase 1 no-training integrity check

Reuse the exact ND001 checkpoint, worlds and controls. Change only inference history to earlier executed simulator actions. Preserve prospective action conditioning in candidate lookahead. Test collisions between unrelated episode observations, a gated action that executes WAIT, and order independence from one shared simulator snapshot. This is an exposed-set diagnostic. A fixed training collector requires chronological executed-action records and must not reuse the legacy six-tuple history reconstruction. No model is trained in this phase.
