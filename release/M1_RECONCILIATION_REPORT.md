# M1 — repository reconciliation and architecture freeze [2026-12-04]

Program: AEAN-V1-ADR-001. Integration candidate: `devin/integration-v1`
(worktree C:\Users\peterson\aean-integration). Backlog:
release/v1_release_backlog.json (machine-readable, 12 tasks).

## Branch reconciliation verdict

| branch | role | disposition |
|---|---|---|
| devin/mdp-implementation-ucr | TRUNK per ARQ-002 | authoritative for lifecycle/kernel/security; merged into integration-v1 |
| devin/integration-v1 | INTEGRATION CANDIDATE | trunk + spine merges + cognitive_runtime three-way merge (W1-01, this session) |
| devin/megaplan-v2 | DONOR | cognitive_runtime hardening ported; document contracts pending governance decision; no further blind merges |
| devin/pinned-candidate-v1 | RESEARCH ARCHIVE | DCA-01 closure, neural planning SUSPENDED; artifacts read-only, NOT release components |
| origin/codex/* | INDEPENDENT REVIEW | audit artifacts + independent reproductions |

## Component authority map (release-critical)

- lifecycle/runtime: ops/cognitive_runtime.py — MERGED this session (megaplan
  hardening + ucr B1+B3 channel); 20/20 re-qualified
- evidence/memory: aean/memory.py (keystone union), ops/jsonl_bridge.py,
  SQLite kernel store authoritative for lifecycle; JSONL append-only projections
- decision spine: ops/decision_spine.py + intelligence_router.py + rules/ridge
  statistical baselines — OPERATIONAL
- entrepreneurial workflow: venture_cycle.py CLI + outcome_loop.py +
  sleep_cycle.py — e2e test-verified this session
- governance: kernel approvals, ops/commercial_readiness.py, AST-scoped
  security qualification (16/16 failure injection, ucr branch — re-verification
  on integration pending W5-01)
- semantic intelligence: GAP — rules fallback operating; frozen contract
  drafted (w301); provider measurement blocked on download authorization
- neural: SUSPENDED research artifacts — no release role

## Dependency-critical-path

W1-01 (done) → {W1-02 Class-M reconciliation, W1-03 regression remediation,
W1-04 16-stage runner} → W5-01 security re-verification → W1-06 packaging.
W2-02 workflow deepening and W3-01 semantic qualification parallel-eligible.
W4-01 neural closure and W6-01 Gate A are EXTERNAL-blocked (Codex review /
operator inputs) and do not block V1-internal.

## Frozen architecture decisions (M1 freeze)

1. Integration candidate is integration-v1; all release work targets it.
2. No neural component is required for V1 (per release objective).
3. Rules+ridge statistical intelligence is the operating decision baseline.
4. venture_cycle composition is the reference entrepreneurial workflow;
   cognitive_runtime is the kernel lifecycle control plane; jsonl_bridge
   is the reconciliation seam — dual-loop reconciliation contract is
   W1-02 scope.
5. Semantic provider is optional enhancement behind frozen contract;
   deterministic rules fallback is the V1 baseline.
6. Atomic cross-store writes absence is a documented standing blocker
   (11_COMPONENT_INVENTORY) — carried into the limitation register, not
   silently fixed this milestone.

## Open governance decisions needed (operator/codex)

- document-contract authority: megaplan-line vs ucr-line expectations
  (8 regression items blocked on this)
- 16-stage codex lifecycle vs 12-stage devin lifecycle reconciliation
- model download authorization for W3-01 measurement
