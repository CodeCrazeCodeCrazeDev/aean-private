# Next steps handoff (2026-12-02) — read first if resuming

## In flight
`python scripts/imagination_audit_probe.py` training in background; writes
`data/imagination_audit_v1.json` when done (~40 min total). It audits the
ADOPTED clean-stack configuration (reset-filtered training data, manual_seed 1001,
canonical pricevar pipeline) — measuring how often imagined transitions violate
validated ontology hard constraints (month increment, equity monotone/action-exclusive,
team action-exclusive, bounds), overall and per depth step.

## Decision rules for the audit verdict
- violation_rate low (<5%) and flat across depth: large tom returns (+18.39 s5)
  plausibly genuine compounding; superiority case strengthens. Next: close the
  residual both-regime survival deficit (−0.11 vs rules, concentrated in hostile
  seed s6 where rules also degrades) — candidate: hostile-world stratified training data.
- violations concentrated at depth (esp. equity/team action-exclusivity):
  exploitation channel localized — the planner rides constraint-free drift.
  Candidate repair: ontology-constrained imagination (project/penalize violating
  imagined transitions inside PUCT rollout scoring) — measure single-variable.
- mixed/inconclusive: per-field violation breakdown points at the worst field;
  check whether that field's structural equation kind is identity/causal/behavioral.

## State of the campaign (all committed, branch devin/mdp-implementation-ucr)
- CLEAN-STACK is the adopted configuration: `drop_reset_transients` on all training
  ingestion; verdicts in `docs/development/UNIFIED_ARCHITECTURE.md` (final section)
  and `docs/PLAN_STATUS.md` (last rows). unified_superior NOT yet claimable.
- Ontology: ontology/economic_ontology_v1.json (v2 source-validated),
  ontology/validate.py, ontology/imagination_audit.py; tests green.
- Frozen instance-1 rows for pairing: `data/k3loop_selected_artifact_test_v1.json`;
  clean-stack rows: `data/k3loop_cleanstack_confirm_v1.json`.
- Pre-existing baseline failures in full suite are documented in
  docs/development/REGRESSION_CLASSIFICATION.md — do not mask them.

## AUDIT RESULT (2026-12-02) `[MEASURED]` — preliminary, magnitude-blind
`data/imagination_audit_v1.json`: 144 imagined transitions (12 eps x 12 steps,
random actions, clean-stack core). Violations at strict tolerance: month 143/144,
equity_only_on_raise 129/144, team_only_on_hirefire 114/144, equity_nonincreasing 33/144.
INTERPRETATION LIMIT: tol 1e-4 conflates noise-floor with structural drift — equity/team
deltas in reality are exactly zero off-mechanism, so any prediction noise violates.
The month result is the diagnostic one: even the deterministic clock is not advanced
exactly (tol 5%), meaning MSE training spreads loss across fields and exact constraints
are never enforced — consistent with the architecture's softmax-expert continuous deltas.
REQUIRED FOLLOW-UP: magnitude-aware audit — record violation magnitudes, separate
noise-floor (<1e-3 normalized) from macroscopic drift; only macroscopic drift on
exploited fields (customers/revenue/cash) indicates planner exploitation. Then decide:
ontology-constrained imagination (hard-clamp exact constraints in next_cont: month
exactly +1/scale, equity freeze off-raise, team freeze off-hire/fire) is a cheap,
principled repair candidate — the constraints are validated exact, so enforcing them
cannot hurt honest dynamics; single-variable paired confirm would measure it.


## ONTOCONSTR VERDICT + decomposition in flight (2026-12-02) `[MEASURED]`
Full-bundle constraint ELIMINATED per preregistered rule: citizens 0.89->0.67,
both 0.78->0.67 (seeds 5-7 paired vs cleanstack), though fast regimes preserved
with honest returns (tom +1.05 vs exploit-inflated +6.52, still 2x rules).
Decomposition running: `scripts/k3loop_ocdecomp_confirm.py` — constraints
{equity,team} only, month unconstrained, writes `data/k3loop_ocdecomp_confirm_v1.json`.
- if slow-regime survival restored to cleanstack levels: adopt {equity,team}
  (noise suppression without horizon interference); aging-composition hypothesis confirmed
- if degradation persists: constraints interact destructively regardless; freeze the
  ontology's role to audit/measurement (not imagination control) and pursue the
  investor-rejection identification repair instead (raise-varied successful-manifold
  data — the analog of the price-elasticity repair, avoiding the rescue-manifold
  experiment's failure-heavy contamination by keeping episodes on the success manifold)
NOTE: clean-stack both-deficit is concentrated entirely in hostile seed s6 where
rules also degrades (0.67); s5/s7 both were 1.00/1.00 — the residual gap is at the
power limit of n=9 paired measurement.
