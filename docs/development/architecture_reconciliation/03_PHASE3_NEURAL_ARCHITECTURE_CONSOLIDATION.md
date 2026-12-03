# Phase 3 — Neural architecture consolidation (AEAN-ARQ-001)

Status date: 2026-12-03. Candidate: devin/pinned-candidate-v1 @ 4684cb2.
Facts [REPO] from source inspection; param counts [MEASURED] per genesis
budget doc and router registry.

## 1. Component responsibilities (adjudicated)

| component | file | params | status | distinct responsibility |
|---|---|---|---|---|
| KimiK3Backbone | aean/backbone.py | 2,237,393 (tiny config) | EXPERIMENTAL reference | compact local neural substrate reference; NO production importer — standalone research object, no weights downloaded |
| Loop Transformer | aean/loop_transformer.py | 1,479,542 (tiny config; diagram targets 10B-class) | EXPERIMENTAL reference | operator's loop-architecture reference implementation; research probes only (indexer_gate, longctx) |
| SharedRecurrentCore | aean/recurrent_backbone.py | dim-dependent (ucr-only file) | EXPERIMENTAL optional research | GENESIS-II weight-shared recurrent refinement; cache correctness unestablished per its own docstring |
| K3LoopTransition / NeuralTransitionModel | ops/unified_core.py | ~2.15M (measured, router registry) | EXPERIMENTAL — the only neural candidate with positive decision-level measurements | continuous economic world model + ranker for PUCT imagination; distributional+selected instance superior in 4 regimes (campaign artifacts); research-script consumers only |
| statistical/deterministic baselines | ops/decision_spine beliefs, rules_policy | negligible | OPERATIONAL DEFAULT | persistence/EWMA/ridge beliefs + rules — the production advisory path; neural wm measured WORSE at 1-step forecasting (bin miss 0.40 vs persistence 0.08) |
| general-language providers | aean/hf_route.py | — | LEGACY/UNVERIFIED | only nanbeige4_1 registered, never exercised; ops/brain.py refuses pending AEAN-v1 |

## 2. Operational reality [REPO]

The production advisory path (ops/decision_spine.py:run) executes registered
arms over shared context — statistical beliefs, Founder Tick, outcome arm.
NO neural component is in the production decision path. Every neural
architecture is experimental; consumers are research scripts. There is no
duplicate execution authority: cognition proposes, kernel/operator disposes.

## 3. Forward-pass call graphs (decision-relevant)

K3Loop decision path (experimental, research scripts):
```
core.decide(env, n_sims, depth)
  -> transition.set_history(ephist)        [history-conditioned input]
  -> transition.sampled_imagination=True   [distributional arm only]
  -> puct_ranker_cont_unc(ranker, transition)
     -> puct_plan: per sim/depth step:
        persist_step_unc -> transition.next_cont(obs,a,params)
        [heteroscedastic mean/logvar head; sampled when flagged]
  -> (action_idx, params); ephist append (last hist_k)
```
Statistical path (operational): spine build_context -> dated outcome reader
-> persist/EWMA beliefs -> arms emit cards -> advisory only.

## 4. Checkpoint manifests [MEASURED]

- data/ens_core_{6001..6004,7001..7004}.pt — 8 checkpointed distributional
  instances (~7 MB each) with measured per-instance survival variance
  (citizens 0.11–0.78); selection protocol validated (rho +0.79)
- data/ens_core_6003.pt — the selected instance: 4-regime superior profile
- No checkpoints exist for backbone/loop/recurrent lines (random-init
  references, never trained)

## 5. Qwen retirement audit [REPO]

Retired 2026-11-26 by operator decision (AGENTS.md): aean/qwen.py,
eval/qwen_provider.py, scripts/qwen_*, tests/test_qwen_* removed; frozen
receipts retained under evaluation//data/.
- LOST: any operational general-language reasoning provider; no semantic
  capability is currently exercised in any path
- RETAINED: frozen historical receipts; nanbeige registration (unexercised)
- REPLACED: nothing — advisory intelligence is statistical/rules-only;
  AEAN-v1 is the proposed successor (untrained skeleton, contract doc 87)
No restoration without resource/capability evidence, per directive.

## 6. Typed advisory interface

EXISTS: ops/intelligence_router.py — measured-evidence eligibility routing,
fail-closed abstain, registry-as-data. STATUS: adopted as canonical, but its
registry numbers are STALE (pre-campaign: puct ToM-only 0.75, rules 0.38
citizens). Phase 4's matched A–H comparison supplies the fresh measurements;
registry update is gated on that evidence, not asserted here.

## Phase-3 exit gate

- architecture diagrams/call graphs: YES (§3 + doc 89 system map)
- parameter counts: YES (§1)
- checkpoint manifests: YES (§4)
- provider eligibility rules: YES (router, §6 — fail-closed)
- operational vs experimental distinction: YES (§2)
- no duplicate execution authority: YES verified
- no automatic promotion: YES (gate evidence Phase 2)
STATUS: QUALIFIED_WITH_LIMITATIONS — routing registry stale pending
Phase-4 measurements; no operational language provider.
