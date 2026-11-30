# 12 — Post-remediation measurement: calibration, causal gate, small-task battery

Implements the remaining specified-but-unbuilt items from the IBR-1 source
document (§7 forecast-oracle coverage, §8 small-task battery, §9
evidence-gated causal learning, §10 calibration infrastructure). Every
number below is `[MEASURED]` on this machine, synthetic-local; nothing
here is a real-world competence claim.

Source commit: branch `devin/mdp-implementation-ucr`, post-`50d2b6e`.
Reproduce:

```
PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  python scripts/forecast_calibration.py
PYTHONPATH=. OMP_NUM_THREADS=1 python scripts/causal_gate_eval.py
PYTHONPATH=. OMP_NUM_THREADS=1 python scripts/small_task_battery.py
```

Artifacts (gitignored `data/`): `forecast_calibration_v1.json`,
`causal_gate_eval_v1.json`, `small_task_battery_v1.json`,
`ibr_oracle_det_bakeoff.json`.

---

## §10 Calibration infrastructure — BUILT and MEASURED

`belief/forecast_scoring.py` (~120 lines): proper scoring rules and
diagnostics over binned next-state forecasts — multiclass Brier, negative
log-likelihood, signed forecast bias (pred bin − actual bin), argmax miss
rate, and top-mass coverage (`cover_0.5`, `cover_0.9`: fraction of true
outcomes inside the smallest predicted-probability mass reaching 50%/90%).
Validated: finite-input checks, invalid probability rejection, shape
mismatch, empty data, deterministic outputs. 10/10 tests
(`tests/test_forecast_scoring.py`).

`scripts/forecast_calibration.py` compares four providers on identical
held-out transitions across three regime tables, per-field and
mean-aggregated.

**Provenance caveat (disclosed, not silent):** the historical bakeoff WM
checkpoint is a documented unavailable fixture (`data/bakeoff_ckpt_19f.pt`
is a byte-copy of the stage-0 LM fixture). The script therefore trains a
fresh `aean_tiny` WM on 327 transitions under the same collection
protocol and records `"source": "fresh aean_tiny WM ... not the
historical artifact"` in the artifact. Neural-provider numbers are
indicative, not comparable to the historical checkpoint's.

Aggregate mean over 19 fields, 104 transitions `[MEASURED]`:

| provider | miss | bias | brier | logNLL | cov50 | cov90 |
|----------|------|------|-------|--------|-------|-------|
| persist  | 0.083 | −0.019 | 0.166 | 2.293 | 0.917 | 0.917 |
| ridge    | 0.191 | −0.055 | 0.821 | 2.140 | 0.934 | 0.985 |
| neural   | 0.330 | −0.325 | 0.523 | 1.289 | 0.800 | 0.969 |
| probe    | 0.320 | −0.161 | 0.840 | 2.240 | 0.914 | 0.969 |

Findings, consistent with prior isolation runs:

- Persistence remains the best point forecaster (lowest miss, lowest
  Brier). The neural WM is worst on miss rate in every regime and
  degrades under citizen demand (miss 0.49, bias −1.11) — the proper
  scores quantify what the miss rate alone showed before.
- Neural has the *best* logNLL (1.289) despite the worst miss rate — it
  hedges mass across bins rather than committing; ridge is the opposite
  (well-covered but flat: cov90 0.985 at Brier 0.82). The two error
  modes are now separately measurable, which was the point of §10.
- Coverage diagnostic exposed that persistence "coverage" is degenerate
  (one-hot prediction → cov50 = cov90 = accuracy 0.917) — the metric
  correctly refuses to credit confidence it doesn't have.

## §9 Evidence-gated causal layer — BUILT and MEASURED

`belief/causal_gate.py` (~165 lines): classifies a claim+evidence record
as `observational_association` / `mechanistic_hypothesis` /
`identified_intervention` / `unidentified`. Promotion to identified
requires controlled-intervention evidence, declared uncertainty, an
explicit confounder review, and a falsifiable mechanism statement —
checked as a hard requirement list, not a score. `permits_effect_claim`
is false below identified. A model declaration or `do()` call on an
unvalidated model cannot satisfy the gate. Advisory/read-only. 16/16
tests (`tests/test_causal_gate.py`).

`scripts/causal_gate_eval.py` verifies the gate end-to-end in an env
whose causal structure we control (`data/causal_gate_eval_v1.json`,
72 paired states, wall 3.2s) `[MEASURED]`:

- Ground truth: paired `do()` PRICE-UP vs WAIT via snapshot/restore —
  revenue effect **+0.0239 ± 0.0026**.
- Confounded arm (assignment `revenue > median → price_up`, corr(rev,
  Δrev)≈0.5): naive estimate **+0.0470, bias +0.0231** — a 2× overestimate,
  gate verdict `observational_association`, no effect claim permitted.
- Randomized arm: estimate **+0.0184, bias −0.0055** — covers truth
  within 2×SE; gate verdict `identified_intervention`, claim permitted.
- Mechanism-without-intervention arm: `mechanistic_hypothesis`, no
  effect claim permitted.

All five verification checks pass, including that real confounding —
not just a formal difference — is detectably worse than controlled
assignment.

## §8 Small-task battery — BUILT and MEASURED

