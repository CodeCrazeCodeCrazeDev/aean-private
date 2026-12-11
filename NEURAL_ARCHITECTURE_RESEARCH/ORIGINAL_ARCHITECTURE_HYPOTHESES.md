# AEAN Original Architecture Hypotheses

## H-E1 — Carved evidence-decision substrate (active)

**Form.** A compact transformer/loop substrate with learnable non-negative sublayer gates \(g_u\ge0\) and bounded dense connections \(C\):
\[
z \leftarrow z + g_u\,y_u,\qquad
x_\ell = \mathrm{RMSNorm}(z_\ell) + \sum_{j<\ell} c_{\ell j} z_j,
\]
with row constraints on \(C\). Training may prune computation by driving gates toward zero.

**Hypothesis.** Entrepreneurial decision models under severe CPU constraints need heterogeneous, learned computation topology rather than uniform depth.

**Status.** Tiny-scale language-model CE support replicated on fresh seeds 101/103/107 (mean +0.2253 nats) `[MEASURED]`. Ordering-mechanism isolation and recurrent transfer are positive at head level, but both tested decision contexts rejected the gated-write mechanism (`ranker-gated-write-decision-v1`, `ranker-gated-write-defer-v1`) `[MEASURED]`.

**Complexity.** Structural gates add negligible parameters; dense connections are bounded. Removal benefits are untested locally.

**Falsifier.** If fresh-seed replication is not positive on every seed with mean >= 0.02 nats, branch returns to unadopted.

## H-E2 — Hybrid evidence-first entrepreneur operator

**Form.** Deterministic evidence ledger + statistical belief state + constrained planner; learned modules only rank actions where adaptation/search measurably helps:
\[
a_t=\pi_\mathrm{rules}(s_t,e_t)\quad\text{unless}\quad q_\psi(s_t,e_t,a)\ \text{passes defer, cost, risk, and evidence gates.}
\]

**Hypothesis.** The first useful entrepreneurial architecture is not a monolithic neural network; it is a governed hybrid where learned computation is narrow and auditable.

**Status.** Strongly supported as current operating direction by negative neural forecast evidence and bounded ranker results. This is a systems architecture, not a neural superiority claim.

## H-E3 — Mechanism-composing world model

**Form.** Base statistical transition \(T_0\) plus explicit mechanism corrections \(m_k\):
\[
T(s,a)=T_0(s,a)+\sum_k \lambda_k m_k(s,a),
\]
with detection proposing and held-out validation deciding promotion.

