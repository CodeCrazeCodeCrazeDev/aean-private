# DCA-01 planner defect register + sensitivity reversal [MEASURED 2026-12-04]

## PD1 — unvisited-zero-score selection defect: CONFIRMED, reproduced

puct_plan final scores: W/max(1,N) manufactures exactly 0.0 for every
unvisited candidate. With 11 candidates and n_sims=8, >=3 candidates are
structurally unvisited (prior concentration makes it worse). Reproduced
on an ordinary mid-game state: 8/11 candidates evaluated ALL negative
(-0.46..-0.49), 3 unvisited at artificial 0.0 — the SELECTED action was
an unevaluated candidate with no value estimate at all. Because the
ranker's value structure is broadly negative, this is not an edge case:
the historical planner systematically preferred unevaluated actions.

## PD2 — escalation dropped by caller: CONFIRMED

the escalate flag fired on the reproduced case ("visit margin 0") but
core.decide() returns only (action, params) — the flag never reaches
any enforcement path in the experimental harness. Requirement:
escalation must be enforced by the appropriate caller (open).

## PD3 — consequence: the SCLA-01 constant-action collapse is EXPLAINED
as a selection artifact, not a computational limitation

historical planner on 6 stratified probes: action 1 everywhere (both
transitions) — exact reproduction of the collapse. Corrected
(coverage-aware, unvisited ineligible) planner at the SAME n_sims=8:
neural-vs-persistence divergence 0.833 with state-dependent actions
{4,7,8} — the world model is strongly decision-relevant at the deployed
budget after all.

## REVERSAL of SCLA-01 architectural-bottleneck verdict (docs 26/28)

the bottleneck was correctable planner-selection defect, not inherent
compute insufficiency. Docs 26/28 retained for provenance with this
correction. Consequences:
- world-model content matters at deployed budgets (measured)
- continual-learning demotion rationale invalidated (but training
  remains suspended per directive — independent grounds)
- the A-F comparison's prerequisite changes: any future learning
  experiment must use the corrected planner
- the s32 sensitivity in the original scan is reinterpreted: more sims
  -> more candidates actually evaluated -> fewer artificial zeros win

## Correction implementation

isolated opt-in: puct_plan.coverage_aware=True makes unvisited
candidates ineligible (score -inf); default preserves historical
behavior bitwise. NOT yet economic-qualified: divergence is not value.
Next: correctness tests + decision-compute economic comparison.
