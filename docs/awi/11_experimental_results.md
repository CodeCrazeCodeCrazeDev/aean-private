# 11 — Experimental results (`awi-mech-v1`)

Date: 2026-11-08. Status: **exploratory comparison** (mandate §21 step 9).
Runner: `scripts/awi_mech_probe.py` → `data/awi_mech_v1.json`
(~55 CPU-s total, CPU-only). Tests: `tests/test_awi_mech.py` 8/8 pass.

## Protocol amendment disclosure (integrity note)

The preregistered decision metric (doc 10 §4: rules_policy + model spend
veto) produced a **complete null** — 0 veto differences in 212 proposals,
zero cash-trough deaths. Diagnosis: `rules_policy` refuses spends unless
*observed* runway is already high, so the model is never load-bearing.
Two metrics were added AFTER that null and are **exploratory**, not
confirmatory: (a) `headroom` — spend size set by predicted trough
headroom (the decision the mechanism actually governs); (b) `safety` —
spend-safety classification vs realized env replay labels. The
`pooled` arm (ridge on train+probe union — the fair big-data retrain
control) was also added post-hoc. Confirmation would rerun the amended
protocol on untouched seeds under a new protocol id.

## Result 1 — mechanism detection (H-STRUCT: SUPPORTED)

| | adapt detection | robustness cells | settle=0 control |
|---|---|---|---|
| tseed 0 | lag=3 PROMOTE (err 0.000 vs d0 0.050) | [3,3,3,3] | reject (d=0) |
| tseed 1 | lag=3 PROMOTE (err 0.000 vs d0 0.014) | [3,3,3,3] | reject (d=0) |
| tseed 2 | lag=3 PROMOTE (err 0.000 vs d0 0.045) | [3,3,3,3] | reject (d=0) |

Accounting-residual scan recovers the true lag on **15/15** shifted
probes and rejects on **3/3** in-distribution controls. False-discovery
rate 0 in this cell.

## Result 2 — cash prediction, shifted eval (H-COMPOSE: SUPPORTED)

cash bin miss-rate, mean over 4 eval seeds (CI ±, lower better):

| arm | tseed 0 | tseed 1 | tseed 2 |
|---|---|---|---|
| persist | 0.430 | 0.430 | 0.430 |
| stale (Arch. A) | 0.411 | 0.451 | 0.424 |
| retrain_plain (Arch. B, probe-only) | 0.576 | 0.582 | 0.508 |
| pooled (train+probe refit) | 0.426 | 0.429 | 0.410 |
| **constructed (Arch. C)** | **0.191** | **0.180** | **0.186** |
| constructed_feat (lag columns) | 0.576 | 0.582 | 0.508 |
| oracle | 0.191 | 0.180 | 0.186 |

- Constructed == oracle **exactly** in every cell — detection+composition
  recovered the true mechanism, not an approximation of it.
- `pooled` ≈ `stale`: the (obs,action)→next feature map cannot express
  "revenue arrives D months late", so pooling shifted data does not fix
  the cash field. **Structure beats data here.**
- `constructed_feat` fails: ridge + lag columns on ~200 probe
  transitions is under-determined vs ~330 features — the feature-stack
  compose needs far more shifted data than the equation compose.
- Improvement −0.23 absolute vs stale and pooled — far past the −0.05
  criterion.

## Result 3 — decision impact (H-DECIDE: PARTIAL / mixed)

### 3a. Spend-safety classification vs realized labels (exploratory)

n≈51–59 proposals/eval seed, unsafe base rate 0.17–0.24.
Mean over 4 eval seeds — accuracy / false-approve rate:

| arm | tseed 0 | tseed 1 | tseed 2 |
|---|---|---|---|
| persist | 0.797 / 0.203 | 0.797 / 0.203 | 0.797 / 0.201 |
| stale | 0.797 / 0.203 | 0.785 / 0.200 | 0.792 / 0.201 |
| retrain_plain | 0.797 / 0.184 | 0.793 / 0.198 | 0.765 / 0.201 |
| pooled | 0.797 / 0.203 | 0.793 / 0.204 | 0.788 / 0.202 |
| **constructed** | **0.834 / 0.167** | **0.834 / 0.167** | **0.834 / 0.167** |
| oracle | 0.834 / 0.167 | 0.834 / 0.167 | 0.834 / 0.167 |

Constructed improves safety accuracy ~+4pp and cuts false-approvals
~18% relative vs stale, identical across seeds. Stale ≈ persist: the
trained model adds nothing over "cash stays constant" for this
4-step safety horizon — the lag term is what carries the signal.

### 3b. Headroom spend-sizing (exploratory)

64 paired episodes (4 seeds × 16), D=3:

| arm | reward | death rate |
|---|---|---|
| rules (ungated) | +0.774 | 0.17 |
| persist | +0.954 | 0.41 |
| stale | +0.955 / +0.953 / +0.937 | 0.41 |
| retrain_plain | +1.016 / +0.880 / +1.041 | 0.36–0.41 |
| pooled | +0.953 / +0.954 / +0.952 | 0.41 |
| **constructed** | **+1.094** (all seeds) | **0.36** |
| oracle | +1.094 | 0.36 |

Aggressive sizing buys reward at the cost of deaths (0.17→~0.4);
constructed gets the best reward AND fewest deaths of the guided arms —
it picks spend sizes that clear the trough. Consistent across seeds.

### 3c. Preregistered gate task — NULL (kept on record)

All arms: reward +0.774, death 0.17, waste 0.00 — the veto never binds
under rules_policy's own conservatism. **Reported as a negative
result, not suppressed.**

## Verdict on the bounded task

- H-STRUCT **supported**: the constructor identifies an omitted
  mechanism's class and parameter from residuals alone (15/15), with a
  working false-discovery control (3/3 reject).
- H-COMPOSE **supported**: equation-form composition beats stale AND
  pooled retraining by ~2.3× on cash miss; equals oracle.
- H-DECIDE **partial**: downstream-reward improvement is real but modest
  and regime-dependent; the clearest decision-level effect is on
  safety-classification (+4pp acc, −18% false-approve). The
  preregistered channel was insensitive — which is itself a finding:
  conservative hand-policies can hide model error.

# 11b — Confirmation results (`awi-mech-v2`)

Date: 2026-11-08. Runner: `scripts/awi_mech_v2.py` →
`data/awi_mech_v2.json` (~60 CPU-min). UNTOUCHED seeds (train {10,11,12},
eval {30000–30003}, decision {40000–40003}); amended metrics
(headroom/safety/pooled/GRU) precommitted in doc 10 Protocol B.
Tests: `tests/test_awi_v2.py` + `test_awi_mech.py` 15/15 pass.

## Detection across the delay grid (H-STRUCT: CONFIRMED with boundary)

- Promote on **42/42** shifted cells; in-distribution control rejects
  **42/42** (lag=0). Delay sweep lags recovered exactly at probe≥10 on
  every cell except one (`t10 d6_p10` → lag 3).
- **Boundary found**: at probe=4, tseed 12 picked lag 2 under D∈{3,4,6}
  (err ties ≈ 0 — warmup months with an unfilled pipeline are
  lag-indistinguishable; argmin breaks toward shorter lag). Wrong lags
  still beat stale (0.22–0.26 vs 0.41–0.48) but below oracle (0.18).
  Detection is reliable ≥ probe 10, under-determined at 4 — a real
  evidence-floor finding, not a defect to hide.
- Robustness detections (fresh probe per eval seed): 165/168 correct.

## Prediction (H-COMPOSE: CONFIRMED)

constructed == oracle wherever detection was exact, and **constructed <
stale AND pooled in 42/42 cells** (con ≈0.17–0.20 vs ~0.41–0.50).
`pooled` never helps (cannot express lag). `retrain_plain`/
`constructed_feat` improve with probe size (0.70@4 → ~0.42–0.52@20)
but never reach constructed — **the feature stack does not close the
gap inside the tested range; structure wins at every tested budget.**

**GRU implicit construction FAILS**: gru_probe/gru_pooled cash miss
0.59–0.83 — *worse than stale* in 41/42 cells. At 150 steps × this
evidence budget the recurrent model does not learn the lag. Caveat:
undertraining is plausible; the claim is "at matched CPU-class budget",
not "RNNs can't".

Substrates: constructed 0.17–0.19 vs stale 0.44–0.50 under citizens AND
tom — construction survives micro-generated demand.

## Decisions (H-DECIDE: CONFIRMED directionally, mixed at D=6)

- **Safety**: constructed best-or-tied nearly everywhere
  (acc ~0.78–0.83 vs stale ~0.69–0.80; fa ~0.17–0.26 vs ~0.20–0.32).
  Exception: the wrong-lag cell t10 d6_p10 — constructed 0.708 <
  retrain_plain 0.758; a wrong mechanism hurts more than no mechanism.
- **Headroom**: D≤4: constructed ≥ stale reward AND ≤ deaths in every
  cell (e.g. +2.77–2.99/0.19–0.25 vs +2.61–2.87/0.22–0.28; tom
  +0.83–1.02/0.31–0.47 vs +0.69–1.02/0.34–0.53). **D=6 is mixed**:
  deep troughs kill most guided arms (deaths 0.5–0.78); retrain_plain
  beats constructed in 2/3 seeds (its pessimistic forecasts keep
  spends tiny — surviving by accident, not accuracy).
- **GRU occasionally wins a decision cell** (t12 citizens +1.306/0.25
  vs constructed +1.167/0.34) despite terrible forecasts — noisy, kept
  on record.
- **Gate task**: still effectively null (death spread 0.00 in all
  checked cells; reward spread ≤0.5). Consistent negative.

## v2 verdict vs precommitted falsifiers (doc 10 Protocol B)

1. Detection off D=3: met (boundary at probe=4 documented).
2. constructed ≈ oracle / < stale & pooled: met, 42/42.
3. Structure-vs-data crossover: met — no crossover inside tested range.
4. gru ≈ constructed: **falsified** — GRU much worse; explicit
   construction retains its advantage at this scale.
5. Decision replication: directional replication (no ≥2-metric
   reversal); D=6 headroom mixed, flagged.

## What this does NOT establish

- Detection of mechanisms *without* a conservation-law fingerprint
  (shift-stat-v1's negative on spec-param drift stands — complementary
  scope, not contradiction).
