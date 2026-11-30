# WMI — Economic World Model Intelligence

Source commit measured: `1f64f77` (devin/mdp-implementation-ucr).
Verdict: **PARTIALLY_QUALIFIED — synthetic-local**. All exit-gate
measurement requirements have synthetic-local evidence; two bottleneck-
isolation arms (A4 causal-effect oracle, A7 memory-retrieval oracle)
are `NOT_RUN`, and no real-world calibration exists (`BLOCKED` —
operator-dependent evidence).

## Exit-gate requirements → evidence

| Requirement | Status | Evidence |
|---|---|---|
| Qualified reference world model | **QUALIFIED-SCOPED** — statistical provider (persistence/ridge) is the operating reference; neural WM rejected | `data/forecast_calibration_v1.json`: persistence miss 0.083/Brier 0.166 vs neural miss 0.330 |
| Empirical calibration | **QUALIFIED** | same artifact: Brier, logNLL, cov50/cov90 across persist/ridge/neural/probe |
| Valid temporal splits | **QUALIFIED** | frozen train/test seeds in `scripts/small_task_battery.py`, calibration fixtures |
| Explicit causal identification boundaries | **QUALIFIED** | `belief/causal_gate.py`: observational/mechanistic/identified; `data/causal_gate_eval_v1.json` — confounded +0.047 vs truth +0.024 vs controlled +0.018 correctly classified |
| Matched decision-policy evaluation | **QUALIFIED** | bakeoff + `puct_det` arms across 4 regimes (`04_ORACLE_SUBSTITUTION_RESULTS.json`) |
| Protected-metric non-inferiority | **QUALIFIED-SCOPED** | survival measured per regime; neural WM non-inferior nowhere it matters — rejected |
| Bounded fallback | **QUALIFIED-SCOPED** | defer/detect machinery covers *marked* shifts; unmarked dynamics drift bounded by outcome-side control (direction doc scope note) |
| Documented rejected approaches | **QUALIFIED** | neural WM, probe, larger-capacity — all rejected with measured numbers |

## Implementation requirements → evidence

- Canonical economic state: structured 16-field obs, `[REPO]`.
- Uncertainty/missing representation: EWMA/ridge uncertainty + bins;
  partial — full known/estimated/unknown tri-state `[NOT_RUN]`.
- Action-conditioned prediction: T4 ridge RMSE 0.0186 vs zero-baseline
  0.0579, `[MEASURED]` small_task_battery.
- Horizon-specific forecast contracts: 1-step and horizon-20 measured;
  formal per-horizon contracts `[NOT_RUN]`.
- Regime/structural-break detection: measured — marked shifts detected,
  unmarked drift below |d|~1 (deployed-policy compensation removes the
  footprint); recorded honestly, `[MEASURED]`.
- Participant/competitor representation: citizens + ToM competitors in
  `env/`; citizen-regime *value estimation* is the largest measured
  defect (oracle gap 0.876), `[MEASURED]`.
- Counterfactual planning: paired `do()` snapshot/restore ground truth
  in causal eval, `[MEASURED]`.
- Prediction→decision value: measured — det transitions reproduce the
  ToM advantage; decision improvement is head/search-side, `[MEASURED]`.
- Simpler methods preserved: persistence is the operating forecast
  baseline, `[REPO]`.

## Bottleneck-isolation arms (required experiment)

| Arm | Status |
|---|---|
| A0 baselines (rules, learned PUCT) | `[MEASURED]` — survival per regime recorded |
| A1 perception oracle | void in-sim — fully observed env `[REPO]` |
| A2 state representation | subsumed by head-level probes `[INFERRED]` |
| A3 forecast substitution | `[MEASURED]` — X1/E1 inside fixed PUCT |
| A4 causal-effect oracle | **`NOT_RUN`** — ground-truth `do()` effects exist but no substituted decision arm |
| A5 candidate generation | void in-sim — fixed action set `[REPO]` |
| A6+A9 selection/combined | `[MEASURED]` — env_oracle, gap 0.25 ToM / 0.876 citizens |
| A7 memory-retrieval oracle | **`NOT_RUN`** |
| A8 learning-update oracle | partially covered — `confirm_result` operator oracle drives OD suite 4/4 `[MEASURED]` |

## Findings that constrain further WMI work `[MEASURED]`

1. Forecasting is **not** the bottleneck — persistence already beats the
   neural WM; more forecast accuracy yields ~no decision gain (A3 flat).
2. The binding defect is **value/action estimation under citizen
   demand** (0.876 oracle gap) — a decision-side problem, remediated by
   WMI→CSI handoff, not more world model.
3. Causal identification machinery works correctly; observational
   estimates are correctly *not* promoted.

## Progression verdict

`HOLD_FOR_EVIDENCE` on the two unrun diagnostic arms and real-world
calibration; all synthetic-local exit-gate measurements satisfied.
Next permitted step: A4/A7 diagnostic arms (independent authorized
research) or CSI program (self-improvement cycles) — neither depends
on the blocked ECA external gate.
