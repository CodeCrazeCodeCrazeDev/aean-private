# Independent audit finding closure register [2026-12-04]
Audit: ae14c0d0 (codex/genesis-research), artifacts extracted verbatim
to docs/development/genesis/scla01_independent/. Implementation:
devin/pinned-candidate-v1 HEAD.

| finding | status | evidence |
|---|---|---|
| unvisited zero-score winner | CLOSED_IMPLEMENTATION_VERIFIED | selection="eligibility_v1": unvisited ineligible, zero committed unvisited payloads enforced by construction; test battery passes |
| candidate-order dependence | CLOSED_IMPLEMENTATION_VERIFIED | canonical tie handling in traversal AND final ranking; reversed AND shuffled menus produce identical decisions (T3/T3b) |
| escalation dropped at wrappers | PARTIALLY_RESOLVED | decide_eligible typed contract implemented (qualified/deferred/invalid/fallback, action=None on abstention); legacy callers intentionally unchanged pending migration - residual risk documented |
| stochastic memoization conflation | CLOSED_IMPLEMENTATION_VERIFIED | edge_semantics deterministic/fixed_draw/monte_carlo explicit; monte_carlo never memoizes; edge_stats accounting (unique edges, hits, draws) attached to every result |
| sampled_imagination not restored | CLOSED_IMPLEMENTATION_VERIFIED | try/finally restoration in decide() |
| unrolled fallback drops seed (NS11 reopen) | CLOSED_IMPLEMENTATION_VERIFIED | seed propagated; bitwise reproduction verified V1/V2 |
| validation after chain filtering | CLOSED_IMPLEMENTATION_VERIFIED | whole-dataset validation before filtering; explicit per-record rejection (V3) |
| Adam moments not inspected | CLOSED_IMPLEMENTATION_VERIFIED | actual optimizer moments validated post-training both routes; corruption raises (V4: 58 checked, 0 nonfinite) |
| artifact blocker (no access to ens_core_6003) | CLOSED_IMPLEMENTATION_VERIFIED | original verified intact locally: exact size 7,025,722 and sha256 match; restricted export audit/ens_core_6003_export_v1.pt (weights_only=True verified) committed WITH BINARY for direct reviewer access + manifest |
| probe snapshot config mismatch (population 0 vs 64) | OPEN | fidelity debt in probe restoration; material difference was rejected within measured scope by the audit itself; fix scheduled with confirmation harness |
| oracle terminal-convention mismatch | OPEN-by-design | oracle is diagnostic-only per protocol; terminal conventions declared in frozen protocol |
| battery population failure-rate sufficiency | PARTIALLY_RESOLVED | 8-seed finite evidence + stress battery; larger failure-rate quantification part of confirmation protocol resource plan |
| no DCA-01 frozen contract existed | CLOSED_IMPLEMENTATION_VERIFIED | 32_DCA01_FROZEN_PROTOCOL.md v1 frozen pre-confirmation, awaits Codex acceptance |

## Independent verification path for Codex
git checkout devin/pinned-candidate-v1
python audit-load check: torch.load('audit/ens_core_6003_export_v1.pt', weights_only=True)
pytest tests/test_planner_correctness_dca01.py tests/test_unified_core.py
reproduce invariance: tests herein + reproduce.py rerun against HEAD

## Post-register findings [2026-12-04] — contract validation
| finding | status | evidence |
|---|---|---|
| escalation-reason misattribution (visit vs score margin) | CLOSED_IMPLEMENTATION_VERIFIED | distinct reason strings; regression 13/13 |
| pilot arm-F deferral confound | CONFIRMED-CONFOUND | 34_CONTRACT_VALIDATION_AND_PILOT_CONFOUND.md; pilot reclassified best-effort-only, inadmissible for qualification |
| contract-compliant PUCT-8 structurally dominated | MEASURED | 0/9 qualified at n_sims=8 (visit margin structurally unreachable); eliminated pre-confirmation |
| qualification rare at n_sims=32 (score-margin flatness) | MEASURED | 1/9 qualified; flat value landscape; defer correct or ranker weak — both hostile to promotion; routed to Codex review via addendum v1.1 item 5 |