`scripts/small_task_battery.py`: four frozen probes (frozen split:
train seeds 8200+i, test seeds 9100+i, disjoint; horizon 20; episodes
round-robin across default / tom-2 / citizens-64 configs; explore 0.5).
Each task pairs a trivial baseline against a ridge learner at three
nested train fractions {0.25, 0.5, 1.0} — the learning curve separates
"more data helps" from "representation limit". 7/7 tests
(`tests/test_small_task_battery.py`).

`data/small_task_battery_v1.json` (wall 33s) `[MEASURED]`:

| task | baseline | ridge (full) | curve 0.25→0.5→1.0 | verdict |
|------|----------|--------------|-------------------|---------|
| T1 insolvency (dies in horizon) | maj bal_acc 0.500, brier 0.500 | **0.625**, brier 0.278 | 0.531→0.563→0.625 | learnable, data-limited |
| T2 demand-shift (regime change next step) | maj 0.500 | **0.500** | flat at all scales | no signal found — honest negative |
| T3 churn direction (−1/0/+1) | persist 0.333 | **0.745**, acc 0.788 | 0.483→0.644→0.745 | strongly learnable |
| T4 intervention effect (paired do() rmse) | zero 0.0579, mean 0.0505 | **0.0186**, bias +0.0008 | n/a | ridge captures state-conditional effect structure |

- T2 is a genuine negative result: 19.3% of steps precede a regime
  change, and ridge cannot separate them from the negative class at any
  tested scale — next-step regime transitions are not predictable from
  observable state in this env (consistent with regime being exogenous).
- T1's rising curve suggests the insolvency signal is real but
  data-limited — the one task where more transitions would plausibly
  help; T3 is already strong; T4 shows conditional effect estimation
  works far better than a constant treatment effect.

## §7 Forecast-oracle arm coverage — arms EXIST; det arms now measured

`eval/baselines.py` already implements the full arm set the document
asks for: `puct` (neural transition), `puct_persist`/`puct_ridge`/
`puct_noise` (PUCT over deterministic transitions with neural
prior/value/reward heads — isolates what the neural WM contributes),
and `env_oracle` (true-env rollouts — the perfect-model ceiling).

Previously measured (canonical bakeoff `data/ibr_validation_bakeoff.json`,
quick mode): `env_oracle` 1.00 survival everywhere; `puct` ties rules
in-distribution (0.33), beats them under ToM (0.67 vs 0.00), collapses
under citizens (0.00 vs 0.33). The `puct_det` arms were present but
never run — gap closed by `data/ibr_oracle_det_bakeoff.json`
(`--policies rules,puct_persist,puct_ridge,env_oracle`, 1 seed ×
3 episodes × 3 tables, quick-bakeoff convention) `[MEASURED]`:

| table | rules | puct_persist | puct_ridge | env_oracle |
|-------|-------|--------------|------------|------------|
| in_distribution | 0.33 | 0.33 | 0.33 | 1.00 |
| shifted_tom | 0.00 | **0.67** (ret +1.64) | **0.67** (ret +11.50) | 1.00 |
| shifted_citizens | 0.33 | 0.00 | 0.00 | 1.00 |

**Headline result:** the deterministic-transition arms replicate the
neural PUCT profile *exactly* — tie in-distribution, win under ToM
(0.67, identical to `puct`), collapse under citizens (0.00, identical
to `puct`). **The learned transition model contributes nothing
measurable in any regime: both the advantage and the failure live
entirely in the prior/value/reward heads plus search.** This is the
sharpest confirmation yet of the world-model diagnosis (artifact 07).

Two secondary findings:

- Under ToM, `puct_ridge` earns ~7× the return of `puct_persist` at
  identical survival (11.50 vs 1.64) — a *better* deterministic
  transition converts the same head-driven action ranking into more
  value. Transition quality does matter for return magnitude even
  though it is not the survival bottleneck.
- `puct_det` is therefore not a degraded approximation arm: in this
  env it is equivalent to neural PUCT on survival at lower model
  complexity, and the remaining oracle gap (rules/PUCT 0.00–0.67 vs
  oracle 1.00) is now cleanly attributable to the heads/estimation
  layer, not transition fidelity. The bakeoff's own verdict unchanged:
  no learned policy beat rules on aggregate — NO-ADVANCE stands.

## §6 Three-arm experience experiment — ALREADY RUN (B1+B3)

The document's A/B/C comparison was executed as the frozen B1+B3
remediation (artifact `11_B1B3_REMEDIATION_RESULTS.md`,
`tests/test_evidence_adjustment.py` 24 tests, EAC suite 13/13, UCR
regression 20/20): A = original declared-utility baseline, B = pooled
domain-mean adjustment, C = per-metric validated-history retrieval.
C was the only arm never worse than baseline and the one wired into
`ops/cognitive_runtime.py`. No re-run needed.

## What remains `[NOT RUN]` / open

- Task-specific *neural* probes in the battery (deferred — field-level
  neural-vs-ridge is covered by the calibration table above and X6
  scaling; a task-conditioned neural head is a new component and needs
  an operator decision, not a default build).
- Historical-checkpoint calibration parity (blocked on the documented
  unavailable fixture; the fresh-WM fallback is disclosed).
- Multi-seed det-bakeoff (measured run is 1 seed × 3 episodes × 3
  tables, matching the prior quick-bakeoff convention; SEs absent, so
  the exact profile match could still be seed-lucky — a 4-seed paired
  confirmation is the cheap next step).
- All numbers are synthetic-local control-plane evidence.
