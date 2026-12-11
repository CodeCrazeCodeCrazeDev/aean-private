# AEAN Ablation Study Report

## Decision-stack ablations

- Ranker without defer gate: unsafe under citizen demand; promotion requires gate.
- Defer gate alone: protects the harmful regime but produces no adaptive-competitor advantage by itself.
- Looped deliberation (`gru2`) vs one-pass GRU: no paired survival advantage; DELETE-L3.
- PUCT uncertainty head: regime-aware but lagging; gating did not improve outcomes.
- Forecast improvement absent: PUCT's advantage is not explained by state forecasting.

## Neural-substrate ablations `[MEASURED]`

- Loop2 vs loop1: neutral on tiny byte-LM task.
- Convert-then-loop vs continued unlooped base: neutral.
- Pass-2 bank removal / damping removal: no consistent improvement sufficient for adoption.
- DeepCrossAttention and input-dependent variants: neutral.
- Model Carving structural arm: positive on the first tiny search panel and independently replicated on fresh seeds 101/103/107; mean control-minus-carve CE delta +0.2253 nats `[MEASURED]`.
- Inkling embedding RMSNorm: positive in the first byte-LM panel and now supported on the ranker-ordering mechanism endpoint (+0.0476 mean vs identical LoopTF control) `[MEASURED]`; Inkling short convolutions alone and the combined arm failed the fixed ordering mechanism rule.

## Boundary

These are architecture-substrate CE ablations, not entrepreneurial decision ablations. A positive carve replication only keeps the substrate alive; it does not establish value in Gate 0–3 workflows.

## carve replication result `[MEASURED]`

Fresh-seed replication strengthens the structural-gates/dense-connections branch but does not isolate which component causes the gain. The next scientifically meaningful substrate ablation is gates-only versus connections-only, not simply adding more mechanisms. Any further CE work must be justified by a path to decision relevance.

## ranker architecture ordering screen — ranker-arch-ordering-v1 `[MEASURED]`

Under the fixed pairwise-ordering objective (rank weight 0.6), fresh train seeds 6101/6202/6303 and held-out eval seed 820001:

- token-sequence GRU baseline mean held-out sign accuracy 0.703;
- legacy 39k orderless MLP mean delta -0.0338;
- ~104k capacity-matched orderless MLP mean delta +0.0145, but only 1/3 seeds reached +0.05 and one seed breached the reward-MSE guardrail (ratio 1.283);
- continuous-input GRU mean delta -0.1159 and failed every seed.

Verdict: `GRU_RETAINED_HEAD_LEVEL`. Sequence/token representation remains the provisional ordering architecture; continuous features and orderless pooling did not clear the frozen head-level screen. This does not establish closed-loop decision utility.

## carve action-ordering mechanism screen — ranker-carve-ordering-v1 `[MEASURED]`

A new frozen protocol reused the pairwise counterfactual-ordering objective and GRU baseline with fresh train seeds 6404/6505/6606 and held-out eval seed 830001. Both LoopTF ranker arms had 106,408 parameters versus the 105,262-parameter GRU:

- unmodified LoopTF control lost to the GRU on every seed; mean sign-accuracy delta -0.1278;
- carved LoopTF also lost to the GRU on every seed; mean delta -0.0734;
- carve versus the identical LoopTF control was +0.0529/+0.1013/+0.0088 sign accuracy, mean +0.0543, satisfying the predeclared mechanism-attribution rule (>=+0.02 on >=2/3 seeds and reward-MSE ratio <=1.25).

Verdict: `CARVE_MECHANISM_SUPPORTED_SUBSTRATE_ONLY`. This is the first decision-relevant head-level evidence that the carving mechanisms do useful work outside byte-LM CE, but the tested substrate is not competitive with the GRU and earns no promotion.

## carve component isolation - ranker-carve-isolation-v1 `[MEASURED]`

Fresh seeds 7407/7508/7609 and held-out eval seed 930001 separated the two carve mechanisms inside the identical 106,408-parameter LoopTF ranker:

- gated writes only: +0.0567/+0.1700/+0.1174 sign accuracy versus control, mean +0.1147;
- dense depth connections only: +0.0567/+0.0526/+0.0688, mean +0.0594;
- gates plus connections: +0.0486/+0.1700/+0.0931, mean +0.1039.

All three component arms met the predeclared mechanism rule on every seed. Against the GRU baseline, none cleared the +0.05 architecture rule; gates-only was closest at +0.0445 mean. Interpretation: the gated-write path is the strongest transferable mechanism; the dense-depth path is secondary and does not add to gates under this endpoint.


## gated-write transfer ablation - ranker-gated-write-v1 `[MEASURED]`

