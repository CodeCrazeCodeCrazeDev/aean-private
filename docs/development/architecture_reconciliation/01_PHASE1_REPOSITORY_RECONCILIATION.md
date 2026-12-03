# Phase 1 — Repository reconciliation (AEAN-ARQ-001)

Status date: 2026-12-03. Branch: devin/pinned-candidate-v1. All revision facts
[MEASURED] from git objects this session; dispositions [REPO] unless noted.

## 1. Exact source revisions

| line | revision | date | role |
|---|---|---|---|
| master (origin tip) | d59412b7f539b69845e685332a513acc19bbb973 | 2026-11-25 | shared root; all branches contain it |
| codex GENESIS | b6c72dc2a8e596c869374dd7906ace18e447cc8a | 2026-12-02 | neural-discovery research line (docs/development/genesis) |
| devin MDP (ucr tip) | 4684cb2 (directive reference tip 7a35dadd54b591aaa68cdcd07ad74a5e22e2a777, superseded same day) | 2026-12-03 | unified-core neural campaign + cognitive-runtime lifecycle |
| codex KL-EFM | 7301798659dd733d0c7770eaa826aebdaca25102 | 2026-12-01 | recurrent/EFM research line (docs/research/kl_efm) |
| codex master-intelligence-ucr | 7e5f09b29644c632fba8812d42a569ab5e257f2d | 2026-11-30 | frozen 16-stage confirmation contract line |
| codex ucr-cross-branch-review | 943e8eb | 2026-11-30 | prior independent reconciliation review |
| devin megaplan-v2 | aed676a | 2026-12-02 | business-OS contracts/ingest hardening |

## 2. Dependency topology [MEASURED]

- megaplan-v2 vs ucr: 55 vs 209 unique commits; merge-base 7ea2c02 (Nov 30)
- 34 files changed by both — conflict zone: runtime spine (cognitive_runtime,
  agent_loop, business_state, canonical_ownership, memory, planner) +
  qualification scenario/result artifacts
- aean/ file lists identical except recurrent_backbone.py (ucr-only);
  differences are content-level
- ucr-only ops modules (13) incl. unified_core; megaplan-only ops modules (2):
  business_state_normalization, business_state_sources
- megaplan worktree carries stale uncommitted contract-doc edits (Dec 2);
  left untouched, noted for operator disposition

## 3. Component reconciliation matrix

| component | lines present | disposition | rationale |
|---|---|---|---|
| kernel/approvals/decision_trace authority spine | all | RETAIN unchanged | independent authority path in every line; no branch weakens it |
| venture JSONL + SQLite stores + jsonl_bridge | all | RETAIN; cross-store atomicity gap documented open | shared lineage |
| cognitive_runtime 12-stage lifecycle | ucr only | RETAIN as the integrated lifecycle candidate | the only implemented resumable unified control plane; qualification gate passes 20/20 on pinned candidate |
| codex 16-stage confirmation contract | codex lines only | PRESERVE as stricter reference protocol; runner never existed anywhere (status NOT_RUN) | phase-2 documents mapping/compression honestly rather than rewriting history |
| decision_spine advisory composition | all, content-diverged | RECONCILE: codex chronology/challenge binding retained per prior review; ucr additions isolated as advisory-only | prior review disposition |
| unified_core K3Loop neural line | ucr only | RETAIN as experimental neural candidate; four-regime superiority measured (campaign, artifact data/ens_core_6003.pt) | phase 4 subjects it to independent reproduction + A–H comparison |
| aean/model.py Kimi substrate + loop_transformer + jepa | shared/genesis | ISOLATE as experimental; not in decision path | genesis: EXPERIMENTAL status |
| model_v1/typed_decision skeleton | megaplan contract line | ISOLATE as untrained proposal | contract doc 87: untrained, seed-preset |
| statistical belief state (EWMA/ridge) + rules | shared | RETAIN as operating baseline | forecast isolation measured neural worse 1-step; rules are the fallback if no neural qualifies |
| genesis neural-discovery research artifacts | genesis | PRESERVE as research evidence; no continuation (directive: no GENESIS-III) | negative/positive results preserved |
| KL-EFM research artifacts | kl-efm | PRESERVE as research evidence | same |
| megaplan business-OS contracts/ingest hardening | megaplan | RECONCILE-IN: file-disjoint, high value, low conflict | 2 ops modules + contract docs + 426-weakness inventory |
| Qwen provider | none (retired) | REJECT restoration absent capability/resource evidence | retired 2026-11-26; Nanbeige legacy-unverified |

## 4. Integration candidate [MEASURED]

Branch `devin/pinned-candidate-v1` at `4684cb2` in worktree
`C:\Users\peterson\aean-pinned`. Justification: newest measured state;
contains the integrated lifecycle implementation, the neural research line
with its measured artifacts, and the full shared lineage; megaplan delta
(55 commits, mostly disjoint) is the smaller port direction. NOT merged —
a pin, per directive. Reproduction: `git worktree add aean-pinned -b
devin/pinned-candidate-v1 4684cb2`.

## 5. Governance preservation statement

No merge performed. No governance control, frozen contract, or negative
result removed or altered. Historical evidence (self-certifications, codex
failed qualification, review reports) preserved untouched in their branches.

## Phase-1 exit gate

- exact source revisions recorded: YES (§1)
- component-level reconciliation matrix: YES (§3)
- conflicting implementations identified: YES (decision_spine content,
  lifecycle protocols, qualification contracts; §2)
- no silent removal of governance controls: YES (§5)
- experimental evidence preserved: YES
- reproducible integration candidate: YES (§4)
STATUS: QUALIFIED_WITH_LIMITATIONS — megaplan delta not yet ported;
reconciliation is a pin + matrix, not a merge.
