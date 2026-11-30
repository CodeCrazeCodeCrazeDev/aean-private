# UEIA — Unified Economic Intelligence Architecture map

Commit: `devin/mdp-implementation-ucr` @ 9ada5b3+
Reconciles the external UEIA proposal (§13 A01–A20) against implemented,
measured components. Statuses use the same convention as the requirement
traceability registry. `[MEASURED]` = executed in-repo; `[REPO]` = verified
in source.

## A-item reconciliation

| ID | Upgrade | Status | Implementation / evidence |
|---|---|---|---|
| A01 | Controlled repo reconciliation | DONE | branch `devin/mdp-implementation-ucr`; preserved artifacts + negative results `[REPO]` |
| A02 | Regression baseline restored | DONE | ~2,590 mandatory green; 36–40 failures classified env/fixture, no implementation defects `[MEASURED]` |
| A03 | Canonical state ownership | DONE-SCOPED | `ops/canonical_ownership.py`, `ops/business_state.py` versioned owner, atomic kernel pairs; observations/capability/forecast families scoped-partial by design `[MEASURED]` |
| A04 | Unified Cognitive Runtime | DONE | `ops/cognitive_runtime.py` 16-stage lifecycle; frozen 20/20 `[MEASURED]` |
| A05 | Executive Core correction | DONE | all 16 audit defect classes repaired + tested (`test_ucr_audit_findings.py`) `[MEASURED]` |
| A06 | Authority hardening | DONE | trusted-callable registry, mandatory idempotency, per-class evidence bindings, pre-exec cost bounds `[MEASURED]` |
| A07 | Durable execution/recovery | DONE-SCOPED | kernel durable + UCR crash-recovery equivalence; true cross-store atomicity structurally impossible — reconciliation is the contract `[MEASURED]` |
| A08 | Decision→outcome tracing | DONE | OD suite 4/4; L4 transfer 4/4 (coarse pooled semantics) `[MEASURED]` |
| A09 | Canonical economic world representation | PARTIAL | `business_state` owner exists (business scale); multi-scale (market/industry/economy) not built — gated on smaller models proving useful `[REPO]` |
| A10 | Unified memory interface | PARTIAL | 8 memory classes exist with per-class ownership; single canonical typed interface not built `[REPO]` |
| A11 | Persistent self-model | **DONE-NEW** | `ops/self_model.py` — empirical capability/constraint/weakness record, versioned in kernel artifacts, fail-closed on unlabeled evidence `[MEASURED]` |
| A12 | Adaptive intelligence routing | **DONE-NEW** | `ops/intelligence_router.py` — evidence-gated provider selection with regime exclusions + abstain `[MEASURED]` |
| A13 | Calibrated uncertainty | DONE | `belief/forecast_scoring.py` proper scores + coverage; defer-under-marked-shift qualified-scoped `[MEASURED]` |
| A14 | Causal/counterfactual | DONE-SCOPED | `belief/causal_gate.py` verified on paired ground truth; hypothesis-gen eval 4/4; synthetic scope only `[MEASURED]` |
| A15 | Entrepreneurial competence | BLOCKED-EXTERNAL | ECA Gate A: operator must pick sector, action class, participants, privacy posture; ADR-001 unsigned `[REPO]` |
| A16 | Neural backbone qualification | DONE-NEGATIVE | NBI: all routes classified, no promotion; persistence/ridge/rules baseline stands `[MEASURED]` |
| A17 | Controlled skill acquisition | PARTIAL | skill/procedural records exist; independent acquisition lifecycle not separately qualified `[REPO]` |
| A18 | Closed-loop self-improvement | PARTIAL | CSI 1/3 measured cycles; citizen-collapse diagnosed conditional — fix-cycle needs original-protocol reproduction (~2h) `[MEASURED]` |
| A19 | Strategic resource allocation | PARTIAL | adaptive-compute heuristic (corrected for single-factor suppression); strategic-loop allocation unqualified `[REPO]` |
| A20 | Economic ecosystem intelligence | BLOCKED | EEI descoped until ECA + real evidence; negative supply-net result preserved `[REPO]` |

## Subsystem table (UEIA §2) → components

Perception→`ops/perception`/observations owner · Memory→`aean/memory.py` +
kernel artifacts + `ops/business_state.py` · World rep→`env/` + belief
streams + business_state · Backbone→router A12 (statistical first, neural
research-scope) · Cognitive engine→`ops/hypotheses.py` + `belief/causal_gate`
+ planner · Entrepreneurial→`ops/founder_tick.py` (beta brain) ·
Executive→`ops/executive.py` + `ops/agent_loop.py` · Kernel→`ops/kernel.py` ·
Execution→executor + receipts + outbox-pattern mirror pairs ·
Outcome/learning→OD channel + EAC + L4 · Self-improvement→`ops/self_improve`
+ CSI machinery + `ops/self_model.py`.

## Principles adopted from the proposal

- Heterogeneous backbone, not a single foundation model — matches the
  measured thesis (persistence/ridge/rules as operating baseline).
- Utility terms on a consistent scale; hard constraints outside utility;
  no silent zero defaults; explicit abstain — all now enforced.
- Specialists as callable skills, not 12 agents — matches hardware budget.
- Hard rejection for safety/authority/data-integrity failures — unchanged.

## Honest remainder

A09 multi-scale world rep, A10 unified memory interface, A17/A19
qualification are open locally-actionable work; A15/A20 remain
operator-gated. This document records the map; it does not claim
completion of PARTIAL items.
