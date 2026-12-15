# AEAN Daily Research Log

## 2026-12-07 (EAT)

### Completed

- Re-read the owner direction, Megaplan guardrails, and verification instructions relevant to autonomous architecture research.
- Audited existing measured evidence in `AGENTS.md`: canonical ranker, loop ablation, substrate upgrade, forecasting, defer/shift, and eval-track results.
- Initialized versioned research artifacts under `NEURAL_ARCHITECTURE_RESEARCH/`.
- Selected fresh-seed replication of Model Carving as the highest-value next experiment because it is the strongest surviving substrate branch and cheap enough for the CPU budget.
- Implemented/compiled `scripts/substrate_upgrade_v5.py`; smoke plumbing completed in approximately 103 seconds and was explicitly meaningless numerically.

### Completed experiment

- `substrate-upgrade-v5-carve-replication` started ~00:31 EAT and completed; final target artifact: `data/substrate_upgrade_v5_carve_replication.json` `[MEASURED]`.

### Rejected today

- Treating synthetic ranker promotion as entrepreneurial qualification.
- Treating vendor GLM/Inkling/scale claims as local evidence.
- Scaling or downloading large pretrained weights under current disk/memory constraints.

### Next autonomously selected direction

Carve replication is complete and positive. The next architecture-substrate question is mechanism isolation (gates-only versus connections-only) or interaction with short convolutions/embedding RMSNorm, but both are lower priority than a decision-relevant endpoint. Gate-0 evidence/decision trustworthiness remains the product-level priority.

### Experiment result — substrate-upgrade-v5 `[MEASURED]`

Fresh-seed carve replication completed. Control-minus-carve final heldout CE deltas were +0.0376, +0.3494, and +0.2889 nats on seeds 101/103/107; mean +0.2253. Under the predeclared rule (positive on every fresh seed and mean >=0.02), verdict: **REPLICATED**. Raw artifact: `data/substrate_upgrade_v5_carve_replication.json`; measured run time 0.567 wall-hours. Scope remains tiny model, one corpus, 120 steps, iso-step. This does not validate donor pressure/removal efficiency or entrepreneurial decision utility.

Operational incident: the first run hit a Windows `PermissionError` replacing the partial file after control seed107; the run was transparently resumed, a retrying partial writer was added, tests passed, and the final artifact contains six complete arm-seeds.

### Next protocol implemented — ranker-arch-ordering-v1 `[REPO]`

Implemented `scripts/ranker_arch_ordering.py` and focused tests. The experiment fixes the previously promoted counterfactual pairwise objective (rank weight 0.6) and compares a 105k token-sequence GRU against a legacy 39k orderless MLP, an approximately 104k capacity-matched orderless MLP, and a 105k continuous-input GRU. Token and continuous observations are recorded at the same environment state so action labels are identical. Fresh train seeds: 6101/6202/6303; held-out eval seed: 820001. No full result has been produced yet; this remains a head-level screen, not canonical evidence.

### Experiment started — ranker-arch-ordering-v1 `[REPO]`

Smoke completed successfully on one seed/all four arms in approximately 10.4 seconds of model training plus environment collection; smoke metrics are ignored. The full experiment started ~09:55 EAT with train seeds 6101/6202/6303, eval seed 820001, horizon 24, cf_depth 1, rank weight 0.6. Target artifact: `data/ranker_arch_ordering.json`; log `data/ranker_arch_ordering_run.log`. No full result yet.

### Experiment result — ranker-arch-ordering-v1 `[MEASURED]`

Completed in approximately 80 seconds. On held-out counterfactual ordering pairs (n=138 usable non-tie pairs), the token-sequence GRU baseline had sign accuracies 0.667/0.739/0.703 across seeds 6101/6202/6303. Challenger mean deltas: mlp128 -0.0338, capacity-matched mlp704 +0.0145, cont128 -0.1159. No challenger met the frozen rule, so the verdict is `GRU_RETAINED_HEAD_LEVEL`. Scope: synthetic-economy head-level representation screen only; no canonical promotion or entrepreneurial authority.

### Experiment result — ranker-carve-ordering-v1 `[MEASURED]`

Predeclared and completed a decision-relevant carve mechanism screen on fresh train seeds 6404/6505/6606 and held-out eval seed 830001. The 106,408-parameter `carve=True` LoopTF ranker improved its bitwise-paired `carve=False` control by +0.0529/+0.1013/+0.0088 sign accuracy (mean +0.0543; 2/3 seeds above +0.02; reward-MSE ratios <=1.112). It still lost to the GRU on every seed (mean -0.0734). Verdict: `CARVE_MECHANISM_SUPPORTED_SUBSTRATE_ONLY`. Raw artifact: `data/ranker_carve_ordering.json`; log: `data/ranker_carve_ordering_run.log`. This supports the mechanisms, not the tested substrate, and grants no promotion.

### Experiment result - ranker-carve-isolation-v1 `[MEASURED]`

Predeclared and completed component isolation on fresh seeds 7407/7508/7609 and eval seed 930001. Gated writes were the largest mechanism (+0.1147 mean sign accuracy versus the identical LoopTF control), dense connections were independently positive (+0.0594), and the combined arm was +0.1039. The gates-only arm nearly challenged the GRU but remained below the frozen +0.05 floor (+0.0445 mean). Verdict: `CARVE_COMPONENT_SUPPORTED_SUBSTRATE_ONLY`. Raw artifact: `data/ranker_carve_isolation.json`; log: `data/ranker_carve_isolation_run.log`. Model fitting cost 756.1 CPU-seconds.


### Experiment result - ranker-gated-write-v1 `[MEASURED]`

Completed the predeclared transfer of the isolated rms-normalized gated-write mechanism into the competitive token-sequence GRU substrate. Fresh train seeds 8401/8502/8603, held-out eval seed 1030001, 240 usable held-out counterfactual pairs. Model fitting cost 39.85 CPU-seconds.

- `gru128_gate0` (105,263 params): mean +0.0521 sign accuracy vs `gru128_tokens`; +0.0990/+0.1146/-0.0573 by seed; all reward-MSE ratios <=1.067.
- `gru128_gate01` (105,263 params): mean +0.0660; +0.1198/+0.1510/-0.0729 by seed; all reward-MSE ratios <=0.968.

Verdict: `GATED_WRITE_SUPPORTED_HEAD_LEVEL`. This is a narrow positive for mechanism transfer under the fixed ordering objective. Because both gated arms regressed on one fresh seed, the next step is fresh-seed replication; paired closed-loop decision utility remains unmeasured. No canonical promotion, deployment, or authority follows.


### Experiment result - ranker-gated-write-replication-v1 `[MEASURED]`

Independent replication completed on untouched train seeds 9701/9802/9903 and held-out eval seed 1130001. `gru128_gate01` gained +0.0565/+0.0678/+0.0395 held-out sign accuracy versus `gru128_tokens`, mean +0.0546; reward-MSE ratios were <=1.008. Model fitting cost 93.39 CPU-seconds.

Verdict: `GATED_WRITE_REPLICATED_HEAD_LEVEL`. The positive head-level transfer replicates under the frozen rule, including one seed below the +0.05 per-seed threshold. This is not closed-loop decision evidence and grants no operating authority.


### Experiment result - ranker-gated-write-decision-v1 `[MEASURED]`

Completed the paired closed-loop decision gate: three fresh train seeds, three fresh paired eval seeds, all four canonical tables, identical training labels and initialization for `gru` and `gru_gate01`, PUCT n_sims=16/depth=2. Wall time 865.7 seconds.

- Gated vs GRU pooled survival delta: **-0.079** (95% CI -0.170..+0.013).
- Per-table deltas vs GRU: -0.037 / -0.148 / -0.093 / -0.037.
- Gated vs rules under `shifted_citizens`: -0.315 with Holm p=0.0009.

Verdict: `GRU_RETAINED_DECISION_LEVEL`. This falsifies raw-PUCT decision transfer of the replicated ordering gain. The result does not erase the head-level mechanism evidence, but it blocks architecture promotion.


### Experiment result - ranker-gated-write-defer-v1 `[MEASURED]`

Completed the predeclared defer-context falsification using the six already-trained checkpoint pairs from `ranker-gated-write-decision-v1` and fresh paired eval seeds 141001/142001/143001. Wall time 205.8 seconds; no retraining occurred.

- Defer diagnostics: armed on every citizen cell, median lag 0, never-defer fraction 0, false-fire rate 0 for both learned arms.
- Rules floor: no Holm-significant loss versus rules for either learned arm; citizen tables tied rules exactly by construction.
- Gated-vs-GRU survival: pooled **-0.037** (95% CI -0.116..+0.042, p=0.360); in-distribution -0.093, ToM -0.056, citizen tables 0.

Verdict: `GRU_RETAINED_UNDER_DEFER`. The observable gate rescued the rules floor but not the gated-write mechanism. This closes the tested gated-write PUCT decision path; only a genuinely new mechanism or evidence context would justify reopening it.


### Experiment result - ranker-inkling-ordering-v1 `[MEASURED]`

Registered the protocol before results, completed a plumbing smoke (non-evidential), and ran the full factorial Inkling ordering screen on fresh train seeds 17107/17208/17309 and held-out eval seed 171001. Model fitting cost 546.96 CPU-seconds for 15 arm-seeds.

- `looptf64_embnorm`: +0.0256/+0.0623/+0.0549 vs identical LoopTF control, mean +0.0476; all reward-MSE ratios <=1.166 — supported.
- `looptf64_convs`: +0.0256/-0.0293/+0.0513, mean +0.0159; reward-MSE ratio 1.968 on seed 17107 — not supported.
- `looptf64_inkling`: +0.0476/+0.0696/+0.0806, mean +0.0659; reward-MSE ratio 1.479 on seed 17107 — not supported under the frozen guard.
- Architecture challenge vs GRU: all four LoopTF arms failed; best mean delta was `looptf64_inkling` -0.0073, followed by `looptf64_embnorm` -0.0256.

Verdict: `INKLING_COMPONENT_SUPPORTED_SUBSTRATE_ONLY: looptf64_embnorm`. Embedding RMSNorm is a real mechanism-level ordering candidate inside the non-competitive LoopTF substrate; it does not replace the GRU or provide decision authority. Raw artifact: `data/ranker_inkling_ordering.json`; run log: `data/ranker_inkling_ordering_run.log`.


### Experiment result - ranker-embnorm-ordering-v1 `[MEASURED]`

Registered the minimal competitive-substrate transfer before results, completed a non-evidential smoke probe, and ran fresh train seeds 19107/19208/19309 with held-out eval seed 191001. `gru128_embnorm` adds 64 RMSNorm parameters (105,326 versus 105,262 for the GRU) and normalizes token embeddings before recurrence.

