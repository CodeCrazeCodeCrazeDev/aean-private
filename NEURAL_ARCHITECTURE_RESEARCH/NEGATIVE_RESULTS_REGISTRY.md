# AEAN Negative Results Registry

| Negative result | Evidence | Consequence |
|---|---|---|
| Neural world model loses to persistence/ridge on most forecast fields | forecast_baselines `[MEASURED]` | State forecasting is not justification for PUCT or a large neural core |
| PUCT collapses under citizen demand | closed-loop baseline bakeoff `[MEASURED]` | Ungated search is unsafe in this regime |
| Ungated learned ranker harms citizen scenarios | decision audit/canonical eval `[MEASURED]` | Defer/governance is mandatory |
| Looped GRU deliberation fails KEEP-L3 | x2-looped-deliberation `[MEASURED]` | Loop layer removed from design |
| Tiny loop transformer central-loop mechanisms neutral | loop-ablation-v1/v2 `[MEASURED]` | Do not scale loop-only design |
| DeepCrossAttention neutral at tested scale | substrate v3/v4 `[MEASURED]` | Rejected at tested scale |
| Unmarked dynamics-shift detection is an information limit under compensating rules | shift-stat battery `[MEASURED]` | Defer gate scoped; outcome-side control required |
| Simulated economic outcomes are not real entrepreneurial evidence | repository protocol `[REPO]` | No deployment or value claim from synthetic wins |
| Pretrained local route unmeasured because weights absent | route inspection `[REPO]` | No capability claim |

Negative results constrain the architecture more strongly than positive toy gains. They are retained as primary scientific evidence.
| Capacity-matched orderless MLP fails the frozen counterfactual ordering screen | ranker-arch-ordering-v1 `[MEASURED]` | More parameters do not turn pooling into a reliable ordering architecture |
| Continuous-input GRU loses badly under identical counterfactual labels | ranker-arch-ordering-v1 mean delta -0.1159 `[MEASURED]` | Quantization remains unsupported as the binding handicap under the fixed objective |
| Capacity-matched LoopTF ranker loses to GRU on all ordering seeds | ranker-carve-ordering-v1 mean delta -0.1278 control / -0.0734 carved `[MEASURED]` | Do not replace the token-sequence GRU with this substrate despite carve mechanism gain |
| Gates-only LoopTF still misses the GRU architecture challenge despite component support | ranker-carve-isolation-v1 +0.0445 mean vs GRU, below +0.05 floor `[MEASURED]` | Mechanism transfer, not substrate replacement, is the next test |


## ranker-gated-write-decision-v1 `[MEASURED]`

The independently replicated gated-write ordering mechanism did not transfer to paired closed-loop survival under raw PUCT. Pooled gated-vs-GRU survival delta was -0.079 (95% CI -0.170..+0.013), all four table means were negative, and the gated arm had a Holm-significant citizen-regime loss versus rules. Verdict: retain the ordinary GRU at decision level; reject this raw-PUCT transfer path.


## ranker-gated-write-defer-v1 `[MEASURED]`

The same checkpoint pairs were retested under the existing observable-citizen `DeferGate -> rules` policy on fresh paired eval seeds 141001/142001/143001. The gate eliminated the prior citizen-regime loss and produced exact rules ties there, but the gated arm still lost to the matched GRU on non-citizen worlds (-0.093 in-distribution, -0.056 ToM) and on the pooled endpoint (-0.037, p=0.360). Verdict: `GRU_RETAINED_UNDER_DEFER`; defer rescued the rules floor, not the gated mechanism.