- Benefit under honest big-data adaptation: `pooled` is the fair
  comparison and loses on THIS feature map; a learned model with memory
  might match the lag without explicit construction — untested.
- Decision benefit at the level of final survival/valuation in a
  non-engineered regime: headroom reward separation is partly an
  artifact of the aggressive-policy design (accept more risk → more
  spread for the model to matter in).
- Multimodality, slots, explicit ops, resource allocation — untouched.

# 11c — Second mechanism family (`awi-mech-v3`, partial)

Date: 2026-11-08. Mechanism: `EconomyConfig.price_latency_months` —
commanded price (obs-visible) takes effect L months late; market
responds to effective price. No accounting-conservation fingerprint.
Tests: `tests/test_awi_v3.py` 5/5 pass.

## Detection — NEGATIVE (honest boundary)

Signed-response scan (price-up -> customers-down at true lag) cannot
separate signal from noise at probe<=16: L=3 cell rejects or lands on
lag 2; clean-env cells FALSE-promote (lag 5, score 0.10 > signal
0.084). The signature is real but below the evidence floor at
CPU-class budget — consistent with shift-stat-v1's information limit:
weak statistical signatures are not recoverable by residual scans.

## Impact — near-null on the predicted fields

Under latency, `stale` revenue/customers misses are ~0.00-0.04 already:
commanded price is in obs and tracks effective price closely enough.
`plag_oracle` is WORSE on cash (0.51-0.64 vs 0.29-0.51) — composing an
irrelevant mechanism actively hurts.

## Lifecycle lesson (the interesting part)

Detection alone cannot gate composition for this family: it false-
promotes. The lifecycle's TEST stage (held-out validation before
promote) is what catches it — a composed model that regresses vs its
base must be rejected even when a scan fires. Detection proposes;
validation decides. This is now the promotion rule going forward.

## Standing result across both families

| | settle_delay (family 1) | price_latency (family 2) |
|---|---|---|
| fingerprint | exact accounting identity | weak statistical signature |
| detection | 42/42 cells, 42/42 controls | below evidence floor; false-promotes |
| impact on prediction | large (cash miss x2) | ~nil (stale already near-ceiling) |
| right action | compose (oracle-level) | do NOT compose — keep stale |

The constructor's job is not "always build" — it is "build iff the
mechanism is identifiable AND load-bearing". Family 1 passes both;
family 2 fails both.

# 11d — Third mechanism family (`awi-mech-v4`, feedback_delay)

Date: 2026-12-09. Mechanism: `spec.feedback_delay` (forced via
`EconomyConfig.feedback_delay_months`) — BUILD/BUY/HIRE/PARTNER
effects land D months late through the pending queue onto
quality/reputation/team_quality. Deterministic input-side
fingerprint — no conservation identity, but quality is inert except
at landing months. Tests: `tests/test_awi_v4.py` 5/5 pass.

## Detection — POSITIVE (6/6 cells)

`scan_feedback_lag` promotes at lag==D on every cell (D in {3,4},
r=0.15-0.25); forced delay-1 control finds lag=1 on all cells;
`scan_settle_lag` rejects 6/6; `scan_price_latency` false-promotes
2/6 (t30) — under the >=2/3 specificity fail bar, consistent with
family-2's documented weak-scan boundary.

## Impact — NOT load-bearing (oracle-level)

flag_det == flag_all == flag_oracle == retrain_plain on quality
miss (~0.50-0.59) vs stale 0.32-0.39, persist 0.20, pooled 0.24.
Even TRUE-lag features give no 1-step prediction gain — delayed
bumps are rare and bin-small; probe-refit error is recalibration-
dominated. The family fails the load-bearing test at oracle level —
no compose class can fix that at 1-step bin granularity.

## Lifecycle — TEST stage correct 6/6

`validate_promote` rejected flag_det vs stale on all 6 cells
(cand_miss > base_miss on the mechanism fields). Detection proposed;
validation declined — the v3 promotion rule held.

## Standing result across three families

| | settle_delay (f1) | price_latency (f2) | feedback_delay (f3) |
|---|---|---|---|
| fingerprint | exact accounting identity | weak statistical | deterministic input-side |
| detection | 42/42 | below floor; false-promotes | 6/6 correct lag |
| impact | large (cash miss x2) | ~nil | nil at oracle level |
| right action | compose (oracle-level) | decline | detect, do NOT compose |

Rule refined: build iff identifiable AND load-bearing **at oracle
level** — family 3 shows identifiability alone is not sufficient,
and the validation gate is what catches the gap.

# 11e — Implicit construction at 10x budget (`awi-mech-v5`)

Date: 2026-12-09. Question left open by v2: was the GRU's failure on
the settle-delay mechanism an under-training artifact or a real
sample-efficiency gap? Protocol: awi_mech_v2.py --gru-steps 1500
--gru-hid 128 --substrates (empty) on fresh seeds 40-42, D=3 cells,
probe {10,20}. Perf: GRU fit vectorized (pack_padded_sequence), same
math ~6x faster.

## Result — IMPLICIT_BUDGET_FALSIFIED

| arm | cash-miss range (6 cells) |
|---|---|
| constructed / oracle | 0.19-0.21 |
| persist | 0.437 |
| stale | 0.42-0.52 |
| pooled | 0.40-0.47 |
| gru_probe | 0.57-0.71 |
| gru_pooled | 0.50-0.58 |

10x optimization budget and 2x capacity did not close the gap — the
GRU is worse than doing nothing on the mechanism field. Explicit
scan + composed equation captures the cash identity; implicit
sequence learning cannot at this evidence scale. The explicit-
construction advantage is **structural**, not a training artifact.

## Caveat — decision endpoint tolerates prediction miss

Headroom rewards: constructed 2.07-2.15 vs gru_pooled 1.99-2.13 —
near-tie despite 2.5x cash-miss. Coarse spend sizing only needs the
mechanism roughly right; the explicit advantage lives in prediction
fidelity and identifiability, not this particular decision endpoint.
Gate-kind decisions tied rules exactly (spend veto rarely binds).

# 11f — Environment B cross-domain replication (`awi-mech-v6`)

The E8 precondition: does the detect->validate->compose lifecycle
transfer off `env/economy.py`? `env/warehouse.py` is a minimal second
ontology — weekly physical inventory, stochastic demand, action =
order units; the hidden mechanism is an inbound pipeline queue
(order at week t arrives at t+D; queue contents NOT in obs). Same
fingerprint CLASS as settle_delay (a delayed conservation flow) in a
non-economic field ontology. Base D=1 forced; cells D in {3,5};
3 train seeds x 2 delays.

## Detection — POSITIVE (6/6 cells, exact)

`scan_delivery_lag` promotes at lag == D on every cell with residual
err = 0.00 (vs lag-0 err ~9-12 units). Delay-1 controls correctly
find lag=1 — the identity genuinely holds there, no invented lags,
no cross-fire.

## Composition — POSITIVE (oracle-level, 6/6)

| arm | arrived_{t+1} bin-miss (range over 6 cells) |
|---|---|
| pipe_det / pipe_oracle | **0.000** |
| persist | 0.52-0.58 |
| stale | 0.60-0.63 |
| retrain_plain | 0.53-0.76 |
| pooled | 0.61-0.63 |
| pipe_wrong (lag-1 misread) | 0.58-0.61 |

The predeclared endpoint was amended pre-results to `next_arrived`
(on_hand_{t+1} does not isolate the mechanism — arrived_t is already
observed at decision time). The discovered identity
arrived_{t+1} = ordered_{t+1-D} is EXACT: zero miss where every
learned arm is wrong ~60% of the time. `pipe_wrong` fails as a
discriminator should — the lag, not the compose machinery, carries
the information.

## Lifecycle — TEST gate correct 6/6

`validate_warehouse` promotes pipe_det on all 6 cells (cand 0.000 vs
base 0.57-0.66 miss) — correctly, since the gain is real.

## Decision eval — weakly positive, delay-dependent

Reorder policy: order = target - on_hand - predicted next inbound.
D=3: pipe arms 359.4 reward vs naive 332.6, stockout 0.067 vs 0.058.
D=5: pipe arms 270.9 vs naive 282.8 — the shallow in-transit credit
(next week only) under-damps when the queue holds D-1 more weeks of
orders; within noise (sem 25-58). Decision-level benefit needs a
full-queue credit, not just the discovered-lag 1-step arrival.

## Verdict — CROSS_DOMAIN_SUPPORTED

Detection, composition, and the validation gate all replicate in a
second ontology with zero residual — the strongest family-1-quality
result yet, in a domain with no cash, no firms, no economy fields.
The method generalizes; the economy implementation was not
idiosyncratic. Honest limits: the mechanism here is deterministic
(exact identity), and the decision endpoint shows the composed model
is necessary-but-shallow for policy use — deeper queue awareness is
an open item, not claimed here.

# 11g — Stochastic conservation (`awi-mech-v7`, jittered delay)

Every detection success to this point was a deterministic identity
(err=0.00). v7 jitters the Env-B pipeline: order at t lands at
t+D+U{0..j} — conservation holds only in expectation. Cells D=3 x
jitter {0,1,2}, 3 train seeds. j=0 anchors v6.

## Detection — signal survives, gate rejects (0/6 promoted)

| j | argmin lag (3 seeds) | in support [D,D+j] | decided |
|---|---|---|---|
| 0 | 3,3,3 | 3/3 | promote (err=0.00) |
| 1 | 3,4,4 | 3/3 | REJECT all (err ~7-9 vs 0.6*err0 ~7) |
| 2 | 5,3,4 | 3/3 | REJECT all (err ~9-10 vs 0.6*err0 ~7.5) |

The residual dip localizes correctly on every jittered cell (err at
support lags ~7-10 vs ~11-13 elsewhere), but the promotion threshold
— calibrated for near-exact conservation — refuses to promote
anything imperfect. The scan cannot distinguish "jittered real
mechanism" from "no mechanism." JITTER_DETECT_FAILED per the
predeclared falsifier: detection-as-promotion is exact-conservation
brittle.

## Composition — noise-robust given the law

| arm | j=1 miss | j=2 miss |
|---|---|---|
| pipe_jit (oracle D + jitter law, modal) | 0.34-0.35 | 0.33-0.36 |
| pipe_det (rejected -> lag-1 fallback) | 0.57-0.58 | 0.56-0.59 |
| stale / retrain / pooled / pipe_wrong | ~0.59-0.61 | ~0.58-0.61 |
| persist | ~0.52 | ~0.51 |

