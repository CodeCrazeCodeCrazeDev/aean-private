# AEAN Borrowed Mechanisms Registry

| Mechanism | Source/model family | Local test | Result | Decision |
|---|---|---|---|---|
| Weight-shared looped depth | Universal/looped transformers; GLM-5.4 conversion recipe | loop-ablation-v1/v2 tiny byte LM; x2 looped GRU decision test | LM neutral; decision DELETE-L3 | Rejected as standalone direction |
| Damped write-back gates | GLM-5.4 loop conversion | ablated in loop tests | Neutral under tested tiny conversion | Not adopted independently |
| Pass-1 latent bank + pass-2 window | GLM/DSA-style sparse attention | loop2_nobank ablation | No consistent advantage | Not adopted |
| Sparse attention indexer + distillation | DeepSeek-style sparse attention adaptation | Required to train indexer; gate alternatives tested | gate+aux gradient conflict; distillation retained as necessary machinery, not a capability win | Retain only inside loop substrate |
| DeepCrossAttention / GRN depth composition | arXiv:2502.06785 | substrate v3/v4 | Neutral | Rejected at tested scale |
| Model Carving gates + bounded dense connections | arXiv:2611.27962 | substrate v4/v5; ranker-carve-ordering-v1; ranker-carve-isolation-v1; ranker-gated-write-* | Positive tiny-scale CE deltas; v5 replication mean +0.2253 nats; isolation endpoint: gates +0.1147, dense +0.0594, both +0.1039 vs LoopTF control; recurrent transfer: +0.0546 replicated head-level ordering gain, but raw-PUCT and defer-context decision transfer failed (-0.079 and -0.037 pooled survival vs GRU) `[MEASURED]` | Keep as mechanism evidence only; reject gated-write PUCT decision transfer |
| Inkling short convolutions | Inkling implementation | substrate v2; ranker-inkling-ordering-v1 | Positive tiny-scale CE deltas; ordering transfer failed the frozen mechanism rule (+0.0159 mean vs LoopTF control and reward-MSE guard breach) `[MEASURED]` | Deprioritized; not supported on ordering endpoint |
| Embedding RMSNorm | Inkling implementation | substrate v1; ranker-inkling-ordering-v1; ranker-embnorm-ordering-v1 | Positive tiny-scale CE deltas; +0.0476 mean vs identical LoopTF control, but GRU transfer gained only +0.0182 mean and missed the +0.05 rule `[MEASURED]` | Substrate-scoped candidate; no decision test or promotion justified |
| Quantile router balancing | MoE load balancing | substrate v1 | Neutral | Not adopted |
| Multi-token prediction auxiliary | MTP literature | substrate v1 | Neutral | Not adopted |
| Theory-of-mind/search planning | AlphaZero/MuZero-style PUCT | baseline bakeoff/canonical verdict | Helps under adaptive competitors in synthetic env; collapses under citizen demand unless deferred | Bounded simulator evidence only |
| Hybrid deterministic grounding | tool-use neuro-symbolic design | local model battery | Improved frozen tool-case success vs raw tiny model; deterministic copying/grounding carries functions model did not learn | Retain as architecture pattern |

## Transfer rule

A borrowed mechanism must identify the local bottleneck it addresses, beat a simpler mechanism under matched evidence/compute, survive independent replication, and then prove decision utility. CE improvements alone cannot promote an entrepreneurial architecture.