The strongest isolated Model Carving mechanism was adapted to the competitive token-sequence GRU as `h_head = h_prev + g * rms(h_prev)/rms(h_final) * h_final`, with `h_prev` the prior recurrent state and `h_final` the final recurrent output. Fresh seeds 8401/8502/8603 and held-out eval seed 1030001 produced mean sign-accuracy gains of +0.0521 (zero-init gate) and +0.0660 (0.1-init gate) versus the bitwise-paired GRU. Both met the predeclared head-level rule and reward-MSE guardrails, but both regressed on seed 8603. Verdict: `GATED_WRITE_SUPPORTED_HEAD_LEVEL`; mechanism transfer is promising, not yet a validated architecture replacement.


## gated-write independent replication - ranker-gated-write-replication-v1 `[MEASURED]`

The strongest initial gated-write arm (`gru128_gate01`) was retested on untouched train seeds 9701/9802/9903 and held-out eval seed 1130001. Seed gains were +0.0565/+0.0678/+0.0395, mean +0.0546, with reward-MSE ratios <=1.008. The arm cleared the frozen replication rule (2/3 seeds >=+0.05 and mean >=+0.05). Verdict: `GATED_WRITE_REPLICATED_HEAD_LEVEL`. This is replicated head-level mechanism support, not a closed-loop or entrepreneurial qualification.


## gated-write decision-transfer ablation - ranker-gated-write-decision-v1 `[MEASURED]`

The replicated ordering mechanism was tested in paired closed-loop decisions: identical shared weights and labels, fresh train seeds 10401/10502/10603, fresh paired eval seeds 131001/132001/133001, all four canonical tables, raw PUCT n_sims=16/depth=2. Gated-write survival lost to the ordinary GRU on pooled cells (-0.079) and on every table mean; the gated arm also showed a Holm-significant loss versus rules under `shifted_citizens`. Verdict: `GRU_RETAINED_DECISION_LEVEL`; head-level ordering support does not imply decision utility.


## gated-write defer-context ablation - ranker-gated-write-defer-v1 `[MEASURED]`

The six saved checkpoint pairs were re-evaluated without retraining under the existing observable-citizen `DeferGate -> rules` wrapper on fresh paired eval seeds 141001/142001/143001. The gate was perfectly healthy in this bounded test: armed on all citizen cells, lag 0, never-defer fraction 0, false-fire rate 0. Citizen tables therefore tied rules exactly. Where the learned ranker still made decisions, the gated write did not help: -0.093 in-distribution and -0.056 ToM versus the matched GRU; pooled survival delta -0.037 (95% CI -0.116..+0.042, p=0.360). Verdict: `GRU_RETAINED_UNDER_DEFER`; the policy context neutralized harm but did not rescue the mechanism.


## Inkling mechanism isolation - ranker-inkling-ordering-v1 `[MEASURED]`

Fresh seeds 17107/17208/17309 and held-out eval seed 171001 factorially separated the Inkling mechanisms inside the identical 106,408-parameter LoopTF ranker:

- embedding RMSNorm: +0.0256/+0.0623/+0.0549 sign accuracy versus control, mean +0.0476, all reward-MSE ratios <=1.166;
- causal short convolutions: +0.0256/-0.0293/+0.0513, mean +0.0159, with a seed-17107 reward-MSE ratio of 1.968;
- both mechanisms: +0.0476/+0.0696/+0.0806, mean +0.0659, but the seed-17107 reward-MSE ratio was 1.479.

Under the frozen +0.02 mechanism rule, only `looptf64_embnorm` is supported. None of the LoopTF arms cleared the +0.05 challenge versus the 105,262-parameter GRU; the best combined arm remained -0.0073 mean behind. Verdict: `INKLING_COMPONENT_SUPPORTED_SUBSTRATE_ONLY: looptf64_embnorm`. The result supports a GRU-compatible embedding-RMSNorm isolation, not a LoopTF promotion or a decision claim.


## GRU embedding-RMSNorm transfer - ranker-embnorm-ordering-v1 `[MEASURED]`

The supported LoopTF mechanism was ported directly into the competitive GRU as `GRU(RMSNorm(E(s)))`, adding 64 parameters. Fresh seeds 19107/19208/19309 and held-out eval seed 191001 produced +0.0149/+0.0198/+0.0198 sign-accuracy gains, mean +0.0182, with reward-MSE ratios 0.970/0.945/0.840. The direction is consistently favorable, but the frozen head-level rule requires +0.05 on at least two seeds and +0.05 mean; no seed met it. Verdict: `EMBEDDING_RMSNORM_NOT_SUPPORTED_HEAD_LEVEL`; the substrate-scoped LoopTF gain does not transfer strongly enough to justify promotion or a decision gate.
