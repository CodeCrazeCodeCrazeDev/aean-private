# W2-01 entrepreneurial workflow audit [2026-12-04] [MEASURED]

## Key finding: the Gate-1 vertical slice EXISTS and OPERATES
venture_cycle.py CLI composes the full founder loop:
init -> evidence -> propose -> brief -> review -> artifact -> result -> report
with outcome_loop.py (prediction pairing, banding, reopen) and
sleep_cycle.py (belief consolidation) as the closing stages.

## Epistemic discipline verified in operation [MEASURED]
- proposal REJECTED without what-would-change/failure-modes/permissions (CLI enforced)
- result REJECTED without prior approval
- result REJECTED when observed_at predates proposal creation (date discipline)
- basis vocabulary enforced (observed/reported_by_source/inferred/simulated/proxy)
- external_actions: 0 throughout — draft-only by construction
- prediction error computed in report (predicted 0.15 vs realized 0.11 -> -0.04)
- outcome_loop lifecycle pairing operational

## Caveat on module-level audit (release/w201_capability_audit.json)
The 16-capability matrix measures MODULE PRESENCE and filename-matched
tests, not workflow operability. 13 implemented/3 partial/0 missing at
that crude level. The honest capability evidence is the end-to-end
test (tests/test_entrepreneurial_workflow_e2e.py 2/2), not module counts.

## Gaps for W2-02 completion
1. cognitive_runtime (12-stage kernel loop) vs venture_cycle (JSONL loop)
   are parallel loop implementations — jsonl_bridge reconciles but the
   integration contract needs explicit verification (W1-02 territory)
2. brief/artifact steps not yet covered in e2e test
3. operator-facing report exists but market-brief sourcing (evidence
   acquisition) is manual CLI — acceptable for draft-only V1