Held-out sign-accuracy gains versus GRU were +0.0149/+0.0198/+0.0198, mean +0.0182; reward-MSE ratios were 0.970/0.945/0.840. The direction is consistently favorable, but no seed reached the frozen +0.05 threshold. Verdict: `EMBEDDING_RMSNORM_NOT_SUPPORTED_HEAD_LEVEL`. The ordinary GRU remains the learned ordering baseline, and no paired decision-level gate is justified. Raw artifact: `data/ranker_embnorm_ordering.json`; run log: `data/ranker_embnorm_ordering_run.log`.


### Experiment result - ranker-gates-embnorm-ordering-v1 `[MEASURED]`

Predeclared and completed the first mechanism-combination ordering test on fresh train seeds 8401/8502/8603 and held-out eval seed 950001. `looptf64_gates_embnorm` (`carve_gates=True` + `embed_norm=True`, 106,408 params — identical to gates-alone since embed_norm is parameter-free) was the first LoopTF arm to clear the frozen +0.05 sign-accuracy leg on **all three seeds**: +0.117/+0.083/+0.053 versus GRU, mean +0.084. It failed the frozen reward-MSE guard on seed 8401 (ratio 1.334 vs GRU; GRU's MSE was anomalously low at 0.064, and even looptf64_control breached at 1.421). Verdict: `COMBO_COMPONENT_SUPPORTED_SUBSTRATE_ONLY: looptf64_gates,looptf64_gates_embnorm`. Mechanism rule vs identical control: gates +0.082, combo +0.091 — both supported; embed_norm added only ~+0.009 over gates alone (weak additivity; seed 8401 combo was marginally below gates-only). GRU remains the ordering baseline; no paired decision-level gate justified. Raw artifact: `data/ranker_gates_embnorm.json`; run log: `data/ranker_gates_embnorm_run.log`.


### Experiment result - ranker-gates-embnorm-replication-v1 `[MEASURED]`

Predeclared replication on fresh train seeds 91011/92012/93013 and held-out eval seed 960001, testing whether v1's all-seeds sign-acc clear was real or seed-favorable. Result: combo sign-acc gains versus GRU were +0.032/-0.086/-0.022, mean -0.025 — **0/3 seeds met +0.05**. All reward-MSE ratios passed (1.085/1.037/0.919), confirming v1's 8401 breach was a baseline-denominator artifact. But the sign-acc leg does not replicate: pooled across both batches (6 seeds) the combo's mean gain versus GRU is ~+0.03. The mechanism effect versus the identical control DOES replicate (combo +0.108, gates +0.085 — matching v1's +0.091/+0.082): carve gates + embnorm is a genuine LoopTF-internal ordering mechanism that does not transfer to beating GRU. Verdict: `COMBO_COMPONENT_SUPPORTED_SUBSTRATE_ONLY`; the arm line is terminal at head level under frozen criteria. GRU remains the ordering baseline with replication-strength evidence. Raw artifact: `data/ranker_gates_embnorm_rep.json`; run log: `data/ranker_gates_embnorm_rep_run.log`.


### Experiment result - ranker-carve-removal-v1 `[MEASURED]`

Predeclared the registry's last open carve question — do learned `carve_g` magnitudes identify dispensable writes? — and measured it on fresh train seeds 8801/8902/9003 with held-out eval seed 970001. After training `looptf64_gates`, the K=4 lowest-|gate| writes were zeroed versus K=4 seeded-random writes (J=5 draws) on identical weights.

Guided-minus-random sign-accuracy benefit: +0.019/+0.006/+0.002, mean +0.009 — **0/3 seeds met +0.02**. Guided removal itself degraded only +0.028/+0.007/+0.004 (mean 0.013), but random removal was equally cheap: the removal surface is flat because most writes are individually redundant at this scale, not because the gates discriminate. Gate values stayed near-init (0.09-0.12 vs 0.1), consistent with the absence of the donor's pressure-training schedule. Verdict: `REMOVAL_INFORMATION_NOT_SUPPORTED`. Raw artifact: `data/ranker_carve_removal.json`; run log: `data/ranker_carve_removal_run.log`.


### Audit result - action-mix-audit-v1 `[MEASURED]`

Predeclared instrumented action-mix measurement on the named `trt_w06_defer` defect: fresh eval seeds 990001/991001/992001, 6 paired episodes per table, 3 checkpoints. Realized executed-PRICE share under unmitigated `defer`: 0.66 on in-distribution and shifted_tom (per-cell up to 1.0 — the spam is real at decision level). Under `defer_p0gap2`: 0.33/0.32 — the cap halves the mix (-0.33 absolute). But the paired shifted_tom survival delta versus rules falls from +0.111 to +0.056 — below the +0.15 bar — so the periodic-hike behavior is partially load-bearing for the qualified ToM edge. Fresh-seed attenuation also visible on `defer` itself (+0.111 on this 3-seed batch versus +0.39 on the canonical batch — the edge is seed-sensitive). Citizen tables confirmed gate integrity: identical 0.00 PRICE share and identical survival under rules fallback. Verdict: `PRICE_CAP_FIX_NOT_SUPPORTED` under the predeclared rule. The defect's root cause is hike-only grid coverage (cuts unreachable, hold requires WAIT); the remaining alternative is a declared-protocol-change eval on a cut-reachable grid. Raw artifact: `data/action_mix_audit.json`; run log: `data/action_mix_audit_run.log`.


### Experiment result - grid-cut-mix-v1 `[MEASURED]`