**Status.** Settlement-delay composition is a bounded positive result; price-latency was negative; feedback-delay (awi-mech-v4, `[MEASURED]`) completes the three-family matrix: detection generalizes across all three fingerprint types (6/6 correct-lag promotes on a deterministic input-side signature), but composition only helps when the mechanism is load-bearing at oracle level — true-lag features gave zero gain there, and `validate_promote` correctly declined 6/6. Rule: build iff identifiable AND load-bearing at oracle level; detection alone is not sufficient. The Env-B arc (awi-mech-v6..v11, all `[MEASURED]`) then demonstrated the lifecycle end-to-end on a second ontology (warehouse pipeline): exact replication under deterministic conservation (v6), detection brittleness under jittered conservation and a two-step repair — relative-dip gate (v8, j<=1) then joint (d,j) window-assignment detector (v9, exact through j=2, compose-adequate at j=6) — and calibration-controlled decision-level dominance (v11: +19..+70 reward over naive on 4/4 cells, deep_det == oracle; v10's negative shown to be a target-convention artifact). The fourth signature class — episodic whale-churn events (v12) — completes the fingerprint matrix: detectable by robust-baseline spike counting where the event rate suffices (w=0.4: 3/3; w=0.2 rate-limited), but maximally not load-bearing (oracle-w compose bit-identical to stale; every arm misses 100% of realized events). The discriminating variable across all four families is whether the mechanism's conserved quantity is **temporally positioned** — knowing *when* the mass lands is the value; an unpositioned event's existence carries none. The v13–v19 arc then closed the mechanism-class frontier: a delay **step** (v13) and a delay **ramp** (v19) are indistinguishable from matched-support jitter under the whole-probe window scan but separate exactly under segmented scanning (endpoint vs mid-lag late-half signatures), a **covariate-conditioned** bimodal delay resolves by per-order-lane matching (v14), **latent** per-episode lanes resolve by internal-consistency clustering with a lane-margin gate (v17–v18), and every pairwise compound (step+jitter, conditional+jitter, lane+jitter) decomposes (v15–v18). Mechanism **type** is itself load-bearing — a covering window is not the mechanism: wrong-type compose costs 0.2–0.7 bin-miss where the right type costs 0.000. This is architecture-by-construction, not dense neural emergence.

## H-E4 — Counterfactual ordering architecture screen

**Form.** Under the fixed pairwise-ordering objective that repaired the reward head's action ordering, compare token-sequence GRU, orderless token pools, and a continuous-input GRU on identical counterfactual action labels:
\[
\Delta\hat r=f_	heta(s,a_2,p_2)-f_	heta(s,a_1,p_1),\qquad
y=\operatorname{sign}(R_2-R_1).
\]

**Hypothesis.** If AEAN's learned value is action ranking rather than state forecasting, architecture should be selected on held-out counterfactual ordering, not language-model CE or closed-loop outcome alone. A sequence model must beat a capacity-matched orderless model and a continuous-feature control to justify its representation.

**Status.** `MEASURED`; `ranker-arch-ordering-v1` retained the GRU baseline: mlp128 mean delta -0.0338, capacity-matched mlp704 +0.0145 but failed seed/guardrail criteria, continuous input -0.1159 `[MEASURED]`.

**Complexity.** Same objective/data as the promoted w=0.6 head-level ranker; four arms, three fresh training seeds, one held-out eval seed. Token and continuous observations are recorded from the same environment state so labels are identical.

**Falsifier result.** No challenger was head-level promising under the frozen rule. The GRU remains provisional; orderless pooling and continuous inputs are rejected at this screen. Positive head-level evidence would still have required canonical decision evaluation.

## H-E5 — Shared AlphaAlgo/AEAN neural foundation

**Status.** `REJECTED` now. Shared benchmarks, provenance, and evaluation discipline: yes. Shared weights/core: no evidence and substantial negative-transfer/security coupling risk.

## H-E6 — Inkling normalization/local-mixing transfer

**Form.** Factorial behavioral flags inside the same capacity-matched LoopTF ranker: RMSNorm immediately after token embedding, causal depthwise kernel-4 convolutions on substrate branch/KV paths, and both:
\[
x_0=\mathrm{RMSNorm}(E(s)),\qquad y_\ell=\mathrm{DWConv}_{k=4}^{\mathrm{causal}}(u_\ell).
\]

**Hypothesis.** If Inkling's tiny-substrate gains reflect stable input calibration and local temporal mixing rather than CE idiosyncrasy, one component should improve held-out counterfactual action ordering under identical labels, parameters, and seeds.

**Status.** `MEASURED` by `ranker-inkling-ordering-v1` and `ranker-embnorm-ordering-v1`: embedding RMSNorm passed the predeclared mechanism rule inside LoopTF (+0.0476 mean sign accuracy vs identical control, all seeds positive, reward-MSE ratios <=1.166), but its minimal GRU transfer gained only +0.0182 mean and no seed reached +0.05. Short convolutions failed the ordering mechanism rule (+0.0159 mean and a 1.968 reward-MSE ratio), and the combined arm failed the risk guard (+0.0659 mean but ratio 1.479). No arm cleared the +0.05 GRU architecture challenge `[MEASURED]`.

**Consequence.** Embedding RMSNorm remains substrate-scoped mechanism evidence, not a competitive GRU architecture improvement; short-conv, combined, and GRU-transfer variants are unsupported on this endpoint. No decision-level or entrepreneurial qualification follows.

## Required qualification protocol for original hypotheses

### H-E1 carved evidence-decision substrate

- **Expected advantage:** learns heterogeneous computation topology under tight CPU/latency budgets; potentially preserves capability while pruning unneeded sublayers.
- **Known limitations:** tiny-scale CE gains may reflect optimization noise; gates may not actually remove work; donor's efficiency evidence depends on a pressure/removal schedule not replicated locally.
- **Computational complexity:** gates add O(S) parameters for S sublayers; dense depth connections add at most O(D^2d) mixing cost before pruning under the bounded local implementation. Removal benefits require an iso-FLOP test, not the current iso-step test.
- **Implementation path:** tiny loop-transformer substrate on pinned docs corpus; bitwise-paired control; fresh-seed replication; then interaction with embedding norm/short convolutions.
- **Baselines:** identical control substrate, DCA arm, combined arm, unlooped base.
- **Ablations:** gates only, dense connections only, no pressure, removal-aware iso-FLOP if branch survives.
- **Independent qualification criteria:** positive final heldout CE delta on every fresh seed with mean >=0.02 nats, then decision-level benefit under frozen entrepreneurial cases; CE alone cannot qualify.
- **Current implementation status:** fresh-seed CE replication and head-level ordering transfer are positive `[MEASURED]`; decision utility is negative under both raw PUCT and observable-defer contexts `[MEASURED]`; no entrepreneurial architecture qualification follows.

### H-E2 hybrid evidence-first entrepreneur operator

- **Expected advantage:** auditable evidence and defer behavior dominate brittle end-to-end neural prediction in low-data entrepreneurial settings.
- **Known limitations:** may miss nonlinear opportunities; operator workflow cost is nonzero; rules can encode wrong assumptions.
- **Computational complexity:** ledger/evidence operations are approximately linear in records; statistical state updates are constant per field; learned ranker cost is bounded per decision.
- **Implementation path:** Gate-0/Gate-1 workflow first; neural ranker only behind canonical defer and approval gates.
- **Baselines:** pure rules, rules+statistical forecaster, ungated ranker, human/operator recommendation where available.
- **Ablations:** remove defer gate, remove evidence provenance, replace statistical state with neural WM, remove planner/search.
- **Independent qualification criteria:** improved verified decision/outcome lifecycle on frozen cases without increased unauthorized actions, constraint violations, or unsupported claims; prospective prediction-outcome calibration required before bounded use.
- **Current implementation status:** current operating direction, not a neural superiority claim.

### H-E3 mechanism-composing world model

- **Expected advantage:** explicit sparse mechanisms are easier to validate and govern than dense monolithic dynamics.
- **Known limitations:** mechanism detection can overfit simulator idiosyncrasies; composition assumes approximate additivity; real entrepreneurial mechanisms may not decompose cleanly.
- **Computational complexity:** base forecast plus K mechanism evaluations; cost scales linearly with active mechanisms and can be gated by expected decision value.
- **Implementation path:** extend AWI settlement-delay style construction only to new mechanism families with held-out validation.
- **Baselines:** universal ridge, persistence, pooled statistical model, GRU implicit constructor.
- **Ablations:** remove each mechanism, randomize lag/coefficients, train on wrong regime as negative control.
- **Independent qualification criteria:** held-out improvement plus no regression versus base; replication in a fresh mechanism family; calibrated defer when evidence insufficient.
- **Current implementation status:** settlement-delay composition + warehouse pipeline composition, both positive; detection layer now callable machinery — `classify_delivery()` emits the mechanism class (stationary / jitter / conditional / latent / drift / leaky + flag-union compounds) from five scan signatures, 21/21 cells correct (`awi-mech-v21`), degrading gracefully on a 3-way non-separated compound (`awi-mech-v22`: 19/21 flag recall, 0 false flags, via lane-aware leaky + lane-aware conditional-segment scans that compose dimensionally). Component detectors: joint (d,j) window matching (noise-robust j=6, `v9`), segmented half-probe scanning for step (`v13`) and ramp (`v19`: mid-lag signature (3,0)/(4,0) vs step's endpoint (3,0)/(5,0)) nonstationarity, per-order-lane conditional matching (`v14`, `v16` +jitter), latent-lane consistency clustering (`v17`, `v18` +jitter with margin gate against flat-landscape false lanes), and leaky (d,j,p) matching for broken conservation (`v20`). Cross-ontology transfer measured (`v23`): window-matching reaches the economy ontology iff the derived arrival channel is computable — exact-lag promote on 10/12 clean-channel cells, fail-closed + 1 phantom-jitter flag on holey channels; `scan_settle_lag` remains the hole-tolerant economy detector. Detector generality is channel-quality-gated, not unconditional; masking hole months repairs the estimator but not the evidence — per-order attribution needs more channel completeness than per-month identity scoring, so each ontology keeps its channel-appropriate detector (`awi-mech-v24`). Decision-level value demonstrated under per-arm calibration (`awi-mech-v11`). Load-bearing rules: compose iff the conserved quantity is temporally positioned, the mechanism TYPE must be right (a covering window is not the mechanism), and detection is channel-limited — arrival mass must be attributable at (nearly) every step. Still not a general world model.
