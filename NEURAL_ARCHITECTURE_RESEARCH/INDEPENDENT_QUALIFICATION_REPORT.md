# AEAN Independent Qualification Report

## Overall state

**`NO_QUALIFIED_ARCHITECTURE`** for entrepreneurial intelligence.

## Component-level qualification

### Rules + statistical controls

`QUALIFIED_WITH_SCOPE` as the current operating baseline inside controlled workflows. This is not a neural architecture and does not solve entrepreneurship; it is the safety/evidence floor.

### `trt_w06_defer`

`QUALIFIED_WITH_SCOPE` for a narrow simulator action-ranking comparison: adaptive-competitor survival improves while citizen harm is gated. It does not have real-world authority and still has known action-mix/PRICE failure modes.

### Model Carving substrate

`INDEPENDENT_VERIFICATION_REQUIRED` / `EXPERIMENTALLY_PROMISING` at tiny byte-LM scale. Fresh-seed replication completed positive on all three seeds. It is not an entrepreneurial architecture.

### Other neural architectures

Unqualified or rejected for AEAN decision use.

## Required independent gates

Before any architecture can move beyond research:

1. replicate substrate result on untouched seeds;
2. demonstrate decision-relevant benefit over rules/statistical controls under frozen cases;
3. preserve calibration/defer behavior;
4. use only authorized evidence and tools;
5. pass real Gate 0–3 workflow evidence before any operator-approved bounded use.

## substrate-upgrade-v5 replication outcome — 2026-12-07 `[MEASURED]`

Fresh seeds replicated the tiny-scale carve CE result: +0.0376/+0.3494/+0.2889 nats, mean +0.2253. This moves Model Carving from a single-panel promising result to a replicated tiny-substrate candidate. It does **not** change the overall `NO_QUALIFIED_ARCHITECTURE` state because the test is one byte-LM corpus, 120 steps, iso-step rather than iso-FLOP, does not test topology removal, and has no entrepreneurial decision endpoint.

## ranker-arch-ordering-v1 outcome — 2026-12-07 `[MEASURED]`

The fixed counterfactual-ordering objective was used to compare representation choices on fresh train seeds and a fresh held-out eval seed. No challenger cleared the frozen screen. Capacity-matched orderless MLP was positive on mean sign accuracy (+0.0145) but failed seed consistency and the reward-MSE guardrail; continuous-input GRU was materially worse (-0.1159). Therefore the token-sequence GRU remains the provisional head-level ordering architecture, but this is not entrepreneurial qualification and does not change `NO_QUALIFIED_ARCHITECTURE`.

## ranker-carve-ordering-v1 outcome — 2026-12-07 `[MEASURED]`

The Model Carving mechanisms were tested on a decision-relevant counterfactual action-ordering endpoint under a fresh protocol. `carve=True` improved the identical LoopTF control by +0.0543 mean held-out sign accuracy and met the predeclared mechanism rule. However, both LoopTF arms remained below the token-sequence GRU on every seed; the carved arm's mean delta versus GRU was -0.0734. The correct interpretation is mechanism-level support inside a non-competitive substrate. This does not qualify Model Carving as an entrepreneurial architecture, does not replace the GRU, and leaves the overall state at `NO_QUALIFIED_ARCHITECTURE`.

## ranker-carve-isolation-v1 outcome - 2026-12-07 `[MEASURED]`

The carve mechanisms were separated under a fresh counterfactual action-ordering protocol. Gated writes improved the identical LoopTF control by +0.1147 mean sign accuracy, dense depth connections by +0.0594, and both by +0.1039; all passed the mechanism rule on every seed. The strongest gates-only substrate reached +0.0445 versus the GRU, below the +0.05 promotion floor. This isolates gated writes as the best candidate mechanism but does not qualify the LoopTF ranker or change `NO_QUALIFIED_ARCHITECTURE`.


## ranker-gated-write-v1 outcome - 2026-12-07 `[MEASURED]`

