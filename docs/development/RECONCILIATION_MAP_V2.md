# Branch reconciliation map v2 (2026-12-03) [REPO/MEASURED]

Substrate for the operator's reconciliation mandate. All facts measured this
session from git objects; supersedes stale sections of the Nov-30
BRANCH_RECONCILIATION_REPORT (codex/ucr-cross-branch-review).

## 1. Branch topology [MEASURED]

All development branches fully contain master (`2a270f7`, 2026-11-19).

| branch | unique commits vs master | last commit | center of gravity |
|---|---|---|---|
| devin/mdp-implementation-ucr | 594 | 2026-12-03 4684cb2 | neural world-model research (K3Loop/unified_core), cognitive-runtime 12-stage lifecycle, UCR qualification scenarios, neural-superiority campaign |
| devin/megaplan-v2 | 440 | 2026-12-02 aed676a | business-OS: evidence/authority spine, contracts (docs 90/91/92), canonical ownership, ingest hardening tranches, weakness inventory (426 fixed) |
| codex/master-intelligence-ucr | 283 | 2026-11-30 | codex UCR lineage + frozen 16-stage contract |
| codex/ucr-cross-branch-review | 285 | 2026-11-30 | independent reconciliation review (prior) |

Inter-divergence: megaplan-v2 vs ucr = 55 vs 209 unique commits, merge-base
`7ea2c02` (2026-11-30). Prior review candidate `ea0621c` was never merged;
ucr has since advanced 363 commits (including the entire distributional-
imagination campaign and the four-regime neural superiority result).

## 2. Overlap structure [MEASURED]

- megaplan-v2 changed 161 files since merge-base; ucr changed 331; BOTH
  changed 34 — genuine semantic conflict zone, concentrated in:
  - runtime spine: `ops/cognitive_runtime.py`, `ops/agent_loop.py`,
    `ops/business_state.py`, `ops/canonical_ownership.py`, `aean/memory.py`,
    `aean/planner.py`
  - THE QUALIFICATION CONTRACTS THEMSELVES: `audit/ucr_lifecycle_scenarios_v1.json`,
    `audit/ucr_evidence_adjustment_*`, `audit/ucr_learning_transfer_*`,
    `audit/ucr_outcome_decision_*` and their result files
- unique-to-ucr ops modules (13): unified_core, advisory_interface, eca,
  economic_experience, experience_dataset, intelligence_router,
  learning_levels, neural_promotion, outcome_attribution, provider_registry,
  self_model, state_separation, store_bridge
- unique-to-megaplan ops modules (2): business_state_normalization,
  business_state_sources — plus contract docs and ingest hardening
- aean/ file LISTS identical except recurrent_backbone.py (ucr-only);
  differences are content-level, not structural

## 3. The qualification conflict (P0 core) [REPO]

BOTH branches claim UCR lifecycle qualification 20/20 — on DIVERGED scenario
manifests. `audit/ucr_lifecycle_scenarios_v1.json` was modified in both
branches since merge-base: each branch self-certified against its own
version of the contract. Additionally two competing lifecycle protocols
exist: codex frozen 16-stage vs devin 12-stage (prior review, both 20-case).
Independent codex confirmation stands at 0/20 because no single pinned
candidate has ever run the original applicable gates.
Prior review verdict: REPRODUCE_AND_REPAIR — UCR gate requires: port one
integrated runtime against the frozen contract, execute its 20 cases with
replay and crash equivalence, restore the mandatory baseline, run fresh
A/B/C learning comparison (still unexecuted).

## 4. Regression state (Nov-30 matched measurement, pre-campaign) [MEASURED]

| checkout | passed | failed | skipped | setup errors |
|---|---|---|---|---|
| master | 1,762 | 46 | 2 | 4 |
| codex UCR | 2,368 | 22 | 8 | 4 |
| devin UCR (then) | 2,718 | 50 | 10 | 4 |
| review candidate | 2,369 | 22 | 8 | 4 |

ucr tip has moved 3 days since; fresh measurement required on any pinned
candidate. Known unresolved at ucr tip: 22 failed + 4 setup errors under
isolated pytest (session history); exact current inventory needed.

## 5. Neural architecture inventory (P1 substrate) [REPO]

Four overlapping neural/neural-adjacent architectures coexist:
1. `aean/model.py` + planner/worldsim — original toy architecture (both branches)
2. `aean/model_v1.py` + `aean/typed_decision.py` — megaplan-contract typed
   decision skeleton (untrained, seed-preset; contract doc 87)
3. `ops/unified_core.py` — K3Loop continuous world model + ranker + PUCT
   (ucr-only; the measured four-regime-superior system, checkpoint
   data/ens_core_6003.pt)
4. `aean/loop_transformer.py`/`jepa.py`/local_model_v2 — research model lines
   (both branches, qualification status unclear)
Plus the statistical belief-state operator line (EWMA/ridge) inside the
cognitive runtime — measured competitive with neural forecasting
(forecast_baselines: neural WM worse than ridge/persistence 1-step).

## 6. Reconciliation decision framing

The branches are COMPLEMENTARY in content but CONFLICTING in the runtime
spine and the qualification contracts. megaplan-v2's unique value: contracts/
ownership/normalization + 426-weakness hardening. ucr's unique value: the
measured neural architecture + cognitive-runtime lifecycle + research
evidence base. PINNED-CANDIDATE PROPOSAL (for operator ratification):
fresh integration branch off ucr tip, port megaplan-v2's 55-commit delta
(file-disjoint except the 34-file conflict zone), resolve conflicts
guided by the prior review dispositions, freeze ONE lifecycle protocol and
ONE scenario manifest set, then run the original applicable gates.