The jitter-law compose — enumerate the 2^{j+1} arrival
configurations, predict the modal bin — loses only ~0.34 absolute to
exactness and crushes every learned arm. (Design note: the
expectation-based predictor was replaced by modal-bin prediction
after the unit test showed mean compose LOSES to point-lag under
0/1 loss — the mean is optimal for squared error, not bin-miss.)

## Verdict — NOISE_BRITTLE detection, NOISE_ROBUST compose

The lifecycle's failure locus is precise: the scan's promotion gate
needs a relative-dip criterion (argmin vs runner-up/mean) plus a
jitter-law estimator to certify imperfect conservation. Compose and
validation carry over unchanged — pipe_jit's gap over stale (~0.26
absolute) is roughly half the deterministic-family margin. The open
v8 item: repair the detection gate (relative-dip + support-width
estimation) and re-measure; that is a detector change, not a
methodology change.

# 11h — Repaired detection gate (`awi-mech-v8`, relative-dip)

v7 showed the exact-conservation promotion gate rejects jittered
mechanisms whose residual dip is real. v8 repairs the gate:
promote iff err[argmin] <= 0.5 * mean(peer errs) (defer in
[0.5,0.7]), plus j_hat = contiguous dip width around argmin
(err <= 1.3*argmin) minus 1. REGRESSION-CONSTRAINED: the gate was
checked against archived v6/v7 score dicts before fresh collection.

## Regression + specificity — clean

- Archived j=0 cells: all still promote at argmin==D (0 flips).
- Delay-1 controls (regenerated): still promote at lag 1.
- Shuffled-`ordered` negative control: REJECT (dip destroyed).
- Archived jittered cells: 3/6 now localize non-reject (the j=1
  half) — the intended repair, not a flip.

## Fresh cells (D=3, 3 seeds)

| jitter | gate decision | argmin | j_hat vs true | pipe_det miss | jit oracle | stale |
|---|---|---|---|---|---|---|
| 0 | promote 3/3 | 3 | 0 = 0 | 0.000 | 0.000 | ~0.65 |
| 1 | defer 3/3 | 3,4,3 | **1 = 1 all seeds** | 0.36/0.52/0.36 | 0.36/0.37/0.36 | ~0.59 |
| 2 | reject 3/3 | — | — | ~0.58 | ~0.35 | ~0.61 |
| 4 | reject 3/3 | — | — | ~0.57 | ~0.33 | ~0.60 |

At j=1 the END-TO-END pipeline (detected lag + estimated jitter, no
oracle knowledge) matches the oracle jitter-law compose exactly on
2/3 seeds and beats stale 3/3 — detection, estimation, composition,
and the validate gate all work under moderate noise. At j>=2 the
dip dilutes across the support (ratio 0.79-0.86 > 0.7) and the gate
rejects: pipe_det falls back to lag-1 (~0.57, a vacuous edge over
stale — wrong-lag identity noise, not a mechanism gain).

## Verdict — DETECTION_PARTIALLY_REPAIRED

The detection envelope extended from exact conservation (j=0) to
j<=1 with EXACT jitter-law recovery (j_hat=1 on 3/3) and oracle-level
end-to-end compose; j>=2 remains brittle because a single-lag
residual dip spreads over the widening support. Strict falsifier
check: (a) regressions clean, (b) specificity holds, (c) pipe_det <=
stale on 9/9 jittered cells — though 6/9 of those wins are
fallback-level, not mechanistic. The honest summary: boundary moved
from j=0 to j=1, oracle compose ceiling is flat at ~0.34 regardless
of j — the mechanism is load-bearing at all noise levels tested;
detection is the only failing stage. Named next: v9 = a detector
that scores (d,j) JOINTLY (multi-lag assignment/window matching
rather than per-lag residual) — the single-lag dip statistic is the
structural bottleneck, not the threshold.

# 11i — Joint window-assignment detector (`awi-mech-v9`)

