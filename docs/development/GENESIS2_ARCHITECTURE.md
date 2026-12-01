# GENESIS-II reconciliation — review findings vs implemented state

Branch `devin/mdp-implementation-ucr`. The 100 findings are a mix of
omissions, failure modes and prior limitations. Statuses: FIXED /
MEASURED-NEGATIVE / OPEN / OPERATOR-GATED / BY-DESIGN.

## Finding clusters already resolved on this branch

| Findings | Resolution `[MEASURED]` unless noted |
|---|---|
| 36/40/41/42 factored state, temporal semantics, missing-data, reliability compression | `ops/economic_experience.py` typed contract — evidence_class, observed_at/known_at separation, missing never coerced |
| 50/51 correlation/counterfactual | `belief/causal_gate.py` paired do() machinery; `ops/outcome_attribution.py` never upgrades simulated to causal |
| 56/57 real experience, sim2real gap | operator-gated (ECA) — honestly BLOCKED, never claimed |
| 60 weak attribution | contribution classes enforced; observed success != causation |
| 62 catastrophic forgetting | MEASURED: full fine-tune +0.85; heads-only -0.14 (but fails trivial baseline — promotion retracted) |
| 64/68 leakage, replay bias | `ops/experience_dataset.py` episode-level holdout + time-safe cutoff |
| 69 training loss != intelligence | neural-promotion protocol rejects training-loss metrics; survival/regret only |
| 71/80 retrieval != correctness, memory usefulness | `ops/intelligence_router.py` — unmeasured providers ineligible; abstain default |
| 74 memory contamination | evidence classes structural in contract |
| 79 cross-venture isolation | venture_id mandatory; kernel tenant enforcement tested |
| 85 weak promotion criteria | `ops/neural_promotion.py` fail-closed; retracted invalid E-arm promotion |
| 90 self-modification != improvement | provider registry requires bound certificates; machinery runs don't count |
| 95 fragmented state ownership | `ops/canonical_ownership.py` + `ops/business_state.py` versioned owner |
| 96 missing atomic transitions | reentrant kernel transactions; atomic artifact/report pairs |
| 97 neural confidence != authority | kernel independent; confidence never authorizes; ADR-001 awaits signature |
| 98 weak effect reconciliation | receipts + reconciliation contract in kernel |
| 91-94 resource/hardware | measured inventory (NBI): 2.15M params, RAM/latency documented; lazy loading in qwen path |
| 81/87 self-eval bias, correlated verifier | frozen evals independent of generators; adversarial review bound to exact candidate |

## Findings NEWLY addressed by GENESIS-II modules (this commit)

| Finding | Module `[MEASURED]` |
|---|---|
| 11/24/31 temporal-vs-reasoning state confusion, cache inconsistency | `ops/state_separation.py` — State A/B/C ledger: reasoning passes NEVER advance t; stale frames rejected; params versioned independently. 4/4 tests |
| 63/67 conflicting objectives, curriculum | `ops/learning_levels.py` — L0-L6 cheapest-effective selector: facts never fixed by gradient descent; escalation requires measured failure of cheaper level |
| 46-49/53 world-model weaknesses | `belief/residual_model.py` — residual-over-baseline contract + post-correction constraint enforcement + beat-baseline promotion bar |
| 04 no minimum cognitive core | GENESIS-II v0 reference config adopted as documentation target: dense FFN/standard residual/compact attention are the DEFAULT; KDA/MLA/MoE/AttnRes are interchangeable research alternatives, not a mandatory stack |

## EX-experiment mapping (Part IX)

| EX | Status |
|---|---|
| EX-01 statistical vs small dense | DONE-NEGATIVE `[MEASURED]` — persistence/ridge beat neural WM (NBI) |
| EX-05 full neural vs residual prediction | DONE-NEGATIVE `[MEASURED]` — normalized residual MLP 0.236 vs persistence 0.177 episode-level holdout; unnormalized variant diverged 7.41 (optimization failure honestly recorded); promotion check correctly refuses |
| EX-11 frozen vs memory adaptation | partially measured — OD channel/L4 transfer coarse `[MEASURED]` |
| EX-12 memory vs neural learning | measured negative — no arm beat zero-predictor under corrected eval `[MEASURED]` |
| EX-13 ordinary vs continual | measured — full FT forgets +0.85; heads-only transfers but fails trivial baseline `[MEASURED]` |
| EX-02/03/04/06/07/08/09/10/14/15 | NOT_RUN — require preregistered matched-budget runs; neural promotion bakeoff (running) is the gate experiment for the backbone question |

## Dispositions adopted from Part XII

- Shared recurrent computation: retained as central research hypothesis.
- KDA/MLA/MoE/AttnRes/adaptive halting: deferred research alternatives.
- Direct production weight updates: REJECTED — registry is the only path.
- Independent authority kernel: preserved as mandatory.
- Unified lossy economic state: replaced by typed/factored contract.

## Resource policy adopted (Part X)

8GB host, <=4GB training process, 1 concurrent training job, 1 heavy
inference provider at a time, <=4 recurrence passes, pilot experiments
<=60min target (bakeoff exception documented), $0 new spend. Verified
against NBI measurements.

## Honest remainder

EX-02..EX-10/14/15 unrun; residual world model is a contract, not yet a
trained mechanism; State-ledger integration into the Kimi backbone's
cache lifecycle NOT_RUN (full recomputation is the correct current
default); operator-gated items unchanged.

## Ten-item execution agenda — status (2026-12-01)

| # | Item | Status |
|---|---|---|
| 1 | Typed advisory interfaces | DONE-NEW `ops/advisory_interface.py` — neural output is data never authority; abstain explicit; unlabeled advice dropped; forbidden authority-shaped keys rejected. 4/4 `[MEASURED]` |
| 2 | Fragmented state ownership | DONE-SCOPED — canonical ownership registry + business_state owner; documented partial families |
| 3 | Execution/security/recovery boundaries | DONE — AST 16/16, UCR recovery equivalence, kernel atomic pairs `[MEASURED]` |
| 4 | Qualified entrepreneurial experience | OPERATOR-GATED — Gate A inputs required |
| 5 | Weight-shared recurrent backbone | DONE-NEW `aean/recurrent_backbone.py` — GENESIS-II v0 defaults (dense FFN, standard residual, pass embeddings, full recomputation, bounded passes). Substrate for EX-02 `[MEASURED]` |
| 6 | Recurrence vs sequential comparison | NOT_RUN — backbone substrate now exists; needs preregistered matched-parameter training run (multi-hour) |
| 7 | World-model forecasting/decision value | MEASURED-NEGATIVE — persistence/ridge stand; EX-05 residual negative |
| 8 | Qualified experiences to candidate training | DONE — EECLA chain (contract/dataset/registry) verified end-to-end |
| 9 | Continual learning + retention | MEASURED — forgetting quantified; heads-only transfers but fails trivial baseline; zero qualified promotions |
| 10 | Recursive improvement + ecosystem intelligence | PARTIAL/BLOCKED — CSI machinery verified, cycles not yet positive; EEI operator-gated |
