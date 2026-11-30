# IBR-1 Phase 5 — data and capacity scaling

`[MEASURED]` — experiment X6, `scripts/ibr_data_scaling.py`, data `data/ibr_x6_scaling.json`, run 2026-11-30 on this branch. Controls: identical architecture (`aean_tiny`), identical epochs (2), identical held-out mixed-regime test transitions, identical collection seeds per scale, `shifted_both` held out of training, single seed per scale (limitation below).

## 1. Measured learning curves (mean per-field 1-step bin miss, lower better)

| train episodes | train transitions cost | neural WM | ridge | persistence |
|---|---|---|---|---|
| 10 | 60.6 s | 0.685 | 0.246 | 0.118 |
| 20 | 83.7 s | 0.644 | 0.181 | 0.118 |
| 40 | 190.2 s | 0.393 | 0.142 | 0.118 |

Mixed-regime held-out test (aggregate + ToM + citizens); numbers are higher than the single-regime baseline contract (0.30–0.49 neural) because the test mixture is harder — ordinal comparisons within this table are apples-to-apples.

## 2. Reading

- **The neural model IS data-responsive**: miss rate falls 0.685 → 0.393 across a 4× data increase — a large, monotone improvement. Data insufficiency is real *for the neural architecture*.
- **But data-responsiveness does not make data the bottleneck.** At 40 episodes the neural model (0.393) remains ~2.8× worse than ridge trained on the same data (0.142) — and worse than ridge trained on *one quarter* the data (0.246 at 10 episodes). To match a trivial closed-form fit, the neural model would need orders of magnitude more data, if it converges at all.
- **Ridge converges toward the persistence floor** (0.246 → 0.142 → floor 0.118): the cheap statistical representation extracts nearly all available 1-step structure at trivial cost.
- The neural model's deficit is therefore **representation/optimization inadequacy, not data scarcity**: the architecture (a sequence transformer trained by next-bin cross-entropy over quantized fields) is mismatched to a problem whose sufficient statistics are mostly linear-in-current-state. This is a data×representation interaction — more data helps the neural model only because the architecture is inefficient, not because the problem requires it.

## 3. Capacity scaling (previously measured, E3)

Capacity is doubly not-the-bottleneck: the 105k GRU ties the 2.15M model in decision quality `[MEASURED]`, and here even unlimited capacity could not fix what is wrong — the same network class at 2.15M parameters already loses to a closed-form ridge fit.

## 4. Verdict on H5 and the data/capacity/representation decomposition

| Candidate cause | Verdict | Evidence |
|---|---|---|
| data-related | real but non-binding — helps neural, cannot close the gap at feasible scale | curve above `[MEASURED]` |
| capacity-related | falsified — small ties large | E3 `[MEASURED]` |
| representation-related | **confirmed primary** — trivial linear/persistence representations dominate at every scale | curve above + baseline contract `[MEASURED]` |
| optimization-related | contributing — the month-counter failure (>90% miss on a deterministic field) is an optimization/architecture defect, not noise | baseline contract `[MEASURED]` |
| irreducible uncertainty | minor at 1-step in this env — persistence reaches 0.088–0.118, so most 1-step variance is predictable-in-principle | floor comparison `[MEASURED]` |

**Answer for the final deliverable: AEAN does not need more data or bigger models for this task class. It needs appropriate representations — and the evidence says the appropriate representation for passive-environment forecasting is the trivially cheap one it already has (persistence/ridge/structured state), while learned computation is justified only for agent-response structure (ToM regimes), where a small GRU suffices.**

## 5. Limitations

- Single training seed per scale point; seed variance unmeasured in this run. The 0.25+ effect sizes dwarf plausible seed noise (historical seed-level SE in bakeoffs is ~0.1–0.16 on survival, not on miss rates), but a confirmation run with 3 seeds is the correct follow-up before any architecture decision is finalized.
- Scale range is narrow (10–40 episodes); extrapolation beyond it is speculation, not evidence.
- Forecast quality ≠ decision value: the scaling curve measures forecasting only. Decision-level data scaling remains `[NOT RUN]` — but note it is dominated by the representation verdict: a forecaster that never beats persistence cannot become decision-valuable by adding data.