The isolated gated-write mechanism transferred into the GRU substrate under a fresh frozen ordering protocol. `gru128_gate0` gained +0.0521 mean sign accuracy and `gru128_gate01` gained +0.0660 versus the same-data GRU baseline; both met the predeclared 2/3-seed and reward-MSE criteria. This is head-level experimental support only. Because each gated arm regressed on seed 8603 and no closed-loop decision evaluation has been run, this does not replace the GRU operating baseline and does not change `NO_QUALIFIED_ARCHITECTURE`.


## ranker-gated-write-replication-v1 outcome - 2026-12-07 `[MEASURED]`

The strongest gated-write GRU arm replicated on untouched seeds and a fresh held-out evaluation seed: +0.0565/+0.0678/+0.0395 sign-accuracy gains, mean +0.0546, with reward-MSE ratios <=1.008. This satisfies the frozen head-level replication rule. It does not replace the GRU operating baseline because paired closed-loop decision utility remains untested, and it does not change `NO_QUALIFIED_ARCHITECTURE`.


## ranker-gated-write-decision-v1 outcome - 2026-12-07 `[MEASURED]`

The replicated head-level gated-write candidate failed its paired closed-loop decision gate. Its pooled survival delta versus an identically initialized/trained ordinary GRU was -0.079, all four table means were negative, and the gated arm had a Holm-significant `shifted_citizens` loss versus rules. The ordinary GRU remains the learned head-level baseline; the gated write is rejected for raw-PUCT decision use. Overall state remains `NO_QUALIFIED_ARCHITECTURE`.


## ranker-gated-write-defer-v1 outcome - 2026-12-07 `[MEASURED]`

The remaining policy-context question was falsified under the existing observable-citizen `DeferGate -> rules` wrapper. On fresh paired eval seeds 141001/142001/143001, every learned arm armed the gate on citizen worlds, deferred at lag 0, never missed a citizen episode, and had zero false fires on non-citizen worlds. That made citizen cells exact rules ties but did not help the learned cells: pooled gated-vs-GRU survival was -0.037 (95% CI -0.116..+0.042, p=0.360), with -0.093 in-distribution and -0.056 ToM. No learned arm had a Holm-significant rules loss, but no gated-write advantage remained.

Verdict: `GRU_RETAINED_UNDER_DEFER`. The defer wrapper restored the rules floor; it did not rescue decision utility for the gated-write mechanism. Overall qualification remains `NO_QUALIFIED_ARCHITECTURE`.


## ranker-inkling-ordering-v1 outcome - 2026-12-07 `[MEASURED]`

The remaining Inkling mechanisms were factorially isolated inside the identical 106,408-parameter LoopTF action ranker on fresh train seeds 17107/17208/17309 and held-out eval seed 171001. Embedding RMSNorm met the frozen mechanism rule: +0.0256/+0.0623/+0.0549 sign-accuracy gains versus control, mean +0.0476, with all reward-MSE ratios <=1.25. Short convolutions did not meet the rule (mean +0.0159 and one reward-MSE guard breach); the combined arm had +0.0659 mean gain but failed the reward-MSE guard on seed 17107.

No arm cleared the +0.05 architecture challenge versus the ordinary GRU; the best LoopTF variant remained -0.0073 mean behind. Verdict: `INKLING_COMPONENT_SUPPORTED_SUBSTRATE_ONLY: looptf64_embnorm`. Embedding RMSNorm is now the remaining transferable mechanism candidate at this head-level endpoint; it is not a qualified architecture and overall state remains `NO_QUALIFIED_ARCHITECTURE`.


## ranker-embnorm-ordering-v1 outcome - 2026-12-07 `[MEASURED]`

The remaining Inkling mechanism was transferred minimally into the competitive GRU: RMSNorm after token embedding, adding 64 parameters. On fresh train seeds 19107/19208/19309 and held-out eval seed 191001, `gru128_embnorm` improved sign accuracy on every seed (+0.0149/+0.0198/+0.0198; mean +0.0182) and improved reward MSE on every seed. However, the frozen architecture rule requires +0.05 on at least two seeds and +0.05 mean; no seed met it.

Verdict: `EMBEDDING_RMSNORM_NOT_SUPPORTED_HEAD_LEVEL`. The ordinary GRU remains the provisional learned ordering baseline, no paired decision-level gate is justified, and overall state remains `NO_QUALIFIED_ARCHITECTURE`.
