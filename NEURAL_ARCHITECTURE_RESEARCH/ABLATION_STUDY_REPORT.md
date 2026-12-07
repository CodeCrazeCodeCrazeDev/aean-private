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
- Inkling short convolutions and embedding normalization: positive in first panels; replication pending.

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