v8's structural conclusion: the per-lag residual dip is the
bottleneck — it dilutes as jitter widens support. v9 replaces it
with the invariant that survives arbitrary jitter: EVERY ORDER
LANDS ONCE inside [m+d, m+d+j]. Score each (d,j) by unmatched
order+arrival mass under greedy earliest-deadline interval
matching; select the NARROWEST matching window (parsimony —
containment alone can't localize, wide windows always match).

## Regression (regenerated archived probe cells)

- j=0: 12/12 promote at exactly (D,0), resid=0.000 — zero flips.
- jittered j<=2: 9/9 promote; archived j=4: 2/3 promote, 1 defer.
- Overall jittered: 14/15 promote, 12/15 exact (d,j).
- Delay-1 controls promote at lag 1; shuffled-orders control DEFERS
  (resid 0.151 — margin leg refuses promote; not a specificity fail).

## Fresh cells (D=3, seeds 80-82)

| jitter | detected (d,j) | pipe_det miss | jit oracle | stale |
|---|---|---|---|---|
| 1 | (3,1) exact 3/3 | 0.361/0.362/0.369 | identical | ~0.60 |
| 2 | (3,2) exact 3/3 | 0.354-0.378 | identical | ~0.62 |
| 4 | (3,3) 3/3 | 0.349/0.354/0.357 | 0.341-0.354 | ~0.60 |
| 6 | (5,4)/(4,4)/(3,4) | 0.324/0.332/0.316 | 0.316-0.332 | ~0.61 |

Exact (d,j) recovery at j<=2; in-support underestimate (3,3) at
j=4; degraded but COMPOSE-ADEQUATE estimates at j=6 — the modal
predictor is parameter-robust at high jitter (overlapping candidate
sets give identical bins). pipe_det <= 1.04x oracle on every cell.

## Verdict — DETECTION_REPAIRED / JOINT_DETECT_SUPPORTED

The detect->validate->compose lifecycle now works under stochastic
conservation up to j=6 (the widest tested): detection exact through
j=2, in-support through j=4, parameter-sloppy-but-sufficient at
j=6. Compose validated 12/12 cells. Caveat: only one-sided uniform
jitter was tested (delays never early); other noise shapes open.
This closes the v7 brittleness finding end-to-end: detection stage
is no longer the failing link.

# 11j — Decision-level mechanism value (`awi-mech-v10`)

Every prior endpoint was prediction-level; v10 asks whether the
composed pipeline knowledge improves the reorder DECISION when the
inbound credit covers the new order's full lead time. Policy:
order = target - on_hand - E[arrivals over lead time | ord_seq,(d,j)]
— the textbook base-stock convention (inventory position = on_hand
+ in-transit). Cells (D,j) in {(3,0),(3,1),(5,0),(5,2)}, 8 paired
decision seeds.

| cell | naive | shallow (v6) | deep_oracle | deep_det | deep stockout |
|---|---|---|---|---|---|
| 3x0 | 342.4 | 364.8 | 365.1 | 365.1 | 0.11 |
| 3x1 | 314.2 | 342.7 | 327.1 | 327.1 | 0.19 |
| 5x0 | 289.3 | 277.3 | 246.3 | 246.3 | 0.46 |
| 5x2 | 270.1 | 272.6 | 184.5 | 184.5 | 0.51 |

## Verdict — DEEP_CREDIT_NOT_LOAD_BEARING (falsifier a fires)

deep_oracle beats shallow on only 1/4 cells; deep_det beats naive
on 2/4. The in-transit credit IS correct inventory theory — and
that is exactly why it loses: under the naive reorder convention,
target=70 is an implicit over-buffer (~3.5 weeks of demand, covering
lead time). Crediting the full queue lowers on_hand toward
target - lead_demand ~ 0 during the 5-week lead -> stockouts
0.46-0.51 vs naive 0.09-0.12. Under base-stock convention the
correct target is lead_demand + safety (~100+), not 70: the
comparison conflates mechanism knowledge with reorder-target
calibration. The mechanism is load-bearing for PREDICTION at every
tested noise level, but its decision value is convention-dependent
— knowing the queue only helps if the ordering target is calibrated
for in-transit accounting. Detection itself was flawless again
(exact (d,j) on all 4 cells: (3,0),(3,1),(5,0),(5,2)).
Consistent mirror of the v5 economy finding: decision surfaces
tolerate prediction error AND reject prediction perfection when the
policy convention is mismatched.

# 11k — Calibration-controlled decision value (`awi-mech-v11`)

v10's DEEP_CREDIT_NOT_LOAD_BEARING was a convention artifact: naive
reorder's target=70 is an implicit over-buffer while the base-stock
credit needs its own calibrated target. v11 gives each arm its own
target: sweep S in {40..160} on 4 calibration seeds, evaluate the
argmax on 8 held-out seeds. Cells as v10.

| cell | naive@S* | shallow@S* | deep_oracle@S* | deep_det@S* |
|---|---|---|---|---|
| 3x0 | 310.4@70 so=0.03 | 337.0@80 | **344.2@80** so=0.010 | =oracle |
| 3x1 | 294.0@70 so=0.08 | 334.8@80 | **342.9@90** so=0.048 | =oracle |
| 5x0 | 242.5@50 so=0.15 | 260.2@80 | **308.6@100** so=0.091 | =oracle |
| 5x2 | 217.4@40 so=0.21 | 201.0@40 | **287.2@130** so=0.101 | =oracle |

## Verdict — MECHANISM_DECISION_VALUE_REAL

deep_oracle beats naive on 4/4 cells by +19 to +70 reward AND on
stockout on 3/4 (0.10 vs 0.21 at d5j2 — strictly better on both
metrics). The frontier gap GROWS with pipeline depth — the deeper
the hidden mechanism, the more decision value it carries. Optimal
targets shift upward exactly as base-stock theory predicts
(in-transit accounting supports a larger safe position: S* 80-130
vs naive's 40-70). deep_det == deep_oracle everywhere: the
detected (d,j) — exact on all cells — transfers the full decision
gain; NO oracle knowledge is required. Shallow next-week credit is
misleading at depth (d5j2: 201@40, below naive): partial mechanism
knowledge can be worse than none. The v10 negative is fully
explained as calibration, and the detect->validate->compose gains
carry to a real decision endpoint once conventions are matched.
This completes the value chain: detected -> exact compose ->
decision-level dominance, all without oracle access.


# awi-mech-v12 — episodic family: whale churn `[MEASURED]`

Family 4 signature class: stochastic segment whale-churn events
(rare large churn spikes, fire prob w*0.02/segment-month).
`scan_whale_churn` = robust-baseline spike detection (median +
max(4*MAD, 0.08)); `WhaleChurnRidge` adds the unconditional whale
expectation to the churn-bin forecast.

| cell | decided | n_spikes | w_hat | event miss (all arms) |
|---|---|---|---|---|
| w0.2 x3 | promote 1/3 | 4/0/0 | 0.082 | — (no events) |
| w0.4 x3 | promote 3/3 | 25/10/26 | 0.10-0.14 | 1.0 (7 event months) |
| w=0 ctrl x3 | reject 3/3 | 0 | — | — |

## Verdict — EPISODIC_DETECTED_NOT_LOAD_BEARING

Detection works where event rate suffices and is rate-limited below
it; specificity clean. Compose is maximally not load-bearing: even the
oracle-w arm is bit-identical to stale (expected correction < 1 bin),
and every arm misses every realized event — the mechanism's value is
event timing, ex-ante unpredictable. w_hat recovers event magnitude
(churn-fraction excess), not w — count is the w-scaling statistic.

Four-family matrix: settle lag -> compose; price latency -> decline;
feedback delay -> detect only; whale churn -> detect only (episodic).
The lifecycle's discriminating variable is whether the mechanism's
conserved quantity is *temporally positioned* (lag families: yes —
knowing WHEN the mass lands is the value) or *unpositioned* (episodic:
the mass exists but its timing is noise).


# awi-mech-v13 — non-stationary mechanism: delay step `[MEASURED]`

Does the joint window scan distinguish a mid-episode delay step
(D 3->5 @ wk13) from stationary jitter covering the same support?
`scan_delivery_window_segments` scans early (truncated) and late
(full order history, arrivals scored past burn-in) halves; drift iff
halves promote at different lags.

| cell | whole scan | segments | drift | pipe_win | pipe_step_det | stale |
|---|---|---|---|---|---|---|
| step35 x3 | (3,2)promote x2, (2,1)defer | (3,0)/(5,0) x3 | T/T/T | .36/.38/.66 | **.000 x3** | ~.64 |
| jit32 x3 | (3,2)promote x3 | mixed, no 2x-promote | F/F/F | .36-.39 | .44-.46 | ~.62 |
| d3/d5 x6 | exact x6 | exact x6 | F x6 | .000 | .000 | ~.64 |

## Verdict — DRIFT_CONFUSED_AS_JITTER / SEGMENTED_REPAIR

Whole-probe scanning cannot tell a step from jitter (identical
(3,2) promotes). Segmented scanning recovers the step exactly with
zero false drift flags. Crucially the ambiguity is LOAD-BEARING —
unlike v9's parameter-robust compose, wrong-type compose costs
0.36-0.66 vs 0.000: a covering window is not the mechanism. The
stationarity assumption is the joint detector's remaining boundary;
segmented detection closes it for step nonstationarity.


# awi-mech-v14 — conditional mechanism: order-size delay `[MEASURED]`

Large orders (>=18u) book fast lane d=2, small book d=5 — bimodal
{2,5} sharing support with uniform jitter (2,3). The conditional
matcher gives each order a width-0 window at its OWN lane's lag;
under the true pair arrivals stay fully attributable.

| cell | whole scan | conditional | pipe_win | cond_det | stale |
|---|---|---|---|---|---|
| fast2slow5 x3 | (2,2)p/d x3 | **(2,5) promote x3** | .41-.42 | **.000 x3** | ~.64 |
| jit23 x3 | (2,x)p/d x3 | reject x3 | .37-.40 | .49-.62 | ~.63 |
| d2/d5 x6 | exact x6 | same-lag defer | .000 | .000 | ~.64 |

## Verdict — CONDITIONAL_CONFUSED_AS_JITTER / LANE_SCAN_EXACT

Whole-scan cannot distinguish a conditioned bimodal delay from
uniform jitter (containment again). The per-order-lane conditional
matcher recovers the exact pair 3/3 and rejects all uniform cells —
detection now attributes lag variation to an observable covariate.
Wrong-type compose harmful again (0.41 vs 0.000). The three scans
form a diagnostic taxonomy: window+conditional+segments disagree in
patterns that identify the mechanism CLASS (stationary lag /
jitter / bimodal / regime step).


# awi-mech-v15 — compound mechanisms: step + jitter `[MEASURED]`

Delay steps 3->5 @wk13 AND jitters U{0,1} throughout — the first
superposed-mechanism cell. `PipeLagStepJitter` enumerates lane-
dependent lag supports (pre-step m in [w-4,w-3], post-step in
[w-6,w-5]) and predicts the modal bin.

| cell | whole | segments | drift | sj_det | pipe_win | stale |
|---|---|---|---|---|---|---|
| step35j1 x3 | (3,2)p x3 | **(3,1)/(5,1) x3** | T x3 | .32-.36 | .35-.38 | ~.63 |
| jit33 x3 | defer x3 | no 2x-promote | F x3 | .35-.37 | .39-.40 | ~.62 |
| d3j1/d5j1 x6 | exact x6 | agree x6 | F x6 | .32-.37 | same | ~.62 |

## Verdict — COMPOUND_DECOMPOSED

The segmented window scan decomposes the superposition: both the
step location AND the jitter width recovered exactly per half,
3/3, with zero false drift flags on pure-jitter controls. Joint
compose edges wrong-type on all seeds though the j=1 stochastic
floor compresses the margin. Detection now decomposes temporally
separated compounds under concurrent noise — the last named
detection class is measured.


# awi-mech-v16 — non-separated compound: conditional + jitter `[MEASURED]`

Big orders book m+2+U{0,1}, small book m+5+U{0,1} — bimodal AND
jittered with no temporal separation. The conditional matcher
generalizes to width-j lane windows: grid (d_f, d_s, j) with
parsimony j-selection.

| cell | whole | conditional | cj_det | pipe_win | stale |
|---|---|---|---|---|---|
| cond_jit x3 | confused | **(2,5)+j1 promote x3** | .35-.37 | .36-.39 | ~.64 |
| jit24 x3 | (2,3)p/d | (2,2)+j3 defer x3 | .36-.38 | .36-.38 | ~.64 |
| cond_static x3 | (2,2)p/d | (2,5)+j0 x3 | .000 | .41 | ~.65 |

## Verdict — CONDITIONAL_JITTER_DECOMPOSED

The (d_f,d_s,j) triple recovers exactly 3/3 on the compound with
zero false flags — concurrent non-separated mechanisms decompose
when the conditioning covariate is observable. Combined with v15,
both compound forms are solved. Detector taxonomy closed on all
named classes: stationary lag / jitter / conditional / step /
separated + non-separated compounds.


# awi-mech-v17 — latent covariate: per-episode delay lane `[MEASURED]`

Each episode draws a hidden lane from {2,5} — the delay varies per
episode with NO observable marker (the realistic hidden-regime
case). Signature: every episode is internally consistent under ONE
lag; jitter spreads the support inside every episode.

| cell | whole | lanes | clean | lane_det | pipe_win | stale |
|---|---|---|---|---|---|---|
| latent25 x3 | defer x3 | **[2,5] promote x3** | 1.00 | **.04-.05** | .43-.63 | ~.64 |
| jit23 x3 | defer x3 | reject x3 | 0.00 | — | .39-.40 | ~.63 |
| d2/d5 x6 | exact | single-lane defer | 1.00 | .000 | .000 | ~.64 |

## Verdict — LATENT_LANE_DECOMPOSED

Detection without any covariate marker: per-episode internal
consistency is the fingerprint. The adaptive arm infers the lane
online from realized flow pairs (deployable, no oracle) and reaches
near-oracle compose after ~2 observed landings. Whole-scan not only
mislabels — it cannot stabilize a reading at all (3/3 defer). The
taxonomy's hardest named case is measured.


# awi-mech-v18 — latent lanes + jitter `[MEASURED]`

Hidden per-episode lane {2,5} AND per-landing jitter U{0,1}: each
episode is internally consistent only under a (d,j) pair.
scan_delivery_lanes clusters per-episode (d,j) argmins.

| cell | whole | lanes | clean | lane_det | pipe_win | stale |
|---|---|---|---|---|---|---|
| latent25_j1 x3 | defer x3 | **[2,5]+j1 promote x3** | 1.00 | .35-.37 | .39-.62 | ~.63 |
| jit24 x3 | promote | [2,3]+j(2-3) **defer x3** | .83-1.0 | — | .35-.39 | ~.63 |
| latent25_j0 x3 | defer x3 | [2,5]+j0 promote x3 | 1.00 | .18-.23 | .44-.49 | ~.63 |

## Verdict — LATENT_JITTER_DECOMPOSED

Both latent structure AND noise width recover simultaneously. The
jit24 control caught a genuine specificity failure pre-results:
wide jitter makes each episode argmin onto a different narrow slice
of one shared support — false lane clusters. The lane-margin gate
(winner must beat other lanes at its own width by >= resid
threshold) separates real lanes from flat-landscape slices: jit24
defers, latent25_j1 promotes. The taxonomy is closed through every
named superposition.


# awi-mech-v19 — ramp drift `[MEASURED]`

Delay ramps linearly 3 -> 5 (delay(m) = 3 + (m-13)//4 capped at 5):
a staircase of micro-regimes covering the same support as jitter
and step, differently.

| cell | whole | segments | drift | pipe_win | pipe_ramp | stale |
|---|---|---|---|---|---|---|
| ramp35r4 x3 | (3,1) p x3 | (3,0)/(4,0) x2, confused x1 | T,T,F | .33 | **.000 x3** | ~.64 |
| step35 x3 | (3,2) p/p/d | (3,0)/(5,0) x3 | T x3 | .37-.68 | .24 | ~.65 |
| jit32 x3 | (3,2) p x3 | mixed | F x3 | .36 | .45-.47 | ~.63 |
| d3/d5 x6 | exact x6 | exact x6 | F x6 | .000 | .14-.58 | ~.64 |

## Verdict — RAMP_DETECTED_AS_DRIFT / RAMP_COMPOSE_EXACT

The taxonomy distinguishes ramp from step by the *mid-lag
signature*: a step's late half lands at the endpoint lag, a ramp's
late half argmins mid-support. Ramp-aware compose is exact; step-
compose on ramp costs 0.33-0.68 — nonstationarity **shape** is
load-bearing, not just nonstationarity itself. Nonstationary
regime closed: step and ramp both confuse with jitter at whole-
scan, both resolve under segmented detection, and each needs its
own compose shape.


# awi-mech-v20 — broken conservation `[MEASURED]`

Delivery drops: each booked order lands w.p. 1-p, else never — the
first family where the conserved quantity LEAKS.

| cell | whole | leaky (d,j,p) | win | lk | stale |
|---|---|---|---|---|---|
| drop10 x3 | (3,0) p x3 | (3,0,p=.3-.4) p x3 | .05 | .05 | ~.65 |
| drop30 x3 | (3,3)p/(3,5)d | **(3,0,p=.5) p x3** | .31 | **.14** | ~.62 |
| jit1 x3 | (3,1) p x3 | (3,1,p=0) p x3 | .36-.39 | same | ~.62 |
| d3/d5 x6 | exact x6 | exact, p=0 x6 | .000 | .000 | ~.64 |

## Verdict — LEAKAGE_DECOMPOSED

Order-side leakage is separable from lag-error because arrival mass
is never free: a wrong lag leaves landed arrivals unmatched while a
wrong p-allowance just over-forgives. p_hat is an upper bound.
The reusable selection lesson (with v18's margin gate): parsimony
tiers must be restricted to cells within ~2x of the global best
residual — a borderline cheap explanation must not beat a tight
expensive one.


# awi-mech-v21 — unified class detector `[MEASURED]`

classify_delivery() consolidates the v9-v20 scans into one
mechanism-CLASS detector. Dispatch: specific scans (lanes /
conditional / drift / leaky) fire flags; compounds are flag unions;
the whole-window promote is suppressed when a specific scan
explained the data (containment artifact, not jitter evidence).

| cell | class returned | ok |
|---|---|---|
| stationary3 | stationary | 3/3 |
| jitter31 | jitter | 3/3 |
| conditional25 | conditional | 3/3 |
| latent25 | latent | 3/3 |
| step35 | drift | 3/3 |
| drop30 | leaky | 3/3 |
| compound step+jit | drift+jitter | 3/3 |

## Verdict — CLASS_CORRECT (21/21)

Detection now returns a mechanism class label + flag set + per-scan
detail — the deployable front end of the compose pipeline. The
arc's closing rule: detection identifies the mechanism CLASS; each
class has its own compose function; wrong-type compose is
materially harmful.


# awi-mech-v22 — three-way compound `[MEASURED]`

Conditional {2,5} + jitter U{0,1} + slow-lane step 5->6 @wk13.
The masking question: pooled window scans see the fast lane's
shared support on BOTH sides of the step.

| cell | class | false |
|---|---|---|
| cjs x3 | cond+jit+drift x2, jitter x1 | none |
| condjit25 x3 | cond+jit x3 | none |
| step35 x3 | drift x3 | none |
| drop30 x3 | leaky x3 | none |

## Verdict — UNION_DEGRADES_GRACEFULLY (19/21 recall, 0 false)

Two specificity repairs landed: scan_delivery_conditional_leaky
((d_f,d_s,j,p) lane-aware grid — pooled leaky forgives what lanes
explain) and scan_delivery_conditional_segments (per-half lane
matching — a one-lane step is invisible to pooled segments). The
drift rule now fires on half-DISAGREEMENT at defer level: the
disagreement is the evidence, promote-confidence is not.

Closing rule of the arc: scans compose dimensionally — when one
matcher explains a dimension, the other checks route THROUGH it.

## awi-mech-v23 — cross-ontology detector transfer `[MEASURED]`

Does the warehouse window-matcher transfer to the economy ontology
via derived flow-pairs (O=rev_seq billed, A=cash_next-cash_t+burn
+spend)? Two probe policies per cell (founder = holey channel,
wait = clean channel), seeds 10-12.

| cell | founder ref | founder win | wait win |
|---|---|---|---|
| d2 x3 | 2/promote x3 | (3,3)rej / (2,1)def / (2,3)**promote** | rej / (2,0)p x2 |
| d3 x3 | 3/promote x3 | (4,3)rej / (3,3)def / (0,0)rej | (0,3)rej / (3,0)p x2 |
| d5 x3 | 5/defer x3 | (3,3)rej / (3,3)def / (7,3)rej | (5,0)promote x3 |
| nolag x3 | 1/promote x3 | (0,3)rej / (1,1)def / (1,3)rej | (1,0)promote x3 |

### Verdict — TRANSFER_CHANNEL_LIMITED

Window-matching transfers iff the derived arrival channel is
computable at nearly every step: exact-lag promote on 10/12 clean-
channel cells; fail-closed (defer/reject) on holey channels plus
one phantom-jitter flag (t12 d2 -> (2,3): right lag, fabricated
jitter from hole mass). The A[t]~rev[t-D] identity is exact at
every computable t — the boundary is channel completeness, not the
mechanism class. scan_settle_lag remains the economy detector:
hole-tolerant by construction.

## awi-mech-v24 — masked matching under holey channels `[MEASURED]`

v23 boundary repair attempt: validity mask M on derived arrivals;
score only fully-verifiable order windows; evidence floor
(min_scored=4). Founder-policy cells, seeds 10-12.

| result | masked | unmasked (v23) |
|---|---|---|
| argmin lag | exact on all scored cells | wrong/fabricated on several |
| phantom jitter | none | 1 (t12 d2 -> (2,3)) |
| promotes | 2 exact | 1 phantom |
| defers/rejects | 10 fail-closed | 11 fail-closed |
| verifiable orders | 0-8 of ~18 | n/a |

### Verdict — MASK_INSUFFICIENT

The mask repaired the ESTIMATOR; the EVIDENCE ran out. Window
matching needs per-order attribution — at >50% hole rates too few
orders have fully-verifiable windows. scan_settle_lag tolerates the
same holes because it scores a per-month identity, not per-order
assignment. Channel constraint refined: attribution granularity,
not just completeness.

# 11l — Detection decision value (`awi-dec-v1`–`v5`) `[MEASURED]`

The v6–v24 arc measured DETECTION only. This five-protocol arc asks
the question detection was for: does the detected mechanism class
earn reward when fed to a decision policy? Paired detector-informed
vs mechanism-blind arms on bitwise-identical RNG streams.

## awi-dec-v1 — warehouse decision value: SUPPORTED

Base-stock ordering, nominal-lead blind vs classify_delivery-informed
aware (lead=window d+j, conditional->batch>=18, leaky->1/(1-p)).
8 cells x 3 seeds x 8 episodes, 2-episode detect warm-up.

| cell | mean delta/ep |
|---|---|
| control_d1 | +0.00 (falsifier satisfied) |
| stationary_d4 | +110.2 |
| jitter_d1j2 | +61.2 |
| conditional_fast | +92.6 |
| latent_04 | +63.2 |
| step_d1d4 | +44.2 |
| drop30 | +97.2 |
| compound_stepjit | +73.7 |

Pooled +67.8, 24/24 seed-cells positive. Gains persist on detection
misses — the window scan's d+j lead carries most of the value;
class flags add batching/inflation.

## awi-dec-v2 — economy settle-lag: SUPPORTED (weak)

scripted_founder arms; blind sizes spends with D=0, aware detects
D via scan_settle_lag and caps spends to hold (D+floor)*burn.
d0/d2/d4/d6 x 3 seeds x 10 episodes x horizon 24.

Pooled non-control +0.913, 3/3 cells positive, control_d0 exactly
+0.000, D_hat exact 9/9. Channel: survival-gate margin (d6 gate
rate 0.14->0.05) + death reduction (17->12), not lead-time
ordering. One negative seed-cell (d4 s2101 -0.31).

## awi-dec-v3 — history requirement sweep

wh cells x warm {1,2,4,6}; ec cells x warm {1,3,6}.

| ontology | verdict |
|---|---|
| warehouse | HISTORY_CHEAP — warm=1 already best everywhere |
| economy | AMBIGUOUS — non-monotone, sign-unstable; premature detection harms (d6 warm1 -0.82) |

## awi-dec-v4 — engagement-rule ablation

full / promote-gated / half / cashfrac reserves on d4,d6 x warm
{1,3}. Verdict DETECTION_WRONGLY_PROMOTES + transform-fragile:
promote-gating fixes d6w1 (-0.82 -> +0.46); half fixes d4w3
(-0.27 -> +1.65) but weakens d6w3; cashfrac degenerates to blind.
No static rule dominates.

## awi-dec-v5 — joint rule: PARTIAL

promote-gate + horizon-clipped reserve. d6w1 harm fixed
(-0.82 -> +0.50); d4w3 -0.265 unreachable by gating/clip (only
v4's half fixes it, at cost to d6). Detection exonerated — every
residual negative sits in the engagement transform.

## Arc verdict

Detection -> decision value is REAL but the transform is the
bottleneck: warehouse's lead-time channel converts trivially;
economy's reserve channel needs confidence-gated + (D,horizon)-
joint graduation. Any learned component re-entering the neural
gate must beat the deterministic transform, not just detection.

## awi-dec-v6 — third ontology (funnel): SUPPORTED + transform-dependence

New env/funnel.py: marketing nurture pipeline, leads -> signups at
t+D clipped by weekly demand (excess arrivals EXPIRE). Reactive
blind arm bullwhips; detection-informed pacing wins. 6 cells x 3
seeds x 8 episodes.

| cell | mean delta/ep |
|---|---|
| control_d0 | +0.00 |
| stationary_d3 | +184.2 |
| jitter_d2j1 | +47.5 |
| conditional_bulk | +248.8 |
| drop20 | **-227.8** |
| step_d1d3 | +147.2 |

Detection 18/18 correct. drop20 harm mechanism (refined by v7):
inflated spend (x1.33) exhausted cash before the pipeline filled —
death ~week 3, not arrival-expiry alone.

## awi-dec-v7 — transform-selection frontier: ONE_RULE_SUFFICES

3 paced variants x 6 cells. Flag-gated exploits never fire wrongly
(batch only under conditional, inflation only under leaky) -> the
full detect+exploit rule IS the per-cell oracle; selection headroom
= 0.0/ep. Mild inflation still halves drop20 value (+68 vs +135).
Transform risk = solvency constraint, not selector problem.

## awi-dec-v8 — economy triple rule: all-positive transform found

promote + half + horizon-clip vs all prior rules:

| cell/warm | triple | joint | promote | half | full |
|---|---|---|---|---|---|
| d4 w1 | +3.12 | +1.03 | +1.03 | +3.12 | +1.03 |
| d4 w3 | +1.65 | -0.27 | -0.27 | +1.65 | -0.27 |
| d6 w1 | +0.81 | +0.50 | +0.46 | -0.13 | -0.82 |
| d6 w3 | +0.43 | +0.89 | +0.88 | +0.43 | +0.88 |

Only rule non-negative on every cell (fails strict dominance on
d6w3). Residual optimality gap = (D,horizon)-coupled reserve
fraction — a design problem, not a detector problem.

## Arc summary (v1-v8)

Detection -> decision value REAL in 3/3 measured ontologies; the
decision TRANSFORM is ontology-specific (lead-time ordering /
gated reserve / paced spend). The neural-gate floor is now
specified at decision level, not just detection level.

# Part 2 — the threshold fingerprint class (awi-mech-v25,
# awi-dec-v11..v12)

## awi-mech-v25 — regime threshold: THRESHOLD_DETECTABLE

Second fingerprint class after the lag family: demand capacity
flips mu_lo -> mu_hi when hidden state crosses K (reputation
cliff). Detector `awi/funnel_scan.scan_demand_break`: pooled
two-segment existence + PAIRED per-episode vote between
customers-axis and week-axis pooled candidate breaks.

| cell | result |
|---|---|
| threshold_k40/k60/noisy/weak | promote threshold, 4/4 cells x 3/3 seeds |
| week_step_10/16 (confound) | time_step, 6/6 seed-cells |
| control_flat | 0 false promotes |

Detector-design lesson: (a) pooled-SSE axis comparison is weak
under collinearity (0.909 vs 0.893); (b) per-episode FREE-FIT
dispersion needs range normalization (un-normalized IQR gives the
wrong winner: customers 16.8/350=5% vs week 3/30=10%); (c) the
working test is paired per-episode voting on POOLED breaks —
same cross-episode structure as the lag-drift segments scan.
Identifiability is probe-dependent: per-episode constant spend
rates required.

## awi-dec-v11 — customers-threshold decision value: SUPPORTED,
AXIS_ATTRIBUTION_FREE

3 arms (blind EWMA+spike-adopt / aware kind-conditioned / naive
customers-only), 7 cells x 3 seeds x 8 eps:

| cell | aware-blind | naive-aware |
|---|---|---|
| threshold_k40 | +65.8 | 0.0 |
| threshold_k60 | +73.7 | 0.0 |
| threshold_noisy | +27.1 | +5.6 |
| threshold_weak | +13.9 | 0.0 |
| week_step_10 | +53.4 | +17.0 |
| week_step_16 | +57.3 | +12.5 |
| control_flat | +0.00 | 0.0 |

Anticipation (overbook arrivals at predicted crossing week) pays
~+50-80/ep. But misattribution is FREE: paced ordering saturates
the demand cap -> customers ~ mu_lo*week -> the policy re-couples
the axes the probe decorrelated. The vote loses evidence (aware
misclassified 6/6 step seeds) AND a customers-axis K_hat is a
correct week proxy.

## awi-dec-v12 — exposure threshold: SUPPORTED,
AXIS_ATTRIBUTION_FREE (again)

Leads-axis threshold (crossing week policy-controlled) + 3-axis
scan_demand_break3 (range-normalized per-episode dispersion):

| cell | aware-blind | naive-aware |
|---|---|---|
| exposure_k150 | +50.0 | +31.6 |
| exposure_k250 | +43.5 | +31.4 |
| exposure_noisy | +44.2 | +26.4 |
| exposure_weak | +2.9 | +10.7 |
| threshold_k40 | +81.3 | -21.7 |
| week_step_10 | +84.2 | -13.6 |
| control_flat | +0.00 | 0.0 |

The attribution-harm hypothesis INVERTED: naive loses on
threshold/step cells via DIFFUSE break position (-7..-33), not
wrong axis; on exposure cells it wins where the vote abstains.
Paced spend couples ALL monotone state variables to the calendar
(exposure ~ rate*week ~ customers). **Wrong axis, right time >
right axis, wrong time.**

## Threshold-class synthesis

1. Break EXISTENCE + TIMING carries the decision value (+16 to
   +51 pooled across both probes); axis attribution is forgiven
   when all state variables tick together — structural, not
   detector failure.
2. Detection quality is POLICY-DEPENDENT: probe-validated !=
   deployment-validated. Under the paced policy all axes
   recouple; the vote degenerates to "some break exists."
3. The paying transform is always anticipation: overbook
   arrivals for the predicted crossing week. Regime awareness
   without timing adds ~nothing.

## awi-dec-v13 — reversible regime (decayed ad-stock): SUPPORTED

Hidden decayed ad-stock: `A_t = decay*A_{t-1} + leads_t`; regime hi
while `A >= K` (hysteresis band `K_down` supported, untested at
decision level). The decay rate is hidden; cumulative raw leads
stay observable (agent's own order history).
`scan_adstock_threshold` grids decay rates, reconstructs A-hat
from the lead series, break-fits demand on A-hat, compares vs the
week axis — recovers the exact decay (0.9->0.9, 0.85->0.85) and
returns regime-level estimates (mu_lo_hat, mu_hi_hat).

Critical harness detail: paced ordering makes A-hat the same ramp
every episode -> crossing weeks don't disperse -> the week
confound can't be rejected -> the detector HONESTLY DEFERRED
EVERYWHERE on the first iteration (all-zero deltas). Fix: a shared
seeded per-episode spend multiplier (0.5-2.5x, identical sequence
across arms) — **spend diversity is the exploration rent the
detector charges**, and identical multipliers keep the pairing
fair.

| cell | aware-blind/ep | notes |
|---|---|---|
| decay90_k60 | +110.3 | exact decay |
| decay90_k200 | +530.0 | expensive regime sustained |
| decay85_k40 | +53.8 | d-hat=0.95 vs true 0.85, still pays |
| decay90_k200_hi16 | +0.00 | unprofitable — GATE declines 3/3 |
| week_step_10 | +0.00 | confound unharmed |
| control_flat | +0.00 | |

Pooled **+138.8/ep**, 3/3 scored cells positive, 0 deaths anywhere
— SUPPORTED per predeclared rule.

The maintenance transform decomposed itself during iteration —
three measured steps:

1. Unbounded entry push (`order = K - d_hat*A`) bled ~400 cash in
   week 1 and DIED — the v9 solvency recurrence.
2. Pure sustain (`max(est, 1.2*r*)`, `r* = K*(1-d_hat)`) lost the
   easy regimes — the value there was EARLY crossing.
3. Final transform: sustain rate + **cash-fraction-bounded entry
   push** (`min(0.5*cash/lead_cost, push, 3*est)`) + a
   **detector-level profitability gate** — maintain only if
   `r**lead_cost <= (mu_hi_hat - est_lo)*signup_value`, deferred
   until mu_hi_hat is observed. The scan's own segment means
   decide WHETHER to sustain — the first transform with internal
   economics, not just timing.

## Threshold-class CLOSED (v13)

Permanent regimes (v11, v12): anticipation transform, axis
attribution forgiven. Reversible regime (v13): maintenance
transform, profitability gate, solvency-bounded entry push. Both
sub-mechanisms mapped detect -> decide with controls exactly 0.
The hysteresis band (`K_down`) is the only named remainder —
exists in env, untested at decision level, declining value.

## awi-dec-v14 — hysteresis band: BAND_VALUE_NOT_SUPPORTED
(structural)

Enter at A>=K_up, exit at A<K_dn=K_up-band. Three arms: blind /
awareK (v13 transform verbatim) / awareBand (entry push to
k_up_hat, sustain at k_dn_hat rate, regime-membership tracking
from observed demand). Band estimated per-episode from entry/
exit levels under d_hat.

| cell | awareK-blind | awareBand-awareK |
|---|---|---|
| noband_k100 | +312 | -102 (one amortized probe) |
| hyst_k140_b40 | +459 | -134 |
| hyst_k140_b80 | +459 | -239 |
| hyst_k100_b40_d85 | +490 | -127 |
| hyst_k400_b150 | +0.0 (flat 3/3 — undetectable) | +0.0 |
| hyst_k140_b10_hi16 | +0.0 | -11.6 |
| week_step_10 | +0.0 | 0.0 |

Three structural findings:

1. **The cheap-hold edge cannot bind where it's observable.** If
   serving spend >= sustain rate, order~mu_hi holds A>>K_dn for
   free — the band-aware saving is structurally ~0. The edge only
   exists when K_dn*(1-d) > mu_hi.
2. **The binding geometry is undetectable.** hyst_k400_b150 needs
   entry pushes beyond probe-trajectory reach; the regime never
   engages, detector reads flat on 3/3 seeds.
3. **The band edge is observable only by lapsing.** Monotone-ramp
   spend produces ZERO exits (measured entries=2, exits=0 without
   probes); a deliberate descent costs ~(descent+refill lag)*
   uplift — scaling with band DEPTH (b80 -235 vs b40 -134). One
   amortized descent is the noband -102.

Falsified prediction: the single-K band-trap (sustain at break
~K_dn, never re-enter) did NOT materialize — the pooled break
lands ~K_up because band-region observations are traversed too
fast to attract it. awareK remains +312..+534 vs blind on
hysteresis cells — the v13 transform is already sufficient.

## Threshold class CLOSED (v14)

Permanent regimes (v11, v12): anticipation transform. Reversible
(v13): maintenance + profitability gate + solvency-bounded push.
Hysteresis (v14): NEGATIVE — band edge costs a lapse to observe
and pays less than that in every detectable geometry. The
mechanism class is closed at a theorem-shaped bound:
**band value < observation cost** wherever detection is possible.

# Part 3 — the seasonal fingerprint class (awi-mech-v26,
# awi-dec-v15)

## awi-mech-v26 — periodic demand: SEASON_DETECTABLE

mu_t = mu*(1 + amp*sin(2*pi*(t+phi)/P)). A third mechanism class:
the signature is MULTI-MODAL on the calendar axis — no single
break can fit it, and the confound direction inverts (APERIODIC
events — steps, threshold ramps — are what could masquerade as
low-frequency power).

Detector scan_demand_season: per-period linear (a, b*sin, c*cos)
quadrature fit pooled across episodes (phase-free); best period
must beat flat AND the best week-break by margin.

Result (3 seeds x 8 eps x 8 cells, 1.6s): 4/4 season cells
promote on 3/3 seeds — including weak amp=0.2 and the P=16 cell
with only ~2 observable cycles; exact period recovery
(8/8/12/16), amp within ~2%, mu within ~1%. All three confounds
(steps at week 10/16, threshold ramp) flat-reject (gains
0.05-0.13 vs 0.30 threshold). 0 control false promotes.

Notably: NO spend multipliers needed — demand is exogenous to
spend, so the week axis IS the causal axis; the threshold class's
policy-dependence bound does not apply to this family.

## awi-dec-v15 — phase anticipation: SUPPORTED +292.4

The paying transform is forecast-ahead ordering: at week t, order
for the demand forecast at arrival week t+D — the sinusoid's own
parameters carry the prediction through the pipeline delay. A
THIRD transform channel (lag: pipeline correction; threshold:
crossing; ad-stock: maintenance; season: phase).

| cell | aware-blind/ep | detected |
|---|---|---|
| season_p8_a05 | +544.9 | P8.0, amp~0.50 |
| season_p8_a02 | +181.3 | P8.0, amp~0.20 |
| season_p12_a04 | +430.9 | P12.0, amp~0.41 |
| season_p16_a04 | +305.1 | P16.0, amp~0.40 |
| week_step_10 | +0.0 | ambiguous/flat |
| control_flat | +0.0 | flat |

Pooled +292.4/ep — the largest single-protocol decision value in
the program, and it scales with amplitude (~3x for 2.5x amp). The
hedge (+0.6*sd) reflects the asymmetric loss: undershoot loses
signup_value-lead_cost per unit, overshoot wastes lead_cost.

## Cross-family synthesis (three classes closed)

| family | detection | transform | bound |
|---|---|---|---|
| lag (v1-v10) | settle identity | pipeline correction | class labels load-bearing |
| threshold (v25, v11-v14) | break attribution | crossing + maintenance + gate | policy-dependent; hysteresis negative |
| season (v26, v15) | quadrature fit | phase anticipation | none found — clean value |

Detection transfers across mechanism classes; transforms remain
class-specific — the seasonal arm's forecast is worthless for a
threshold and vice versa. The program's bar for any learned
component now spans THREE transform types.

## awi-dec-v16 — the composed arm: COMPOSED_SUPPORTED +237.3

The program's integration claim: ONE arm runs all four scans
(season, adstock, break3, classify_delivery) at each episode
boundary and dispatches on the first promote in precedence
season > adstock > threshold > lag > baseline (most distinctive
signature first — a half-cycle can fool a break detector, a
saturating ramp can fake low-frequency power).

| cell | aware-blind/ep | dispatch |
|---|---|---|
| season_p8_a05 | +622.9 | season |
| decay90_k200 | +530.0 | adstock |
| threshold_k40 | +23.6 | time_step (misattributed, positive) |
| week_step_10 | +9.6 | time_step |
| lag_d5 | +0.0 | lag (paced = baseline; unscored) |
| control_flat | +0.00 | none |

Zero misattribution harm; control exactly 0; no unmatched deaths.

### What composition measured that the units could not

1. **Anticipation must be sized to the forecast, not a
   multiplier.** The first draft reused v11's `2x est` overbook —
   measured -62/ep on week_step_10 (a 20->30 step overshot by
   ~2x). Sizing the overbook to `mu_hi_hat + 0.6*sd` turned the
   same cell to +9.6. The correct object is the forecast demand
   level, and the detector's own segment means supply it.

2. **Wrong-axis forgiveness survives composition.** On
   threshold_k40 the break scan misclassified as time_step under
   deployment trajectories (the standing policy-dependence
   bound), yet the cell earned +23.6 — the w* clock lands near
   the true crossing week and a runner-up customers-axis hedge
   adoption clock costs nothing when the axis call is wrong.
   Three failed falsifiers now (v11, v12, v16-composition) —
   misattribution harm is not where the loss lives.

3. **Two families contribute zero incremental value by
   construction.** lag_d5 is exactly 0 (paced ordering IS the
   EWMA-paced baseline — v6's lag value was measured vs a
   reactive one); decay90_k60 was structurally unscorable at
   mu=20 (serving sustains A*=200>>60 — the v14 bound), so the
   scored cell is k200 where entry requires the push.

### Program-level terminus

All three fingerprint families compose into one arm with no
cross-family harm, and every transform family carries measured
decision value. The mechanism-aware POLICY is the deliverable the
detect->decide arc was building toward; each family's bound is
now documented (lag: class labels; threshold: policy dependence
+ hysteresis observation cost; season: none found).

## awi-mech-v27 — cross-ontology transfer: TRANSFER_DETECTABLE

Do the post-lag detector families transfer to the warehouse
ontology? v23/v24 measured lag transfer as channel-quality-gated;
the spectral/break families had only ever run on funnel records.
Answer via a pure field-rename adapter
(`awi/warehouse_scan.to_funnel_records`): customers<-cum_sales,
exposure<-cum_ordered, leads<-ordered.

| cell | season | break3 | adstock |
|---|---|---|---|
| season_p8_a04 | season 3/3 (P=8.0 exact) | flat | flat |
| season_p12_a04 | season 2/3 (P=12.0) | flat | flat |
| season_p8_a02 | flat/defer (amp*mu 2.8 vs sd 2) | flat | flat |
| thr_sales_k120/k150 | flat | threshold 3/3 | defer |
| thr_orders_k200 | flat | exposure 2/3 (finer, correct) | adstock 2/3 |
| week_step_12 | flat | time_step 3/3 (right axis) | defer |
| delay_step_w10 | flat | flat | flat |
| control_flat | flat | flat | flat |

Zero confound misattribution; control clean. Findings:

1. **The channel-quality bound does not bind these families** —
   week+demand suffices for season; ONE monotone cumulative
   field per axis (cum_sales, cum_ordered) suffices for break3.
   The transfer cost is a field rename, not a schema rebuild.
2. **Axis attribution goes finer, not wrong**: the orders-axis
   regime classifies `exposure` — the true channel — not the
   generic `threshold`.
3. **Exposure thresholds are the d->1 adstock limit**: the
   adstock scan promotes `adstock` 2/3 on thr_orders_k200 —
   cum_ordered growth IS ad-stock with decay 1. Mechanistically
   correct overlap, not misattribution.
4. Detectability bound reproduced across ontologies: amp*mu
   below ~1.4x sd rejects (p8a02).

Warehouse mechanisms added: demand_season_*, demand_threshold /
order_threshold + demand_mu_hi, demand_step_*. 70/70 existing
warehouse tests unaffected by the additive obs() fields.

## awi-dec-v17 — composed arm in warehouse: COMPOSED_TRANSFER_SUPPORTED +48.4

The last matrix cell: does the DISPATCHER transfer to a second
ontology where the transforms must be re-derived? (v1-v8
measured transforms as ontology-specific.) The aware arm keeps
the warehouse base-stock shape and re-parameterizes it purely
from detected parameters through the same precedence.

| cell | aware-blind/ep | dispatch |
|---|---|---|
| delay_d4 | +146.5 | lag/adstock — h=L+1 correction, stockouts halved |
| thr_orders_k200 | +32.2 | adstock (d->1 limit) -> exposure anticipation |
| thr_sales_k120 | +23.5 | adstock/threshold anticipation |
| season_p8_a04 | +18.5 | season |
| week_step_12 | +21.6 | time_step (confound, positive) |
| control_flat | +0.8 | adstock false-promote, costless |

Two transform iterations were measured, both real failure modes:

1. **Point forecast -> horizon integral.** mu_t keyed to the
   forecast at w+h under-orders the rising leg and over-orders
   the falling leg (measured -2.4/ep; stockouts ABOVE blind
   40 vs 32). Leadtime demand is the integral over [w+1, w+h].
2. **Pooled level -> episode-local level.** env.reset draws
   demand_mu ~ U(8,22) per episode; pooled mu_hat mismatched
   the episode's own baseline (-15.5/ep on s6303). Fixed:
   detected shape x episode-local mean -> +18.5/ep.

Grace property: self.L is set BEFORE family dispatch, so the
lag correction rides along even when another family wins —
delay_d4 earned +146 under an 'adstock' label.

Finding: scan_adstock_threshold can false-promote on
flat-demand warehouse records (control dispatched 'adstock'
all 3 seeds) — costless (+0.8) because the break_det gate
requires post-break demand evidence, but a real detection
limitation noted for the adapter path.

## awi-mech-v28 — confounded-channel tier: ENDOGENOUS_MISATTRIBUTION

The third transfer tier: economy has NO clean demand observable
— the adapter maps demand <- revenue = demand x price x share,
and the agent's own actions move the channel. Two-sided result:

| cell | season | break3 | adstock |
|---|---|---|---|
| control_flat | reject | defer | **adstock 2/3** (false promote) |
| season_p6_a05 | reject 3/3 | defer | mixed |
| regime_step_12 | defer | time_step 2/3 | mixed |
| price_step_m12 | reject | mixed (promote 1/3) | adstock 1/3 |
| price_probe_every3 | reject | time_step 1/3 | adstock 2/3 |

The bound, measured both ways:

1. **Endogenous structure promotes.** On flat demand the
   adstock scan promotes 2/3 seeds — `leads <- spend` is the
   agent's own spend, and spend genuinely causes future
   revenue: the reconstruction finds the agent's own causal
   footprint and labels it an environmental ad-stock regime.
   Detection is true; attribution is wrong-cause.
2. **Exogenous structure partially survives.** The
   REGIME_GROWTH step promotes `time_step` 2/3 (a real growth
   break through the proxy); the demand_shock sinusoid never
   surfaces (0/3) — smeared by customer-integration and the
   price multiplier.

**Transfer taxonomy, complete:**

| tier | ontology/channel | result |
|---|---|---|
| free rename | warehouse (v27) | TRANSFER_DETECTABLE |
| channel-quality gate | economy lag (v23/v24) | needs derived channel + validity mask |
| confounded proxy | economy demand (v28) | ENDOGENOUS_MISATTRIBUTION |

Program implication: where the observable is policy-confounded,
a mechanism-aware arm "learns its own actions" — the sharpest
form of the policy-dependence bound, and the measured reason a
demand-mechanism arm cannot run on economy records without an
agent-action-disentangled channel (e.g., a no-action counter-
factual lane or price-controlled revenue residuals).

### awi-mech-v29 — self-knowledge deconfounding: PARTIAL [MEASURED]

v28's bound named its own repair: the agent *knows its own
actions*. Two-part deconfounding on the same 5 cells x 3 seeds:

- **demand <- Delta(sum_customers)**: acquisition flow (feat[12]),
  not the price-multiplied revenue level.
- **action mask**: weeks where the agent took a demand-moving
  action (PRICE/BUILD/BUY/HIRE/SPEND) + 1-week tail get demand
  interpolated over unmasked neighbors — the agent's fingerprint
  deleted from the channel (v23 validity-mask idea, applied to
  confounding rather than completeness).

Measured vs the raw revenue proxy on identical records:

| cell | raw (v28) | masked |
|---|---|---|
| control_flat | adstock 2/3 | clean 2/3 |
| regime_step_12 | time_step 2/3 | detected 3/3 (label shifts) |
| season_p6_a05 | 0/3 | 0/3 as season |
| price_step_m12 | time_step 2/3 | still promotes 2/3 |
| price_probe_every3 | time_step+adstock 2/3 | clean 2/3 |

Three findings:

1. **Masking repairs the transient endogeneity** — the flat-cell
   adstock promote (the agent's own spend->revenue footprint)
   drops from 2/3 to 1/3; repeated probe-price noise is masked
   away on 2/3.
2. **Persistent actions are unmaskable** — the one-shot repricing
   still promotes 2/3: a permanent share shift means every week
   after the action is "clean" yet carries the break; deleting it
   would require deleting the whole tail. The bound isn't the
   mask — it's that a *state change* is not a *transient*.
3. **The instrument channel re-confounds** — residual promotes
   land on the `exposure` axis (cum_spend), the agent's own
   autocorrelated series. Masking the *outcome* channel does
   not de-confound the *instrument* channel; that would need
   masking the axes too, or an instrument the agent doesn't
   control.
4. **Family attribution is channel-dependent** — the regime
   break that promoted `time_step` on the revenue proxy promotes
   `threshold`/`adstock` on the flow proxy: same exogenous event,
   different surface signature. Class labels are a property of
   (mechanism x channel), not mechanism alone — a fourth
   restatement of the v6-v16 class-label lesson.

Season on economy: measured negative on three proxies now
(revenue, Delta-customers masked, and the explore variant) —
the sinusoid does not survive customer-integration under this
population model, not merely under confounding.

### awi-dec-v18 — decision value on the confounded ontology: MISATTRIBUTION_HARM [MEASURED]

The last matrix cell: does ACTING on masked-adapter detections
earn or harm? Aware arm = scripted_founder + dispatch tilt
(break+direction -> growth/conserve; adstock -> steady spend;
season -> phase spend), measured against blind AND a
detection-independent NULL arm (the same steady-invest tilt,
always on — the falsifier for 'the gains are just a generic
investment bias on a deliberately-passive baseline').

Post-design amendments (v14 pattern): explore_frac 0.3 -> 0
(deployment arms — economy is survival-dominated, -1 death
penalty); shared rng pairing; break_at >= 4 dispatch guard
(early 'breaks' are trajectory curvature).

Measured (3 seeds x 8 paired eps, horizon 24):

| cell | aware-blind | null-blind |
|---|---|---|
| regime_step_12 | +0.12 | +0.05 |
| season_p6_a05 | +0.41 | +0.38 |
| price_step_m12 | +0.50 | +0.52 |
| control_flat | +0.23 | +0.20 |

Attribution margin on the mech cell: **+0.07** — detection adds
a real but small premium where the mechanism exists. But on
control_flat s41 the aware arm earned -0.55 relative to the NULL
arm (2.53 vs 3.08): endogenous promotes fired regime_dn, the
conserve tilt suppressed investment the economy rewards, and the
detection-free baseline won outright.

**The confounded-tier decision bound**: a mechanism-aware
founder on the confounded channel earns LESS than the same
founder with a detection-free steady-invest rule. The margin
partial deconfounding buys (+0.07) cannot pay the false-dispatch
tax (-0.55). Mechanism-awareness needs a channel where the
detections are right OFTEN ENOUGH to cover their wrongness — and
the economy's per-month action granularity gives the tilt only
~3 decision slots per 4 episodes to express itself anyway.

Coverage matrix — complete on all three ontologies:

| | funnel | warehouse | economy |
|---|---|---|---|
| detection | v6-v26 | v27 | v28, v29 |
| decision | v1-v16 | v1, v17 | **v18** |
| composition | v16 | v17 | (v18 bound) |

# awi-dec-v19 — reserve-transform held-out sweep: TRADE_OFF_REAL_HELDOUT [MEASURED]

Frozen grid: reserve fraction {0,0.25,0.5,0.75,1} x clip {none,horizon};
promote-gated scan_settle_lag engagement; disjoint development seeds
(5101..5404) and holdout seeds (8101..8404), d4/d6/control_d0 x warm {1,3}.

Development-only maximin selected `f1_none` (min +0.757/ep, pooled
+1.490/ep). Held-out confirmation failed decisively: the same arm fell to
min -1.049/ep, pooled -0.313/ep; d6/warm1 was -1.049/ep. No frozen-grid
arm passed every held-out gate. Detector sanity was clean (reference exact-D
rate 1.0 in every development non-control cell) and control_d0 drift was 0.
The f0 floor-only arms were exactly zero, isolating reserve sizing as the
transform difference.

Interpretation: the economy reserve-transform benefit is seed-fragile. The
earlier triple-rule all-positive result was real on its seeds but does not
generalize under this disjoint-seed confirmation protocol. Detection remains
exonerated; decision-level constructor evidence is weaker than same-seed
transform sweeps implied. Artifact data/awi_dec_v19_reserve_transform_sweep.json
sha256 75a84ac791c14b9ff81cad0edab9a6bf2311c51909fb730b3a5b7a09ab9d6c1f.

# awi-dec-v20 — whale-churn hedging decision probe: INCONCLUSIVE / positive support absent [MEASURED]

Frozen cells control_w0 / w0.2 / w0.4, 6 seeds x 32 paired episodes x 24
months. Arms: blind scripted founder, detection-free fixed hedge
(`rho=0.10`), oracle exposure hedge (upper bound), and episode-deduplicated
`scan_whale_churn` hedge. Reserve rule: throttle only baseline-allowable
spend so cash remains at least runway floor plus six months of revenue at
risk. No post-hoc rho/reserve tuning.

Controls were unusually clean: oracle control drift exactly 0, control
false-promote rate 0, exact hidden whale-event counts identical across arms
(mean mismatch 0), and blind w0.4 event exposure sufficient at 0.385 events/
episode. Detection also worked: 93.45% of post-warm w0.4 rows used a
promoted detection, versus 0% in control.

Decision value did not appear. In w0.4:

| comparison | paired reward delta/ep, seed CI95 | whale-death delta |
|---|---:|---:|
| oracle - blind | -0.00119 [-0.00535,+0.00298] | 0 |
| oracle - null | +0.00042 [-0.00300,+0.00384] | 0 |
| detected - null | +0.00046 [-0.00139,+0.00231] | 0 |
| detected - blind | -0.00114 [-0.00200,-0.00028] | 0 |

Whale deaths were rare and identical across arms (1/192 episodes in every
w0.4 arm). The oracle hedge throttled only 1.04% of steps and had any
throttle in only 32/192 episodes. Thus detection was clean but the
predeclared hedge had no measurable positive decision effect; any oracle
benefit is bounded above by roughly +0.003/ep, negligible relative to mean
reward 2.51. Formal verdict remains the predeclared INCONCLUSIVE because the
upper confidence bound is positive; scientifically, the positive hedging
hypothesis is unsupported and bounded near zero for this reserve family.
Artifact data/awi_dec_v20_whale_hedging.json sha256
870f45f822ab01ea1a0682de4e6d64ee711bfc0bc2bebab379d5f7a4ff5fa4d7.

Interpretation boundary: this does not prove every concentration-risk hedge
impossible. It does close post-hoc tuning of this reserve family and further
weakens the inference from clean episodic detection to decision-level
mechanism value.

# awi-mech-v30 — randomized-instrument identifiability: RANDOMIZED_INSTRUMENT_IDENTIFIES_IRF [MEASURED]

Frozen cells: fixed vs independently randomized SPEND-probe timing under flat and exogenous-regime demand, plus a zero-dose randomized control. 8 seeds x 200 episodes/cell x 24 months. The base policy removes organic SPEND while preserving RNG-draw parity. The estimator regresses net customer flow on probe-lag indicators with episode and calendar-month fixed effects. The oracle is a paired same-snapshot replay inside the same simulator and is validation-only, never an input to the observational fit.

Measured result: fixed timing added zero incremental rank in every seed, exactly as predeclared; randomized timing added three ranks in every seed. In flat_random, observational IRF [0.002780,0.001356,0.000539] versus oracle [0.002517,0.001302,0.000451], normalized RMSE mean 0.152 and 8/8 seeds within threshold. In regime_random, observational IRF [0.002708,0.001327,0.000280] versus oracle [0.002550,0.001183,0.000496], normalized RMSE mean 0.156 and 8/8 seeds within threshold. Mean delivery was 0.9025/0.91625; gate-hit rates about 27.5%/28.4%. The zero-dose oracle placebo was exactly zero in all seeds among 549 base-WAIT episodes.

Interpretation boundary: this is synthetic same-simulator estimator consistency for a gated intent-to-treat three-lag IRF. It is not independent causal truth, not real marketing evidence, not scan-repair validation, not decision-value evidence and not architecture qualification. Fixed-cell coefficients are null because they are non-identified. Artifact data/awi_mech_v30_randomized_instrument.json sha256 6e0c5a3ac2e054d138bda71b9246c43299a8abac1f293240282539d1874e108a; runtime 103.06s.
