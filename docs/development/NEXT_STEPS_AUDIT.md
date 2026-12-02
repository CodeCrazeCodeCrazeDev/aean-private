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