Declared protocol change (per `env/trace.py`'s sanctioned path): added a reachable price-cut cell `(0,[0.3])` -> x0.8 to the candidate set and measured `trt_w06_defer`/`trt_w06_deferf` on paired instrumented episodes against action-mix-audit-v1's frozen-grid cells (same eval seeds 990001-992001, same 3 checkpoints, same axes).

The cut is **never adopted**: 1.5-1.9% of chosen PRICE picks. Merely adding the cell dampened hike share (defer 0.66->0.47 PRICE on shifted_tom) via PUCT perturbation, and `deferf` on the cut grid lost the ToM edge entirely (-0.019 vs rules). Verdict: `CUT_IGNORED` on both arms. The action-mix failure is objective-level 1-step myopia — the ranker legitimately prefers hikes under the 1-step reward it trains on — not grid coverage. Consistent with price-audit's myopia attribution. Root-cause alternative identified: delayed-return/counterfactual-delta reward training. Raw artifact: `data/grid_cut_mix_eval.json`; run log: `data/grid_cut_mix_eval_run.log`.


### Experiment result - ranker-delayed-reward-v1 `[MEASURED]`

Root-cause test of the action-mix defect: same-data arm comparison at cf_depth=6 (absolute discounted branch returns as reward-head labels) on fresh train seeds 94101/95202/96303, ordering eval seed 980001, decision eval seeds 990001-992001 paired to the audit. Delayed labels de-spammed every seed (realized tom PRICE share 0.23->0.04, 0.62->0.11) but the paired shifted_tom survival delta vs rules fell by exactly the edge magnitude (+0.250->-0.250, +0.083->-0.083). Head-level: delayed sign_acc better on only 1/3 seeds. Verdict: `MYOPIA_FIX_NOT_SUPPORTED`. **Program-level finding**: the trt_w06_defer qualified advantage decomposes to systematic myopic price aggression — removing the 1-step label myopia removes the edge 1:1. The only qualified neural edge on this endpoint is an artifact, not competitor-aware decision intelligence. Raw artifact: `data/ranker_delayed_reward.json`; run log: `data/ranker_delayed_reward_run.log`.


### Experiment result - awi-mech-v4 `[MEASURED]`

H-E3 generalization test on a THIRD mechanism family: `spec.feedback_delay` (action->state lag; BUILD/BUY/HIRE/PARTNER effects land D months late via the pending queue — deterministic input-side fingerprint). New machinery: `EconomyConfig.feedback_delay_months` override, `scan_feedback_lag` (spend-weighted excess dQ at relative lag), `FeedbackLagRidge` (lagged quality-spend columns), `build_probe_policy`; cells D in {3,4} vs forced base delay=1; train seeds 30-32; tests/test_awi_v4.py 5/5. Result: **detection perfect** — 6/6 cells promote at lag==D (r=0.15-0.25), delay-1 control finds lag=1 on all cells, settle scan 6/6 reject, price scan 2/6 false-promote (under the >=2/3 fail bar). **Impact leg fails**: flag_det/flag_all/flag_oracle/retrain_plain all sit at quality miss ~0.50-0.59 vs stale 0.32-0.39, persist 0.20, pooled 0.24 — even ORACLE lag knowledge gives zero gain, so load-bearingness fails at the mechanism level, not the compose level. `validate_promote` (TEST stage) correctly rejects the regression 6/6 — the v3 lifecycle rule working as designed. Verdict: `FAMILY3_DETECTED_NOT_LOAD_BEARING`. Three-family matrix now complete: settle_delay (identifiable+load-bearing -> compose, oracle-level), price_latency (neither -> decline), feedback_delay (identifiable, not load-bearing -> detect but do not compose). Raw artifact: `data/awi_mech_v4.json`.


### Experiment result - awi-mech-v5 `[MEASURED]`

Implicit-construction credit test for H-E3: GRU transition (hid=128, 1500 steps — 10x the v2 matched budget, 2x capacity) on family-1 settle-delay cells (D=3, probe {10,20}), fresh train seeds 40-42 / eval 52000+ / decision 62000+, via awi_mech_v2.py with new --gru-hid/--substrates/--protocol flags. Also vectorized the per-sample fit loop (pack_padded_sequence; ~38->6 min/fit, identical math). Result: **IMPLICIT_BUDGET_FALSIFIED** — gru_probe cash-miss 0.57-0.71 and gru_pooled 0.50-0.58, worse than persist 0.437 and stale 0.42-0.52 on every cell; constructed==oracle 0.19-0.21. The gap is structural: sequence MSE training cannot lock onto the deterministic cash identity at this evidence budget. Honest caveat: at decision level gru_pooled nearly ties constructed on headroom (2.06-2.13 vs 2.07-2.15) — coarse spend sizing tolerates cash-miss; the explicit advantage is prediction fidelity + identifiability, not this endpoint. Detection: lag=3 promote, robust [3,3,3,3], controls reject on all cells. Raw artifact: `data/awi_mech_v5.json`; run wall 31 min.


### Experiment result - awi-mech-v6 `[MEASURED]`

Predeclared Env-B cross-domain replication (the E8 precondition): `env/warehouse.py` — weekly physical inventory, hidden inbound pipeline lag (order at t arrives at t+D, queue not in obs) — same conservation-fingerprint class as settle_delay in a non-economic ontology. Endpoint amended pre-results to `next_arrived` bin-miss (arrived_t is observed; on_hand_{t+1} does not isolate the mechanism).

Result: `CROSS_DOMAIN_SUPPORTED`. Detection 6/6 cells promote at exactly true lag with residual err=0.00; delay-1 controls find lag=1 correctly (no cross-fire). Composition at oracle level on all 6 cells: pipe_det = pipe_oracle = 0.000 arrived-bin miss vs stale 0.60-0.63, pipe_wrong 0.58-0.61. `validate_warehouse` correctly promotes 6/6. Decision eval: reorder-with-inbound-credit wins on D=3 (359.4 vs naive 332.6) but ties naive on D=5 — 1-step arrival credit under-damps deep queues; deeper in-transit accounting is an open item. Raw artifact: `data/awi_mech_v6.json`.


### Experiment result - awi-mech-v7 `[MEASURED]`

Predeclared stochastic-conservation test: Env-B pipeline with jittered delay (order at t lands at t+D+U{0..j}), D=3 x j={0,1,2}, 3 seeds. j=0 anchors v6 (exact replication: 0.000 vs 0.65 stale).

Result: `NOISE_BRITTLE detection, NOISE_ROBUST compose`. The scan's argmin localizes inside the jitter support on 6/6 jittered cells (j1: lags 3/4/4; j2: 5/3/4 — residual dip ~7-10 vs ~11-13 elsewhere), but the exact-conservation promotion gate (err <= 0.6*err0) rejects all 6 — it cannot distinguish jittered-real from absent. pipe_det falls back to lag-1 (0.56-0.58 ~ stale). Oracle jitter-law compose (modal-bin over the 2^{j+1} configs) scores 0.33-0.36 vs stale ~0.60 — the mechanism stays load-bearing under noise given the law. Design finding en route: mean-of-configs compose loses to point-lag under 0/1 bin loss; modal prediction is the correct Bayes rule for the metric. Named next: v8 = relative-dip detection gate + jitter-law estimation, then re-measure. Raw artifact: `data/awi_mech_v7.json`.


### Experiment result - awi-mech-v8 `[MEASURED]`

Predeclared detection-gate repair (relative-dip promote <=0.5 / defer <=0.7 of peer-mean ratio + contiguous-width j_hat), regression-checked on archived v6/v7 score dicts before fresh collection. Result: `DETECTION_PARTIALLY_REPAIRED`. Regressions clean (0 j0 flips, controls promote-at-1, shuffled-order control rejects). Fresh cells D=3: j=0 promote 3/3 (0.000 miss); j=1 defer 3/3 with argmin in-support and **j_hat=1 exact on all seeds** — end-to-end pipe_det(d_hat,j_hat) matches oracle jitter compose on 2/3 seeds (0.356/0.361 identical) and beats stale 3/3; j=2 and j=4 reject 3/3 (dip ratio 0.79-0.86 dilutes over widening support; pipe_det falls back ~0.57 vs stale ~0.60 — vacuous edge). Oracle jitter compose stays flat ~0.34 at all j: the mechanism remains load-bearing; detection is the only failing stage. Structural conclusion: single-lag residual dip is the bottleneck — a joint (d,j) assignment/window detector is the named next step (v9). Raw artifact: `data/awi_mech_v8.json`.


### Experiment result - awi-mech-v9 `[MEASURED]`

Predeclared joint (d,j) window-assignment detector (greedy interval matching + parsimony selection — narrowest matching window). Result: `DETECTION_REPAIRED / JOINT_DETECT_SUPPORTED`. Regression on regenerated archived probes: j=0 cells 12/12 exact promote, jittered 14/15 promote (j<=2: 9/9; j=4: 2/3 + 1 defer), delay-1 controls promote-at-1, shuffled control defers not promote. Fresh cells D=3 x j={1,2,4,6}: exact (d,j) at j<=2 (pipe_det == oracle miss on all 6 cells), in-support (3,3) at j=4 (<=1.04x oracle), degraded-but-compose-adequate at j=6. Validate gate promotes 12/12. En-route design finding: window matching tests containment only — parsimony selection (minimum j among low-resid cells) is what localizes; raw argmin picks (0,5) trivially. Verdict: the lifecycle now works under stochastic conservation up to the widest tested jitter; detection is no longer the failing stage. Caveat: one-sided uniform jitter only. Raw artifact: `data/awi_mech_v9.json`.


### Experiment result - awi-mech-v10 `[MEASURED]`

Predeclared decision-level mechanism value: deep-queue inbound credit (order = target - on_hand - E[inbound over lead time]) vs shallow next-week vs naive on warehouse reorder, cells (D,j) in {(3,0),(3,1),(5,0),(5,2)}. Result: `DEEP_CREDIT_NOT_LOAD_BEARING` — deep_oracle beats shallow on 1/4 cells; deep_det vs naive 2/4. The in-transit credit is correct base-stock theory but loses under the naive reorder convention: target=70 is an implicit over-buffer, so crediting the queue drops on_hand toward target - lead_demand ~ 0 -> stockouts 0.46-0.51 (vs naive 0.09-0.12). Decision value of mechanism knowledge is target-calibration-dependent — mirror of v5's finding in the opposite direction (decision surfaces tolerate prediction error AND reject prediction perfection under convention mismatch). Detection stayed perfect: exact (d,j) on all 4 cells. Raw artifact: `data/awi_mech_v10.json`.


### Experiment result - awi-mech-v11 `[MEASURED]`

Predeclared calibration-controlled decision value: each reorder arm tunes its own target on a sweep ({40..160}, 4 calib seeds), evaluated at argmax on 8 held-out seeds. Result: `MECHANISM_DECISION_VALUE_REAL` — deep_oracle beats naive on 4/4 cells (+19 to +70 reward) AND on stockout 3/4 (0.10 vs 0.21 at d5j2); the frontier gap grows with pipeline depth. deep_det == deep_oracle everywhere (detected (d,j) exact on all cells; one defer at (5,1) still beat oracle slightly). Calibrated targets shift up as base-stock theory predicts (deep S*=80-130 vs naive 40-70). The v10 negative is fully explained as target-convention artifact. Shallow next-week credit collapses below naive at depth (201@40 at d5j2) — partial mechanism knowledge can be worse than none. Raw artifact: `data/awi_mech_v11.json`.


## 2026-12-09 — awi-mech-v12 `[MEASURED]` EPISODIC_DETECTED_NOT_LOAD_BEARING

Fourth (last) signature family: whale churn episodic events. `scan_whale_churn` promote 4/6 fired cells (3/3 at w=0.4, rate-limited 1/3 at w=0.2), w=0 control rejects 3/3. Composed whale arm bit-identical to stale everywhere (expected correction sub-bin); all arms miss 100% of event months — mechanism value is unpredictable timing. Four-family identifiability x impact matrix complete. Artifact `data/awi_mech_v12.json`.


## 2026-12-09 — awi-mech-v13 `[MEASURED]` DRIFT_CONFUSED_AS_JITTER / SEGMENTED_REPAIR

Nonstationary delay step 3->5: whole-scan reads it as (3,2) jitter (identical to matched-jitter control) but segmented half-probe scan recovers (3,0)/(5,0) exactly, drift flag 3/3, zero false flags on stationary cells. Ambiguity is load-bearing: jitter compose on step = 0.36-0.66 miss vs 0.000 step-aware; wrong-type harm symmetric. Third detection class (regime-change) added to the family matrix. Artifact `data/awi_mech_v13.json`.


## 2026-12-09 — awi-mech-v14 `[MEASURED]` CONDITIONAL_CONFUSED_AS_JITTER / LANE_SCAN_EXACT

Order-size-conditioned bimodal delay {2,5}: whole-scan reads it as uniform jitter on all cells; per-order-lane conditional matcher recovers (2,5) exactly 3/3 and rejects 6/6 uniform cells. cond_det compose 0.000 vs jitter-compose 0.41. Detection is now class-identifying (window/conditional/segments disagree diagnostically). Artifact `data/awi_mech_v14.json`.


## 2026-12-09 — awi-mech-v15 `[MEASURED]` COMPOUND_DECOMPOSED

Step+jitter compound: segmented scan recovers (3,1)/(5,1) exactly with drift=True on all cells — both mechanisms' parameters simultaneously; zero false flags on jitter controls. Joint step+jitter compose beats wrong-type 3/3 (0.32-0.36 vs 0.35-0.38, floor-limited). Detection decomposes temporally-separated superposition under concurrent noise. Artifact `data/awi_mech_v15.json`.


## 2026-12-09 — awi-mech-v16 `[MEASURED]` CONDITIONAL_JITTER_DECOMPOSED

Non-separated compound (conditional bimodal + per-lane jitter): (d_f,d_s,j) grid recovers (2,5,1) exactly 3/3, zero false flags on 6 control cells, joint compose best on all compound cells. With v15, both compound forms decompose — the detector taxonomy is closed on every named class. Artifact `data/awi_mech_v16.json`.


## 2026-12-09 — awi-mech-v17 `[MEASURED]` LATENT_LANE_DECOMPOSED

Hidden per-episode delay lane {2,5}, no observable marker: per-episode argmin-lag clustering recovers [2,5] promote 3/3 (clean=1.00); uniform jitter rejects (every episode shows full spread); stationary gives single-lane defer. Adaptive online lane inference: 0.04-0.05 miss vs 0.43-0.63 jitter/stale — near-oracle after ~2 landings. Detection is now marker-agnostic. Artifact `data/awi_mech_v17.json`.


## 2026-12-09 — awi-mech-v18 `[MEASURED]` LATENT_JITTER_DECOMPOSED

Hidden lanes + jitter: per-episode (d,j) argmin clustering recovers [2,5]+j1 exactly 3/3; margin gate (winner vs other lanes at same width) separates true lanes from uniform-jitter flat-landscape slices (jit24 defers 3/3 — a specificity failure caught pre-results by the control and repaired). Adaptive compose wins 3/3. Taxonomy closed through every named superposition. Artifact `data/awi_mech_v18.json`.


## 2026-12-09 — awi-mech-v19 `[MEASURED]` RAMP_DETECTED_AS_DRIFT / RAMP_COMPOSE_EXACT

Linear delay ramp (staircase of micro-regimes): whole-scan reads
(3,1) jitter; segments flag drift 2/3 with mid-lag signature
(3,0)/(4,0) — distinguishing ramp from step's endpoint (3,0)/(5,0).
PipeLagRamp (booking-week delay function) exact 3/3; step-compose
costs 0.33-0.68. Zero false drift on stationary. Nonstationarity
frontier closed. Artifact `data/awi_mech_v19.json`.


## 2026-12-10 — awi-mech-v20 `[MEASURED]` LEAKAGE_DECOMPOSED

Broken conservation (drops): (d,j,p) leak-aware scan recovers lag
exactly 6/6, invokes no leakage on 9 clean cells; halves compose
miss at p=0.3 (0.14 vs 0.31). En-route fix: fit-quality-aware
parsimony (within-2x-of-best) — borderline no-leak fits were
beating near-perfect leaky ones. Conservation frontier closed on
every regime. Artifact `data/awi_mech_v20.json`.


## 2026-12-10 — awi-mech-v21 `[MEASURED]` CLASS_CORRECT

Unified class detector: classify_delivery() returns the exact
mechanism class on 21/21 cells x 3 seeds (stationary/jitter/
conditional/latent/drift/leaky + step+jitter compound as flag
union). Dispatch rule: specific scans fire flags, window baseline
suppressed when a specific scan explained the data. The taxonomy
is now callable machinery. Artifact `data/awi_mech_v21.json`.


## 2026-12-10 — awi-mech-v22 `[MEASURED]` UNION_DEGRADES_GRACEFULLY

3-way compound (conditional+jitter+slow-lane drift): 19/21 recall,
0 false flags; full union on 2/3 seeds. Two repairs: lane-aware
leaky scan (pooled leaky false-fired on jittered lanes) and
lane-aware conditional segments (one lane's step was masked by the
other's shared support; drift now fires on half-disagreement at
defer level). Scans now compose dimensionally. Artifact
`data/awi_mech_v22.json`.


## 2026-12-10 — awi-mech-v23 `[MEASURED]` TRANSFER_CHANNEL_LIMITED

Cross-ontology detector transfer: economy records adapted to (O,A)
flow-pairs (O=rev_seq, A=derived inflow) run through the warehouse
window-matcher. Under a clean wait-only channel the scan promotes
at the exact settle lag on 10/12 cells (resid 0.01-0.03); under
the scripted founder policy (48-77 holey months) it fails closed
with one phantom-jitter flag. scan_settle_lag remains the correct
economy detector — hole-tolerant by skipping uncomputable months.
Boundary: detector generality is channel-quality-gated, not
mechanism-limited (the A[t]~rev[t-D] identity is exact wherever
computable). Artifact `data/awi_mech_v23.json`.


## 2026-12-10 — awi-mech-v24 `[MEASURED]` MASK_INSUFFICIENT

Masked window-matching on holey economy channels: the validity mask
repaired the estimator (exact-lag argmin under founder, phantom
jitter eliminated) but only 0-8 of ~18 orders survive full-window
verifiability at >50% hole rates -> evidence floor defers. Deeper
boundary: per-order attribution needs more channel completeness
than per-month identity checking; each ontology keeps its
channel-appropriate detector. Artifact `data/awi-mech-v24.json`.


## 2026-12-10 — constitution reconciliation `[REPO]` ADR-010 written, pins restored

Found `test_contract_valid` failing on the Dec-9 merge artifact:
pins were written against master's ops lineage; this branch's
post-ADR-009 ops evolution flagged 8 drifted protected paths, and
C18 cited a missing ADR-010. Reviewed each master->HEAD delta (all
hardening — conditional transitions, TOCTOU fixes, finite-value
guards, file-lock persistence, tenant-access scoping, venture-scoped
events from 620205b), wrote ADR-010 scoped to THIS tree (ports the
operator's verbatim 620205b review; batch_tx explicitly absent and
not claimed; flags kernel.py:1024 `actor=` asymmetry as known-risk),
added the contract decision entry, re-pinned. `validate_contract`
now valid; 27/27 constitution tests + 130/130 ops-adjacent tests
green. Commit `e40032e`.


## 2026-12-10 — review-gap houzz coding continued `[MEASURED]` interim 0.444 (9 negs)

The agent-executable proposal `3cf7d21d2e33bf74`
(houzz_negative_review_unanswered_rate, pred 0.55) early-stopped
2026-11-11 at 6 negs / 0.667. Continued the preregistered scan: 81
more profiles evaluated across 3 new scans (Dallas GC p1 + plumbers
p1-3), 6 flagged, coded 3 more negatives (Homecorp 2x1star BOTH
answered; CodyAndSons 1x1star answered; Rockaway 0 negs; Goloudon
dedup; ScottsdaleAZ/NaplesFL flagged profiles excluded out-of-metro).
Cumulative: 9 negs, 4 unanswered = 0.444. Dallas pool functionally
exhausted (deeper pages flag 0); the <20-neg bound won't bind —
Houzz skews positive, consistent with the prediction's own
platform-skew failure mode. Outcomes event 037ff0cd89929d84
(interim — close remains operator's). Result moves toward the
prediction (0.55 vs realized 0.667->0.444 as n grows; engaged pros
DO respond — both Homecorp 1-stars had owner rebuttals).

## 2026-12-10 (cont.) — mail_poll #36 + houzz n+1

Operator approved pending item #36 (mail_poll) in the cockpit;
approval_exec issued the 1h grant and sync_inbound ran under it:
one inbound message captured — noreply@email.openai.com,
correctly quarantined as unknown sender. No prospect replies, no
new bounce notifications for the two transient-retry sends
(hello@crammify.com, press@goalsapp.store) — either delivered or
bounces route outside the polled folder. reply_rate stays closed
at 0/25.

Fort Worth GC listing scan (evidence 91d8543506f4f1fc): 36
profiles, 4 flagged — Goloudon/Homecorp/Rockaway already coded;
1 new in-area: AY DEVELOPMENT (Dallas, 8 revs) -> 1x1-star
UNANSWERED (customer: 45K paid, project abandoned, "received no
response"; review JSON has no comments field). Cumulative:
10 negatives, 5 unanswered = 0.500 vs pred 0.55. Outcomes event
7e3cde66eea7276a. The engagement split sharpens: the only
unanswered cluster is low-engagement profiles (<10 revs); all
high-engagement profiles answer their 1-stars. Stop rule still
unmet (n<20 negs); DFW GC listing space near exhaustion —
interim, close remains operator's.

### houzz_negative_review_unanswered_rate — continued 2026-12-10 (second pass)

Austin + Houston/SA GC coverage added. Scans:
- e2012d4f7be2576c Austin plumbers+GC p1: 27 profiles, 3 flagged
  -> coded ACE Remodeling 1x1star UNANSWERED (obj 2245686, no
  comments field; delays/comms/cost overruns), Gladius 1x1star
  UNANSWERED (obj 1817020, 33% over quote, no comments), THA
  1x1star ANSWERED (business clarification in comments[].htmlBody).
- 5d91d4856d144f09 Houston GC p1 + SA GC p1: 27 profiles, 3 flagged
  -> Reyes/RAM/Cleve all 0 negs in rendered set (4.x-star tails).
- fa9c422a77e63d36 (Austin p2 + Houston plumbers p2 + FW GC p2,
  32 profiles, 2 flagged) + ffa97bedab2ff976 (SA plumbers p2 +
  Houston GC p2, 18, 2 flagged): all 4 flags OUT-OF-METRO bleed
  (Los Gatos CA, Edina MN, Chicago IL, Elm Grove WI) — excluded.

TEXAS POOL EXHAUSTED: Dallas p1-4, FW p1-2, Houston plumbers p1 +
GC p1-2, SA plumbers p1-2 + GC p1, Austin p1-2; p2+ yields only
national inventory bleed. Cumulative: 13 negatives coded, 7
unanswered = 0.538 vs pred 0.55 (abs err 0.012). Outcomes events
9445f8e4c5017c65 + 63162795a943aa34. 20 profiles coded total;
265 profiles scanned cumulatively. Stop rule: n<20 negatives but
the alternative bound (listing-pool exhaustion) is now demonstrated
across 4 metros — metric stays open; formal close is operator's.

### houzz_negative_review_unanswered_rate — STOP RULE MET 2026-12-10

Small-metro sweep (El Paso/CorpusChristi, Lubbock/Arlington,
Plano/McAllen, Amarillo/Waco, Midland/Killeen/Tyler/Abilene):
5 scans, 200 profiles, 12 flagged -> +8 negatives coded.

New codings (all 1-star): Milliken-ElPaso UNANSWERED,
LubbockConcreteCountertops UNANSWERED, E&M-Denton 2x BOTH
UNANSWERED ("left project unfinished and now unreachable"),
ChristianBass-Amarillo UNANSWERED ("stole items from my house"),
CreativeFinish-Midland 2x BOTH UNANSWERED, Burnett-Yantis
UNANSWERED. TopHat/Tuttle 0 negs; Cody/Goloudon/Homecorp/ACE
deduped.

*** PREREGISTERED STOP RULE MET: 21 negatives coded >= 20. ***
Final: 15 unanswered / 21 = 0.714 vs pred 0.55 -> signed err
+0.164. The prediction UNDERestimated the gap. Outcomes events
18f0afad112bf82e (+9445f8e4c5017c65, 63162795a943aa34 interim).

KEY FINDING — metro stratification: the unanswered rate is not
platform-uniform. Small metros (ElPaso/Lubbock/Denton/Amarillo/
Midland/Yantis ~85% unanswered, low-engagement pros <10 revs)
vs Dallas-area ~25% (marketing-engaged pros answer). The venture
thesis is metro-conditional: the response gap lives where pros
don't treat Houzz as a marketing channel. 26 profiles coded,
385 scanned. Formal metric close remains operator's per protocol.

### houzz corpus secondary analysis — the engagement confound (2026-12-10, analysis note, not a metric claim)

Cross-tabulating the 21 coded negatives by metro size and profile
review-count (confound listed in cf3bd3e2 failure-modes):

- small metros (ElPaso/Lubbock/Denton/Amarillo/Midland/Yantis):
  8/8 = 1.000 unanswered
- large metros (Dallas/FW/Austin/Houston): 6/11 = 0.545
- BY REVIEW COUNT: rc<10 -> 8/8 = 1.000 unanswered; rc>=15 ->
  4/8 = 0.500; rc 10-14 sparse (0 negs).

Every negative on a <10-review profile went unanswered, in EVERY
metro including Dallas (AY Dev 8 revs, HEB 4 revs). Review-count
and metro-size covary — n too small to separate, but both read as
the same mechanism: low-engagement pros do not treat review
responses as part of the job. The venture targeting spec sharpens:
filter on profile engagement (review count), not geography. This
analysis refines — does not replace — the cf3bd3e2 forward test,
which still controls for the correlation by sampling new metros.
---
## 2026-12-10 awi-dec-v1 — DETECTION_DECISION_VALUE_SUPPORTED [MEASURED]
Paired aware-vs-blind base-stock on bitwise-identical warehouse streams (3 seeds x 8 eps x 8 cells, 2-episode detect warm-up). Pooled delta +67.8/ep, 7/8 cells > +0.5, control_d1 exactly 0.00, 24/24 positive. Lead-correction (window d+j) carries most of the gain; flags add conditional batching (>=18 fast-lane) and leak inflation. First decision-level positive for the detection line. data/awi_dec_v1.json
---
## 2026-12-10 awi-dec-v2 — CROSS-ONTOLOGY DECISION_VALUE_SUPPORTED (weak) [MEASURED]
Economy settle-lag paired probe (3 seeds x 10 eps x 4 cells, horizon 24). Pooled non-control delta +0.913, 3/3 positive, control_d0 exactly +0.000, D_hat exact 9/9. Channel: survival-gate margin (d6 gate rate 0.14->0.05) + death reduction (17->12), not lead-time ordering. One negative seed-cell (d4 s2101: reserve oversizing). data/awi_dec_v2.json
---
## 2026-12-10 awi-dec-v3 — wh HISTORY_CHEAP / ec AMBIGUOUS [MEASURED]
Warm-up sweep on the paired decision probes (3 seeds; wh 4 cells x {1,2,4,6}, ec 3 cells x {1,3,6}). Warehouse: warm=1 is already best on all cells (delta/ep +170/+92/+143) — detection pays immediately. Economy: non-monotone, sign-unstable (d6 -0.82/+0.88/+0.11) — premature detection harms, late detection starves the window. Decision-level transfer bounded in stability, not just strength. data/awi_dec_v3.json
---
## 2026-12-10 awi-dec-v4 — engagement-rule ablation: DETECTION_WRONGLY_PROMOTES [MEASURED]
4 rules x 3 cells x 2 warms vs blind (3 seeds). Promote-gating kills d6 warm1 harm (-0.82->+0.46); half-reserve fixes d4 warm3 (-0.27->+1.65) but weakens d6w3; cashfrac degenerates to blind (~0). No static rule dominates -> channel needs joint confidence-gating + horizon-aware graduated reserve. data/awi_dec_v4.json
---
## 2026-12-10 awi-dec-v5 — joint rule: PARTIAL [MEASURED]
Promote-gate + horizon-clip reserve. d6w1 harm fixed (-0.82->+0.50), d6w3 edged up (+0.885), but d4w3 -0.265 identical across gated/clip variants — only v4's half-reserve fixed that cell (+1.65) at cost to d6w1. Detection exonerated; the economy channel is transform-limited. data/awi_dec_v5.json
---
## 2026-12-10 awi-dec-v6 — third ontology SUPPORTED + transform-dependence [MEASURED]
FunnelEnv (new env/funnel.py) bullwhip cells: pacing beats reactive on stationary +184, jitter +48, conditional +249, drift +147; control exactly 0; detection 18/18. BUT drop20 -228: leak inflation (order*1/(1-p)) wastes lead_cost under a demand ceiling — excess arrivals expire. Program lesson: detection transfers across ontologies, the decision transform does NOT. data/awi_dec_v6.json
---
## 2026-12-10 awi-dec-v7 — transform frontier: ONE_RULE_SUFFICES [MEASURED]
3 paced variants x 6 funnel cells vs blind (3 seeds x 8 eps). Flag-gated exploits never fire wrongly -> full detect+exploit IS the oracle (headroom 0.0). Refined v6's drop20: -228 was cash-exhaustion death during pipeline-fill (x1.33 spend died wk~3 on 2/3 seeds), not expiry alone; mild inflation still halves value (+68 vs +135). Transform risk = solvency constraint, not selector problem. data/awi_dec_v7.json
---
## 2026-12-10 awi-dec-v8 — triple rule: PARTIAL but uniquely all-positive [MEASURED]
Promote+half+clip: d4w1 +3.12, d4w3 +1.65, d6w1 +0.81, d6w3 +0.43 — the ONLY rule non-negative on all four cells (fails dominance only on d6w3: +0.43 vs +0.88). The economy channel now has a safe-anywhere transform; residual gap = (D,horizon)-coupled reserve fraction. data/awi_dec_v8.json
---
## 2026-12-10 awi-dec-v9 — solvency bound: CELL_DEPENDENT [MEASURED]
start_cash {40,60,90,150} x 4 funnel cells. stationary_d3 positive at ~cash90 (cash40 +18 = mutual-death artifact); conditional_bulk pays everywhere (+18..+573); drop20 inflation transform negative at ALL cash levels (-151..-375). Funnel decision value is runway-conditional AND transform-conditional. data/awi_dec_v9.json
---
## 2026-12-10 awi-dec-v10 — CLASS_LABELS_LOAD_BEARING [MEASURED]
Missing ablation closed: lag-argmin-only arm vs full classify_delivery arm on v1's 8 cells. Ratio 0.14 — class machinery carries ~86% of decision value. Bookkeeping suffices only on stationary (identical +150); HARMFUL on jitter (-82) and compound (-41); zero on drop30 (no leak handling). The flag-conditioned exploits + promotion gate ARE the value. data/awi_dec_v10.json
---
## 2026-12-11 awi-mech-v25 — THRESHOLD_DETECTABLE [MEASURED]
Second fingerprint class opened: regime threshold (demand flips on hidden installed-base K). New detector awi/funnel_scan.scan_demand_break — pooled two-segment + paired per-episode vote. 4/4 threshold cells promote on 3/3 seeds (incl. weak +50% jump); 6/6 week-step confounds -> time_step; 0 control false promotes. Design lessons measured: pooled-SSE axis compare too weak (0.909v0.893); free-fit dispersion needs range normalization; paired vote on pooled candidates is the working test. data/awi_mech_v25.json
---
## 2026-12-11 awi-dec-v11 — SUPPORTED + AXIS_ATTRIBUTION_FREE [MEASURED]
Threshold decision value: +48.6/ep pooled (4/4 cells, ctrl 0) via crossing anticipation. But misattribution FREE: paced ordering saturates demand cap -> customers~mu*week -> policy re-couples axes; vote loses evidence (aware itself misclassified 6/6 step seeds); customers K_hat is a correct week proxy. Detection quality is policy-dependent. data/awi_dec_v11.json
---
## 2026-12-11 awi-dec-v12 — SUPPORTED + ATTRIBUTION-FREE (2nd) [MEASURED]
Exposure threshold (agent-controlled crossing) + scan_demand_break3 (3-axis normalized dispersion). +51.0 pooled, 4/4 cells, ctrl 0. Harm pattern inverted: naive loses via DIFFUSE break position on k40/step (-7..-33), wins on exposure where vote abstains (+3..+80). Paced spend couples ALL monotone vars to calendar. Wrong-axis/right-time > right-axis/wrong-time. Threshold class closed at diminishing returns. data/awi_dec_v12.json
---
## 2026-12-11 awi-dec-v13 — reversible regime: SUPPORTED +138.8 [MEASURED]
Decayed ad-stock threshold (A_t = decay*A + leads; regime hi while A>=K; hidden decay). scan_adstock_threshold: decay-grid x A-axis break-fit vs week confound — exact decay recovery (0.9->0.9, 0.85->0.85). Paced records collinear -> detector deferred everywhere on iter 1; shared seeded per-episode spend multipliers (0.5-2.5x) restore identifiability = EXPLORATION RENT, identical across arms for fair pairing. Transform decomposed: unbounded entry push died (solvency recurrence); pure sustain lost easy cells; final = max(est,1.2*r*) + cash-fraction-bounded push + profitability gate (scan's own segment means decide WHETHER to sustain — first transform with internal economics). 3/3 scored cells positive (+110/+530/+54), unprofitable gated +0.0, confound +0.0, control 0.0, 0 deaths. Threshold class CLOSED. data/awi_dec_v13.json
---
## 2026-12-11 awi-dec-v14 — hysteresis band: BAND_VALUE_NOT_SUPPORTED [MEASURED]
Band-aware maintenance (entry at k_up, sustain at k_dn) vs v13 single-K: pooled -124.9, 0/4 cells positive. Structural negative: (a) cheap-hold can't bind when serving>=sustain (order=mu_hi holds A>>K_dn free); (b) the only binding geometry (K_dn(1-d)>mu_hi) is undetectable — regime unreachable under probe trajectories, flat 3/3; (c) band edge only observable by lapsing — monotone spend gives 0 exits; deliberate descent costs more than the edge saves, scaling with band depth. Pooled break lands ~K_up (band-trap prediction falsified); entry/exit medians invert under wrong d_hat (guard added). Design iterated: k60 cells never bound (A_ss>K_up at 0.6x); k240 entered too late (wk25+); probes gated on sustain+evidence. Threshold class FULLY closed. data/awi_dec_v14.json
---
## 2026-12-11 awi-mech-v26 + awi-dec-v15 — seasonal class: DETECTABLE + SUPPORTED +292.4 [MEASURED]
THIRD fingerprint class opened+closed in one arc: periodic demand mu_t=mu*(1+amp*sin). scan_demand_season (quadrature fit, must beat flat+week-break): 4/4 cells x3/3 seeds, exact P recovery (8/8/12/16), amp ~2%; step+threshold confounds flat-reject; no spend multipliers needed (demand exogenous — week IS causal axis; policy-dependence bound n/a). Decision: forecast-ahead ordering for arrival-week demand pays +181..+545/ep, amplitude-scaled; control/step 0.0; 0 deaths. Largest single-protocol decision value measured. data/awi_mech_v26.json, data/awi_dec_v15.json
---
## 2026-12-11 awi-dec-v16 — composed arm: COMPOSED_SUPPORTED +237.3 [MEASURED]
The integration claim: one arm runs all four scans (season, adstock, break3, classify_delivery), dispatch precedence season>adstock>threshold>lag>baseline. 3/3 scored cells positive (season_p8_a05 +622.9, decay90_k200 +530.0, threshold_k40 +23.6), zero misattribution harm, control +0.00, prudence clean. Composition findings: (a) anticipation sized to FORECAST level (mu_hi_hat) not multiplier — 2x-est overbook measured -62/ep on week_step_10, forecast-sized +9.6; (b) runner-up customers-axis hedge = cost-free adoption clock for wrong-axis calls; (c) wrong-axis forgiveness survives composition (threshold cell earns +24 on a time_step dispatch). Two cells structurally unscorable (documented amendment, v14 pattern): lag_d5 ~0 (paced=paced baseline), decay90_k60 ~0 at mu=20 (serving sustains regime, v14 bound) -> decay90_k200. All three families now composed without harm — the detect->decide arc's terminal claim. data/awi_dec_v16.json
---
## 2026-12-11 awi-mech-v27 — cross-ontology transfer: TRANSFER_DETECTABLE [MEASURED]
Season+threshold detector families transfer to warehouse via a field-rename adapter (customers<-cum_sales, exposure<-cum_ordered, leads<-ordered) — NOT schema-gated, unlike the v23/v24 lag per-order attribution bound. Season: P=8/P=12 exact recovery; sales-threshold: threshold 3/3; orders-threshold: 'exposure' 2/3 (finer correct axis) + adstock 2/3 (cum_ordered IS the d->1 adstock limit — mechanistically right). week_step->time_step 3/3, delay_step+control flat, 0 misattribution. Channel-quality gate does not bind spectral/break families: week+demand + one monotone cumulative per axis is the whole requirement. data/awi_mech_v27.json
---
## 2026-12-11 awi-dec-v17 — composed arm in warehouse: COMPOSED_TRANSFER_SUPPORTED +48.4 [MEASURED]
The dispatcher (not the transform) ports: detected params re-parameterize a warehouse-native base-stock policy through the same precedence. 4/4 mech cells positive (delay_d4 +146.5, orders_k200 +32.2, sales_k120 +23.5, season +18.5), confound +21.6 positive, control +0.8. TWO measured transform failures fixed: (1) point forecast at w+h -> horizon integral [w+1,w+h] (sinusoid rising-leg under-ordering); (2) pooled mu_hat -> episode-local level x detected shape (reset draws demand_mu U(8,22) per episode). Grace: self.L set before dispatch — lag correction rides under any family label. Control's harmless adstock false-promote noted as adapter-path detection limitation. data/awi_dec_v17.json
---
## 2026-12-11 awi-mech-v28 — confounded channel: ENDOGENOUS_MISATTRIBUTION [MEASURED]
Economy tier: no clean demand observable; demand<-revenue is confounded by agent price/share actions. Measured both directions: (a) ENDOGENOUS promotes — control_flat -> 'adstock' 2/3 (agent's own spend->revenue footprint reads as ad-stock regime; detection true, attribution wrong-cause), price confounds promote 2/3; (b) exogenous partially survives — REGIME_GROWTH step -> time_step 2/3, demand_shock sinusoid 0/3 (smeared by integration x price). Transfer taxonomy closed: free-rename (v27 warehouse) / channel-gated (v23/24 lag) / confounded (v28 economy). Bound: under policy-confounded channels the arm would learn its own actions — needs an action-disentangled channel. data/awi_mech_v28.json
---
## 2026-12-11 awi-mech-v29 — self-knowledge deconfounding: PARTIAL [MEASURED]
The repair probe for v28's endogenous bound: demand<-Delta(sum_customers) flow + action-week interpolation mask (agent deletes own fingerprint). On identical records vs raw proxy: control_flat 2/3->clean 2/3, price_probe 2/3->clean 2/3 (transient noise masked), price_step STILL 2/3 (persistent repricing = permanent share shift, unmaskable without losing the tail), regime_step detected 3/3 (family shifts time_step->threshold/adstock — attribution is channel-dependent), season 0/3 on a third proxy (population-model bound, not just confounding). New failure mode: residual promotes cluster on exposure axis — masking outcome channel does not de-confound the instrument channel. data/awi_mech_v29.json
---
## 2026-12-11 awi-dec-v18 — confounded-tier decision value: MISATTRIBUTION_HARM [MEASURED]
Last matrix cell (3 ontologies x detection/decision/composition). Aware founder tilts on masked-adapter dispatch vs blind AND a detection-free NULL arm (the honest falsifier for 'generic investment bias on a passive baseline'). Measured: mech cell attrib margin +0.07 (detection adds real but small premium), but control_flat s41 aware -0.55 vs null — false-dispatch tax exceeds the margin. Bound: mechanism-aware founder < detection-free steady-invest founder on the confounded channel. Economy's monthly granularity also starves the tilt (~3 decision slots/4 eps). data/awi_dec_v18.json

---
## 2026-12-11 candidate-coverage audit + endpoint-bound synthesis [REPO/MEASURED]
Reconciled audit/ai_research_strategy_v1.json's 12 candidate classes against measured artifacts: 8 measured/screened, 2 governance- or bound-declined, 1 stale status repaired (JEPA marked 'not implemented' but aean/jepa.py + data/jepa_*experiment.json exist — measured as input-integrity machinery), 1 unverifiable claim flagged (audit asserts a compact-SSM negative with no artifact/manifest/registry entry — carried D09 text, not reproducible evidence). Synthesized the endpoint bound: on the measured triple (env x 1-step counterfactual labels x survival utility) any learned arm achieves at most the artifact edge (myopic labels) or nothing (delayed labels destroy it 1:1) — the ordering-endpoint search space is SATURATED not exhausted; unscreened classes would re-measure the label bound, not test new hypotheses. Re-open conditions recorded: real-decision endpoints, non-ordering bottlenecks (integrity gating, mechanism detection, evidence grounding), or a hypothesis that predicts decision gain without the myopic edge. Registry section added; audit statuses corrected and verified (ai_research_strategy verify: valid).
---
## 2026-12-11 terminus census — six-lane sweep of the remaining surface [REPO]
A coordinated six-lane audit of every cell that could still hold an unmeasured falsifiable hypothesis, after the endpoint-bound synthesis:
(1) CANDIDATE CLASSES — all 12 in ai_research_strategy_v1.json reconciled to artifacts or recorded declines (713e902).
(2) ENDPOINT ESCAPE — no unmeasured endpoint: eco_supply-v1 ran an ai_assisted arm (ridge-surrogate + UCB, +17.8% vs conventional +21.8% — lost); funnel/warehouse live inside the closed AWI matrix; aean-eb arm D empty BY DEFINITION (no qualified candidate exists to fill it); founder-bench/rhi suites: rules ship 5/5 skills, real-weight arms <=0.167.
(3) INTEGRITY GATING — flag rates measured (temporal_gate: single-field corruption 10-22% flag at ~6% clean FP; extreme 100%); decision utility is NON-FALSIFIABLE AS POSED — verdict scales with an assumed corruption rate the repo has no prior for; any number would be assumption arithmetic, not measurement. Declined.
(4) LITERATURE — all cited mechanisms either produced measured artifacts or are governance-bound (MASS needs multiple model lineages to merge; SkillDuet needs the suspended training loop; directive E was a media misattribution).
(5) WEIGHT-FREE HF — confirmed landed; encode/decode_structured is documented parity surface (no mixed-id producer exists — actions emit via EFM head logits). Qwen route itself retired by operator decision (row: docs/87 own-backbone spec).
(6) OUTCOME-SIDE CONTROL — implemented AND exercised: miss->recommend->apply->cross-link-guard all tested; prediction->outcome pairing live on 2 forward-window pairs (reply_rate -0.20 falsification, houzz +0.16). reopen_on_outcome never fired on real data because no regression has occurred — data-dependent, not a gap.
Also verified on this pass: docs/88 X1 KEEP-L2 / X2 DELETE-L3 / X3 KEEP-L4 / loop-ablation LOOP-NEUTRAL all measured; X4 gated on real outcome orders; docs/87 typed-rhi-v1 falsified (rules 1.0 vs learned 0.667 — learned decision surface unjustified on procurement); citizens-conditioned ranking head declined as capacity variation — every learned arm collapses under citizens DESPITE citizens64 being in the training configs (gru128_gate01 Holm-significant loss -0.315), so the bottleneck is the adaptive-response class, not data.
VERDICT: verified terminus. Every named experiment is measured, every candidate class reconciled, every open item is operator-gated (real orders, >=500 real decisions, disk/Colab, reviews). Focused suite green: test_ai_research_strategy + test_rsi_research + test_aean_eb 20/20.
---
## 2026-12-11 swarm-hypothesis-scan-v1 — coordinated enumeration through ops.orchestrate [MEASURED]
Executed a real coordinated research cycle through the repo's own swarm machinery (Orchestrator.swarm -> execute_wave(6 branches, max_workers=6) -> aggregate -> should_stop): attributed branches, isolated contexts, logged sub-decisions, wave record 186.85s / 0 failures (data/swarm_hypothesis_scan.json). Six disjoint coverage spaces enumerated for EMPTY CELLS: protocol-arm matrix, env-lever coverage, obs-field blindness, label-objective pairs, control-path exercise, registry cited-only remnant.
Shepherd classification of 36 raw cells: 35 = scan artifacts or bound-covered —
(a) protocol_arm 3 cells = naming noise (ranker_state is a checkpoint key; *_frozen variants live inside arm artifacts);
(b) env_lever 13 cells = bookkeeping state fields (total_produced/order_ewma etc.) + dynamics params inside already-measured cells (demand_season_phase is a rotation of the measured season family);
(c) obs_field 16 cells = structural — policies read env.state attributes, detectors index only the shift fields by design;
(d) control 4 cells — 3 scan artifacts (defer artifacts DO record citizen/defer flags, searched wrong names); 1 REAL cell: reopen_on_outcome has never fired on real data — already recorded as data-dependent (no regression exists to reopen; the miss->recommend->apply path is test-exercised).
(e) label-objective + registry-remnant: 0 empty cells.
VERDICT: no new falsifiable cell surfaces under exhaustive enumeration — the coordinated-swarm pass independently confirms the verified terminus. scripts/swarm_hypothesis_scan.py committed (instrument, re-runnable).

Instrument note: the first committed scan run was non-idempotent — its own artifact injected the flagged strings into data/*.json coverage space, masking cells on re-run (36 -> 17). Fixed by excluding the artifact file from _grep_files; re-run reproduces the true 36 cells. tests/test_swarm_hypothesis_scan.py: 4/4 (unit map, wave attribution, failure isolation, worker contract).
---
## 2026-12-11 outcome-loop real-data review — correct falsifier classification [MEASURED]
Ran outcome_loop review (read-only, no --apply) on the live aean-beta ledger: 4 proposals scanned; reply_rate (7fa02021953d) classified band=off_target with falsifier_check.crossed=True — realized 0.0 crossed the declared falsifier 'reply_rate below 0.05'; exactly one reopen_recommendation emitted (trigger=falsifier_crossed). The review half of reopen_on_outcome is now exercised on real data: the falsified metric correctly generates a revisit recommendation for the underlying outreach premise. --apply deliberately left to the operator (reopening a sprint the program closed is a venture-state decision, not instrumentation). This is the last unexercised path from swarm-hypothesis-scan-v1's control lane.

---
## 2026-12-11 jepa-channel-controls-v1 — SIMPLE_CONTROL_SUFFICES_SCREEN [MEASURED]
Predeclared adversarial control screen for the JEPA channel-consistency input-integrity gate. On the frozen aggregate comparison, JEPA mean small-corruption detection was only 0.1765 aggregate / 0.1694 tom / 0.1637 citizens, while schema_or_KNN scored 0.7353 / 0.8142 / 0.7214 under the same legacy same-clean quantile methodology; JEPA-minus-control deltas were -0.5588 / -0.6448 / -0.5577 in 3/3 configs, triggering the predeclared simple-control-sufficiency verdict. Clean rates were approximately matched in that legacy comparison (~0.03-0.06), and the union flagged extreme corruption at 1.0 everywhere. Decomposition: schema validity catches field_zero because that corruption violates positional token schema; KNN carries most bin_flip/scramble3 detection. Leakage-controlled split calibration remains the binding caveat: union detection stayed high (0.8031/0.8864/0.6306) but clean FP rose to 0.2955 aggregate and 0.3409 tom (citizens 0.0541), so the simple control is not deployment-qualified either. Consequence: the frozen JEPA channel-gate artifact no longer justifies JEPA as residual input-integrity machinery; any future neural gate must beat schema+KNN under separate clean calibration with paired per-sample scores. Artifact data/jepa_channel_controls.json sha256 9e458cffbf09e7405c7d8edc5abc4bf1e6f9f00bf7cf3dce12e1cbc1545fede9; no training, network, spend or frozen-artifact mutation.

---
## 2026-12-11 jepa-channel-controls-v2 — INCONCLUSIVE_SCREEN; no JEPA detection-power advantage [MEASURED]
Paired split-calibration follow-up closed the aggregate-only loophole from v1. The tiny probe trained inside bounds (251 rows, 2,145,289 model params, 3 epochs; JEPA loss 0.146412->0.049048; script runtime 162.957s). Deployment-calibrated small-corruption detection was schema_or_KNN 0.8031/0.8864/0.6306 vs JEPA 0.1742/0.2576/0.2793 across aggregate/tom/citizens (deltas -0.6289/-0.6288/-0.3513). The union had worse clean FP in aggregate/tom (0.2955/0.3409 vs JEPA 0.0909/0.1136) but better FP in citizens (0.0541 vs 0.1351), so the frozen tradeoff rule returned INCONCLUSIVE_SCREEN: 0/3 JEPA support, 1/3 simple-control sufficiency. Paired discordance was control-sided; JEPA-only corrupted-row flags were rare. Oracle-matched diagnosis (not deployable) isolated weak detection power: JEPA 0.1288/0.1288/0.1171 vs KNN 0.2954/0.3636/0.5856. Extreme detection: union 1.0 everywhere; JEPA 0.6818 aggregate, 1.0 tom/citizens. Interpretation: input-integrity is real, but JEPA channel consistency is not a superior detector here; simple controls are not deployment-qualified either because calibration shifts across seeds. Branch deprioritized; re-open requires a declared corruption/false-positive cost model plus paired detection-power and calibration advantage. Artifact data/jepa_channel_paired.json sha256 73ff09ed7a25ed75d162e420b8a711a316b4db5343efc73f49317391bcf94cab; run log sha256 cf9ca0222e18427e335d9f1b20bc140b812ae3271b18eb9f1e0e970a00e3a1e5; first attempt terminated silently after entering training under memory pressure (data/jepa_channel_paired_failed_run1.log), second completed.

---
## 2026-12-11 input-integrity-cost-surface-v1 — CONDITIONAL_COST_SURFACE_COMPLETE [MEASURED]
Transformed raw jepa-channel-controls-v2 detector scores into a predeclared cost-sensitive decision surface without inventing corruption prevalence or economic costs. Grid covers prevalence 0.001..0.2 and FP/miss cost ratios 0.01..10; reports per-detector bootstrap uncertainty, dominance and schema-centered pairwise break-even boundaries. Verdict: methodological surface complete; deployment decision not selected because real prevalence/cost evidence is absent. Aggregate/citizens show schema+PCA dominating JEPA/schema+JEPA; aggregate schema+KNN versus schema+PCA remains cost-dependent. Artifact data/input_integrity_cost_surface.json sha256 21c05b33705cdc41acb12cefc1af7aa2fed5489bb2c512098a0bdaa2ff41b6d2. No training/network/spend/external action.

---
## 2026-12-11 real-world-evidence-registry-v1 — valid, no qualifying source [MEASURED/REPO]
Machine-readable registry and strict validator created for 11 candidate decision-outcome evidence sources. No synthetic, inferred, duplicated, proxy or historical-observation-only rows count. Result: validator valid:true, any_source_currently_counts=false. Strongest public candidates are CAUSEE (QUT) and PSED five-cohort (ICPSR), but both require access/license/privacy/schema/independent-review validation before any decision rows can count toward the frozen 500-decision/20-venture neural re-entry gate. Prospective collection protocol included as a non-counting route. Registry NEURAL_ARCHITECTURE_RESEARCH/REAL_WORLD_EVIDENCE_REGISTRY.json sha256 2c826c374064a30920608a03e057a21031bf6be982b79abf75e47ed9fc2ec113.

---
## 2026-12-11 ranker-ssm-ordering-v1 — ABANDONED_BEFORE_EVIDENCE [REPO]
Abandoned the resource-efficient SSM action-ranker ordering screen before accepting evidence because the hidden-lag review showed the design bottleneck mismatch: ordering endpoints are already saturated by the myopia/endpoint bound, and training one-step transition heads does not isolate long-lag hidden settlement dynamics. Smoke/partial outputs are SMOKE_NOT_EVIDENCE and must not be interpreted. Implementation files were removed before evidence; no verdict. The correct replacement was predeclared as ssm-dynamics-hidden-lag-v1.

---
## 2026-12-11 ssm-dynamics-hidden-lag-v1 — SEQUENCE_MEMORY_NOT_SUPPORTED_SCREEN [MEASURED]
Predeclared continuous-input hidden-settlement-lag diagnostic completed. At primary scale 8, exact next-bin cash miss on lag3 was persistence 0.2903, ridge 0.5188, MLP 0.7124, GRU 0.6935, SSM 0.7312. Mean simple-baseline improvements: GRU -0.4032, SSM -0.4409; every SSM seed was negative and episode-cluster intervals excluded zero. SSM was cheaper than GRU (params ratio 0.883, train CPU ratio 0.807) and numerically stable, but mean cash improvement vs GRU was -0.0376. Sample scaling 4->8 improved GRU/SSM modestly but did not close the persistence gap. Runtime 117.686s wall / 51.578s process CPU. Artifact data/ssm_dynamics_hidden_lag.json sha256 8ddfe8d997d6fbaa1de6b48a78f75377489787629f54333d2da07a5dd95d7d09; run log sha256 dbc5cdc475ce3598f279da5031d2f2c7e21368f1e0da0a8cdd68baedbd8de1cc. Bounded synthetic negative only; no real-world economic-intelligence or qualification claim. Consequence: stop state-space/sequence-memory tuning on this endpoint unless a materially different bottleneck is predeclared.
---
## 2026-12-13 permutation-inference-audit-v1 — STATISTICALLY_UNSTABLE_PRIOR [MEASURED]
Exact sign-flip audit of 28 stored synthetic arm/table cells. Large ToM wins remained significant, but three normal-approximation loss labels flipped to nonsignificant after exact Holm correction. Artifact `data/permutation_inference_audit.json` sha256 `c4bb0567aecf090264ef9eb01272f639bf58776ff1d4987b4f13b821f6eb1a69`. Methodological only.

---
## 2026-12-13 action-divergence-effective-sample-v1 — broad divergence, narrow price mechanism [MEASURED]
617 ungated trt_w06 decisions. Overall divergence 0.958, so sparse-frequency hypothesis rejected; shifted_tom positive/negative counterfactual mass concentrated in PRICE(p0=0.6) at 0.957/0.996 top-pair shares. Artifact `data/action_divergence_effective_sample.json` sha256 `c71a8121dc018d6f230302e2cbdd5bb34b0f664514da2b3285f8f203fb2e08f1`. Diagnostic only.
---
## 2026-12-13 model-free-bandit-control-v1 — MODEL_FREE_INSUFFICIENT; price-endpoint signal [MEASURED]
Guarded bandit shifted_tom survival delta 0.000 vs rules (ranker reference +0.389); in_distribution -0.167. Citizen parity under guard is degenerate because gate fires from step 0; ungated bandit lost citizens -0.292 and both -0.167. Unexpected endpoint evidence: 14/192 guarded episodes return >20, 10 in shifted_tom, mean 81.25% PRICE in final 8 steps vs 18.99% across survivors. Artifact `data/model_free_bandit_control.json` sha256 `c5023b6bb4661101df3f6788510fbbf8c3330409d1615dbf64b0ac1f999b1dec`.

---
## 2026-12-13 evaluation-validity scout synthesis [REPO]+[MEASURED]
Read-only parallel scouts completed while predeclared compute ran. Findings: constructor-vs-GRU/ridge prediction superiority is already closed in the AWI series, so the queued mechanism-counterfactual experiment must be redesigned around cash-trough/spend-safety action ordering rather than return/valuation ordering. Simulator inspection broadened the competitor-pricing defect: every literal competitor C_PRICE parameter yields a hike under price*(0.6+p), not a cut; recursive cold-start predicts PRICE before observations; founder action counts do not decay inside the claimed bounded window; aggregate churn is price-insensitive while citizen churn is price-sensitive. Consequence: synthetic valuation improvements are not interpretable as architectural economic intelligence until these controls/repairs are isolated. Defer-spec-jitter remains running; ranker-tom-response-ablation smoke passed (12.45s, n=1 plumbing only) and is ready for full execution after jitter completes.

---
## 2026-12-13 ranker response ablation measured [MEASURED]
`ranker-tom-response-ablation-v1` completed in 1806.48s (artifact sha256 recorded in the manifest). Formal verdict `RANKER_TOM_EDGE_ROBUST_TO_RESPONSE`: survival deltas remain +0.389 legacy, +0.264 no-price-response and +0.319 price-aware-undercut. Scientifically, however, the valuation channel is artifact-sensitive: return gaps collapse from +36.80 legacy to +0.56/+4.08 under controls. Interpretation: simple recursive-response collapse is falsified for survival, but most valuation improvement was artifact-dependent; no economic-intelligence qualification is implied because broader no-cut competitor semantics, aggregate churn insensitivity and hike-only action support remain unresolved. Next constructive lane is cash-trough/spend-safety counterfactual ordering, not another valuation probe.

---
## 2026-12-13 ranker price-semantics sensitivity — strongest learned arm not robust [MEASURED]

`ranker-price-semantics-sensitivity-v1` completed in 139.77s. Exact legacy reference hash/protocol validation passed. Frozen `trt_w06_defer` pooled shifted-ToM survival delta versus paired rules moved from +0.3889 legacy to -0.1389 under full price/churn repair (95% CI -0.2938..+0.0160; retention -0.357). Full-repair return gap -1.348; cash-negative-tail gap +0.208. Verdict `RANKER_EDGE_SEMANTICS_SENSITIVE`. This is a synthetic sensitivity bound and frozen-checkpoint transfer test only; neither semantics arm is validated economics and no qualification claim is made. Artifact `data/ranker_price_semantics_sensitivity.json` sha256 `11853e22c27255a142bb86385a727b8d600b2acce74f228f0bac0d08f291dadf`.

Scientific consequence: valuation-ranker evidence cannot be promoted from either single simulator-semantics arm. Next constructive lane shifts to deterministic constructor residuals, beginning with a precommitted `(D,horizon)` settle-lag reserve-transform sweep on held-out seeds. Train-seed heterogeneity was large (s5101/s5202 zero survival in all full-repair cells; s5303 positive in three of four), but no action-trace mechanism claim is made.

---
## 2026-12-13 awi-dec-v19 reserve-transform sweep — held-out tradeoff real [MEASURED]

Frozen 5x2 reserve-fraction/horizon-clip grid, disjoint development/holdout seeds. Development maximin selected `f1_none` (min +0.757/ep, pooled +1.490/ep); held-out same arm fell to min -1.049/ep, pooled -0.313/ep. No frozen-grid arm passed all held-out gates. Verdict `TRADE_OFF_REAL_HELDOUT`. Detector reference exact-D rate 1.0 in every development non-control cell; control_d0 drift 0; f0 floor-only exactly zero. Interpretation: economy reserve-transform benefit is seed-fragile and same-seed sweep victories are insufficient decision evidence. Artifact `data/awi_dec_v19_reserve_transform_sweep.json` sha256 `75a84ac791c14b9ff81cad0edab9a6bf2311c51909fb730b3a5b7a09ab9d6c1f`. Validation: focused protocol tests 5 passed in 7.22s `[MEASURED]`.

---
## 2026-12-14 awi-dec-v20 whale-churn hedging — detection clean, decision value absent [MEASURED]

Frozen whale-hedging probe, 3 cells x 4 arms x 6 seeds x 32 paired episodes. Formal verdict `INCONCLUSIVE`; positive support absent and near-zero bounded. w0.4 oracle-blind reward -0.00119/ep CI95 [-0.00535,+0.00298], oracle-null +0.00042 CI95 [-0.00300,+0.00384], detected-null +0.00046 CI95 [-0.00139,+0.00231]; all whale-death deltas exactly zero. Control oracle drift zero, control false-promote rate zero, exact whale-event mismatch zero, blind w0.4 exposure 0.385 events/episode. Detection promoted in 93.45% of post-warm w0.4 rows. Hedging rarely bound (oracle any-throttle 32/192 episodes). Artifact `data/awi_dec_v20_whale_hedging.json` sha256 `870f45f822ab01ea1a0682de4e6d64ee711bfc0bc2bebab379d5f7a4ff5fa4d7`; runtime 8.962s. Interpretation: detection does not imply decision value; no post-hoc reserve tuning. Next: exogenous-instrument identifiability probe design, plus investigate full-system architecture contract failures.

## 2026-12-14 — randomized-instrument identifiability closure

`awi-mech-v30-randomized-instrument-probe` measured `RANDOMIZED_INSTRUMENT_IDENTIFIES_IRF` in 103.06s. Fixed probe timing was non-identified (incremental rank 0/3 in all seeds); randomized timing identified all three lags (rank 3/3 in all seeds). Normalized IRF RMSE means were 0.152 flat / 0.156 regime, with 8/8 seeds passing each nonzero random cell; base-WAIT zero-dose oracle placebo was exact in 8/8 seeds. This is synthetic same-simulator estimator consistency only — not independent causal truth, scan repair, decision value, real-world marketing evidence or architecture qualification. Research decision: close passive scan repair as a continuation lane and consolidate randomized assignment/estimand/delivery/placebo discipline into Gate-1 experiment infrastructure.

## 2026-12-14 — Gate-1 randomized-experiment infrastructure consolidation

Implemented optional `experimental_design` preregistration metadata in the canonical venture JSONL workflow. Randomized proposals now require assignment type, estimand, analysis population/plan, randomization unit, assignment rule/log reference, delivery measurement, attrition policy and structured negative-control declaration; nonrandomized proposals require confounding-control disclosure and may carry a negative control. Validation occurs at both write and ledger-load paths, with closed-schema, size and direct-identifier hygiene checks. UCR validates/forwards the metadata and the operator decision report renders it as declaration rather than execution proof. This is infrastructure consolidation of v30, not a causal-effect result or external authorization.

## 2026-12-14 — Gate-1 inbound arrival-provenance hardening [MEASURED]

`gate1-inbound-arrival-provenance-v1` was implemented and then post-commit hardened after a second adversarial review falsified the initial no-material-defect claim. The lane preserves valid server-reported IMAP `INTERNALDATE` as UTC-day `observed_at` with `reported_by_source` provenance while `known_at` remains local ingestion time aligned with the ledger validator. Missing, malformed and future transport timestamps fall back with explicit inferred provenance; dropdir rows disclose processing time; sender `Date` and file mtime remain untrusted.

The hardening repaired three measurement/security defects: UTC-based ingestion dates could violate the ledger local-day validator during a daily timezone window and permanently quarantine evidence as the watermark advanced; attacker-controlled bounce/opt-out text could pre-seed suppression for addresses outside the consent-bearing contact book; and missing or whitespace-empty `Message-ID` values collapsed distinct malformed replies into one degenerate dedupe key. Targeted regression tests failed before repair. Final verification: inbound suite **40 passed in 17.34s**; focused Gate-1 selection **131 passed in 58.57s**; live read-only dry runs unchanged (`reply_rate` n=25/censored=0 on 2026-12-09 and n=19/censored=6 on 2026-12-08). Artifact `data/gate1_inbound_arrival_provenance_v1.json` sha256 `44fb91070ed79c1b7b092b7eb868b8396467dfa1681d531228bd274954d530fd`.

Boundary: measurement infrastructure only. No network or live mailbox polling, external communication, history rewrite, stop-rule reinterpretation, production change, neural training, architecture evidence, real-evidence credit or spending. Residuals: `INTERNALDATE` is server-reported rather than independently observed truth, intra-day ordering is unavailable, persistent per-UID fetch stalls lack dedicated dead-letter observability, and spoofed transport mail can still suppress an already eligible contact because transport identity is not authenticated.

## 2026-12-15 — gate1-imap-fetch-stall-observability-v1 `[MEASURED]` RELIABILITY_OBSERVABILITY_REPAIRED

Small bounded continuation repair of the accepted inbound residual. Per-UID IMAP `FETCH` failures and malformed fetch responses now surface as `stalled_uid` plus `fetch_failed`/`malformed_fetch_response` diagnostics and a typed poll outcome (`kind=error`, `action=stalled`). The `(messages, watermark)` provider contract and fail-closed watermark semantics are unchanged; the stalled UID is retried rather than skipped. No automatic dead-lettering, network access or external action was introduced.

Verification: failing-first `3 failed, 40 deselected`; final focused Gate-1 selection **134 passed in 49.55s**; inbound suite **43 passed in 20.59s**; inbound+sync selection **47 passed in 15.20s**; live read-only `reply_rate` dry runs unchanged at n=25 on 2026-12-09 and n=19 on 2026-12-08. Full suite not rerun and not claimed. Artifact `data/gate1_imap_fetch_stall_observability_v1.json` sha256 `521c42d5914f5a8ff98ad695c713a24ab454870bf9678b05863f47b45a297bb4`.

Boundary: reliability/measurement infrastructure only. No architecture evidence, neural-training justification, stop-rule disposition, real-evidence credit, production change or spending. Residuals: only the first stalled UID is typed per poll; exception-level connection/login failures and non-OK SEARCH responses remain outside the taxonomy; persistent stalls still require retry/server recovery/operator intervention.

## 2026-12-15 — gate1-imap-search-stall-observability-v1 `[MEASURED]` RELIABILITY_OBSERVABILITY_REPAIRED

Small bounded continuation repair of the accepted fetch-stall residual. Non-OK IMAP `SEARCH` responses now record `imap:search`/`search_failed`; missing, non-list, non-bytes or all-nonnumeric SEARCH payloads record `malformed_search_response`; `poll_imap` emits a typed `kind=error`/`action=stalled` outcome. Empty byte SEARCH results remain clean no-mail outcomes, stale diagnostics are cleared at batch start, and the fail-closed watermark/retry semantics are unchanged. No automatic dead-lettering, network access or external action was introduced.

Verification: failing-first `4 failed, 43 deselected`; additional all-nonnumeric hardening failing-first `1 failed, 47 deselected`; final focused Gate-1 selection **139 passed in 162.06s**; inbound+sync selection **52 passed in 20.50s**; registry/architecture selection **25 passed in 23.50s**; live read-only `reply_rate` dry runs unchanged at n=25/censored=0 on 2026-12-09 and n=19/censored=6 on 2026-12-08. Full suite not rerun and not claimed. Artifact `data/gate1_imap_search_stall_observability_v1.json` sha256 `2b71f9487f5c4bb433d0fc0659373f331b0bc99df80e72a25dc1d84c8432fee8`.

Boundary: reliability/measurement infrastructure only. No architecture evidence, neural-training justification, stop-rule disposition, real-evidence credit, production change or spending. Residuals: exception-level connection/login/search/fetch failures remain generic errors rather than typed poll outcomes; persistent stalls still require retry/server recovery/operator intervention.

## Gate-1 reply-rate semantics disposition (2026-12-15) `[MEASURED]`

`gate1-reply-rate-semantics-disposition-v1` adopted ADR-013 after the operator delegated the decision. “Delivered” is interpreted as SMTP/kernel-accepted and not known hard-bounced at the measurement cutoff. The immutable result remains 0/25 accepted sends; the preregistered presumed-reachable reading is 0/20, Wilson [0.000,0.161]. Hard bounces are deliverability/list-quality evidence, not customer nonresponses. `min_n`/`stop_after` is not a faithful encoding of the relative stop rule. No JSONL event, closed result or metric registry row was rewritten.

Implementation: learning-readiness closed rows freeze evidence at result `known_at`; disclose close-time unreachable/reachable context; use the same non-superseded active evidence view as `metrics.compute`; label close-time versus present-tense dependency bases; and expose result metadata. Post-implementation review led to selector, id-guard, censoring-flag and wording hardening. Verification: learning-readiness **25 passed in 8.11s**; focused measurement/reporting selection **124 passed in 325.13s**; constitution verifier valid; supplemental full-suite result is not acceptance evidence for this lane.

Artifact `data/gate1_reply_rate_semantics_disposition_v1.json` sha256 `913c2637b90ca58345334bc06dba520535ec78ace089b0243565aa5604a8d5aa`. This is measurement governance only. It does not create real evidence, reopen the venture result, authorize outreach, justify neural training or change `NO_QUALIFIED_ARCHITECTURE` / `BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION`.
