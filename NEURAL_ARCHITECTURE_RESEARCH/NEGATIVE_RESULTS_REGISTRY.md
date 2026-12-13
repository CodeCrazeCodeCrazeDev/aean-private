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
| Inkling short convolutions alone fail the ordering mechanism rule | ranker-inkling-ordering-v1 +0.0159 mean vs control and reward-MSE guard breach `[MEASURED]` | Tiny byte-LM support does not transfer automatically to action ordering |
| Combined Inkling normalization+convolution arm fails the reward-MSE guard | ranker-inkling-ordering-v1 +0.0659 mean vs control but seed-17107 ratio 1.479 `[MEASURED]` | Larger ordering gain is not accepted when the frozen risk guard fails |
| Every Inkling LoopTF arm loses the GRU architecture challenge | ranker-inkling-ordering-v1 best mean delta -0.0073 `[MEASURED]` | The mechanism result is substrate-scoped and does not replace GRU |
| GRU embedding-RMSNorm transfer misses the frozen ordering threshold | ranker-embnorm-ordering-v1 +0.0182 mean sign accuracy, no seed >=+0.05 `[MEASURED]` | Small favorable deltas do not justify architecture promotion or a decision gate |


## ranker-gated-write-decision-v1 `[MEASURED]`

The independently replicated gated-write ordering mechanism did not transfer to paired closed-loop survival under raw PUCT. Pooled gated-vs-GRU survival delta was -0.079 (95% CI -0.170..+0.013), all four table means were negative, and the gated arm had a Holm-significant citizen-regime loss versus rules. Verdict: retain the ordinary GRU at decision level; reject this raw-PUCT transfer path.


## ranker-gated-write-defer-v1 `[MEASURED]`

The same checkpoint pairs were retested under the existing observable-citizen `DeferGate -> rules` policy on fresh paired eval seeds 141001/142001/143001. The gate eliminated the prior citizen-regime loss and produced exact rules ties there, but the gated arm still lost to the matched GRU on non-citizen worlds (-0.093 in-distribution, -0.056 ToM) and on the pooled endpoint (-0.037, p=0.360). Verdict: `GRU_RETAINED_UNDER_DEFER`; defer rescued the rules floor, not the gated mechanism.


## ranker-inkling-ordering-v1 `[MEASURED]`

The factorial Inkling screen produced one supported mechanism and two negative branches. Embedding RMSNorm met the frozen rule against the identical LoopTF control (+0.0476 mean sign accuracy, all seeds positive, all reward-MSE guards passed). Short convolutions did not (+0.0159 mean, one negative seed, one reward-MSE guard breach), and the combined arm did not (+0.0659 mean but reward-MSE ratio 1.479 on seed 17107). No arm cleared the +0.05 GRU architecture challenge; the best mean delta remained -0.0073. Consequence: embedding RMSNorm is a substrate-level mechanism candidate; short-conv and combined Inkling transfer are unsupported on this endpoint.


## ranker-embnorm-ordering-v1 `[MEASURED]`

The minimal GRU transfer of embedding RMSNorm was favorable but below the frozen threshold: +0.0149/+0.0198/+0.0198 held-out sign-accuracy gains, mean +0.0182, with reward-MSE ratios 0.970/0.945/0.840. No seed reached +0.05, so the arm fails the predeclared head-level rule. Consequence: retain the ordinary GRU; this mechanism does not justify paired decision evaluation.


## ranker-gates-embnorm-ordering-v1 `[MEASURED]`

First LoopTF arm to clear the +0.05 sign-accuracy leg on all three fresh seeds (+0.117/+0.083/+0.053 vs GRU, mean +0.084), but failed the frozen reward-MSE guard on seed 8401 (1.334 > 1.25; the same seed's anomalously low GRU MSE of 0.064 also made bare looptf64_control breach at 1.421). Additivity was weak: embed_norm contributed ~+0.009 over gates alone. Consequence: substrate-level mechanism support only; GRU retained; no promotion. The partial-positive boundary is now mapped — sign accuracy alone can clear, but the reward-MSE calibration guard is the binding constraint on the LoopTF family.


## ranker-gates-embnorm-replication-v1 `[MEASURED]`

Falsified the optimistic reading of v1. On a second fresh seed batch the combo's sign-acc gains versus GRU were +0.032/-0.086/-0.022 (mean -0.025, 0/3 seeds over +0.05) while all reward-MSE ratios passed — so the MSE guard breach was indeed seed-8401 noise, but the sign-acc clear was also seed-favorable. Pooled 6-seed mean ~+0.03. The mechanism-vs-control effect replicates (+0.108), so the failure is transfer-specific, not a broken mechanism. Consequence: LoopTF+mechanisms arm line is terminal at head level; GRU retained. Residual alternatives (gate-init tuning, decision-level pairing) are documented but lower-yield than this mapped boundary.


## ranker-carve-removal-v1 `[MEASURED]`

Tested the carve mechanism's last named question: do learned gate magnitudes mark removable computation? Zeroing the 4 lowest-|gate| writes vs 4 random writes on identical trained weights gave guided-minus-random benefits of +0.019/+0.006/+0.002 (mean +0.009, 0/3 seeds >=0.02) — NOT SUPPORTED. Instructive failure mode: guided removal itself cost only ~0.013 sign-acc, but random removal cost the same. The flat removal surface means the writes are broadly redundant and the gates carry no dispensability ranking; the donor's pressure-training schedule (never implemented) is what would create that signal. Consequence: carve line terminal — mechanism supported vs control, but no head-level transfer, no decision transfer, and no removal information.


## action-mix-audit-v1 `[MEASURED]`

The promoted PRICE cap de-spams the realized mix (0.66 -> 0.33 PRICE share) but does not preserve the qualified edge: shifted_tom paired survival delta vs rules falls from +0.111 to +0.056 (< +0.15). The hike behavior is partially load-bearing — the ToM edge is partly made of periodic hikes. Secondary finding: defer's own edge attenuates to +0.111 on fresh eval seeds versus +0.39 canonical — the qualification margin is seed-sensitive. Consequence: PRICE/action-mix defect NOT resolved by the promoted mitigation; the untried root-cause fix is a declared-protocol-change grid variant with a reachable price-cut cell.


## grid-cut-mix-v1 `[MEASURED]`

Reachable cuts do not fix the action-mix defect: the ranker picks the x0.8 cut cell on only 1.5-1.9% of PRICE choices (CUT_IGNORED). The defect is in the learned objective — hikes score positive under 1-step rewards while their harm compounds over months — not in grid coverage. Adding the cell still perturbed hike share downward (0.66->0.47) and cost deferf its ToM edge (-0.019 vs rules). Consequence: mitigation-by-environment exhausted; the remaining alternative is delayed-return reward training, which addresses the label rather than the grid.


## ranker-delayed-reward-v1 `[MEASURED]` — program-level finding

Delayed-return reward labels (cf_depth=6 absolute branch returns) de-spam the qualified policy's action mix on every seed but destroy its qualified edge 1:1 (+0.250->-0.250, +0.083->-0.083 shifted_tom delta vs rules). The learned ToM advantage is reducible to myopic price aggression: hikes score positive under the 1-step label and that IS where the survival edge lives. Consequence: trt_w06_defer's scope narrows to an artifact-mediated advantage; mitigation-by-label works mechanistically but removes the only neural edge on this endpoint. Rules/statistical baseline strengthens as the honest default.


## awi-mech-v4 (compose leg) `[MEASURED]` — family-3 impact is not load-bearing

scan_feedback_lag recovers the true feedback delay on all 6 cells (lag==D, promote; r=0.15-0.25; controls clean) — but the composed model cannot improve 1-step prediction: flag_det = flag_oracle = retrain_plain = price_wrong (~0.50-0.59 quality miss) vs stale 0.32-0.39 and persist 0.20. The delayed quality bumps are too rare and bin-small to move field-level bin prediction; probe-refit error is dominated by recalibration. Oracle-level failure means the gap is in the mechanism's observability at bin granularity, not the compose class. The correct lifecycle action — detect, then decline to compose — is exactly what the validate_promote TEST stage enforced (6/6 rejections of a regressing candidate).

## permutation-inference-audit-v1 `[MEASURED]`

Exact paired sign-flip permutation inference preserved the large synthetic ToM wins but flipped three normal-approximation collapse labels to nonsignificant after Holm correction (`ranker_mlp` in-distribution; ungated `trt_w06` on citizen-shift tables). Zero-heavy discrete survival cells had little nonzero support. Consequence: prior negative collapse confidence is overstated in those cells, while the large ToM effect remains stable within the synthetic artifact family. Architecture selection must report nonzero support and exact/permutation inference; this is a methodological correction, not evidence of arm safety or real-world value. Artifact sha256 `c4bb0567aecf090264ef9eb01272f639bf58776ff1d4987b4f13b821f6eb1a69`.

## action-divergence-effective-sample-v1 `[MEASURED]`

The sparse-frequency form of the action-support concern was falsified: ungated `trt_w06` diverged from rules in 95.8% of 617 audited decisions and in 100% of shifted-ToM decisions. But the shifted-ToM counterfactual effect mass remained highly concentrated in `PRICE(p0=0.6)`: top-pair shares were 0.957 of positive mass and 0.996 of negative mass, and price-aggressive steps carried effectively all mass. Citizen-shift episode net deltas were negative more often than positive (6/2 in both citizen tables). Consequence: do not describe the effect as rare-action support; do describe the apparent ToM mechanism as narrow price aggression rather than broad economic judgment. Artifact sha256 `c71a8121dc018d6f230302e2cbdd5bb34b0f664514da2b3285f8f203fb2e08f1`.

## model-free-bandit-control-v1 `[MEASURED]`

The predeclared conservative contextual bandit did **not** reproduce the synthetic ToM survival edge: guarded-bandit shifted-ToM paired survival delta was 0.000 versus rules, while the frozen ranker reference was +0.389. In-distribution delta was -0.167. Citizen tables under the guarded arm exactly matched rules because the observable gate fired from step 0, so citizen parity is a degenerate gate result rather than evidence of learned competence. The ungated bandit lost survival under citizen shift (-0.292 citizens, -0.167 both). This is a bounded negative for this fixed algorithm/budget, not a rejection of all model-free control.

The unexpected scientifically important result is endpoint evidence: 14/192 guarded-bandit episodes had return >20 (10 under shifted-ToM), and those high-return episodes averaged 81.25% PRICE actions in their final 8 steps versus 18.99% across surviving guarded episodes. The action sequences show repeated compounding price hikes. This independently strengthens the concern that synthetic return/valuation endpoints are vulnerable to narrow price exploitation even when survival does not improve. Artifact sha256 `c5023b6bb4661101df3f6788510fbbf8c3330409d1615dbf64b0ac1f999b1dec`.

## price-horizon-endpoint-audit-v1 — MIXED_OR_INCONCLUSIVE_PRICE_ENDPOINT

`[MEASURED]` Fixed-policy horizon matrix completed in 6.4s. In-distribution moderate compounding hikes reverse by 72 months (return 3.76 versus rules 9.32; survival 0.44 versus 0.56; share 0.049 versus 0.356). Under shifted-ToM they persist (return 46.88 versus rules 6.16; survival 0.78 versus 0.69; share 0.453 versus 0.331), while maximum hikes collapse. This is not clean support for either uniform myopia or uniform endpoint exploit. `[REPO]` mechanism inspection shows price-insensitive installed-customer churn and a RecursiveCompetitor response mismatch: any founder PRICE triggers competitor parameter 0.85, a x1.45 hike, despite comments describing a cut response. Artifact sha256 `f46beae6d2982e1a93487dc7d2316895db47b32882565c583dca5535e4c80bd3`.

## tom-price-response-sensitivity-v1 — MIXED_RESPONSE_SENSITIVITY

`[MEASURED]` The persistent shifted-ToM fixed-price return advantage depends on the exact legacy recursive-competitor response. At 72 months, moderate-hike excess return over rules fell from +40.73 under legacy response to -5.54 with no special PRICE response and -0.34 with a price-aware undercut response. End-share excess likewise reversed (+0.122 to -0.322/-0.155). Formal verdict is mixed because the undercut control retained survival difference +0.0625, but valuation/return evidence strongly supports the response-artifact hypothesis. Artifact sha256 `5c167aafff6acf2298750065bd231025884b065d1be578f15895ca3070506059`.
