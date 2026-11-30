# IBR-1 Phase 6 — decision-relevant world-model diagnosis

Evidence: `[MEASURED]` forecast-isolation and bakeoff data from the repository's own measurement artifacts · `[REPO]` verifier contracts · `[NOT RUN]` where marked.

## 1. Forecast quality, isolated from control (measured)

Identical held-out observation histories, all methods (`scripts/forecast_baselines.py`, contract `econ-wm-baseline-v1`):

| Method | 1-step mean bin miss (19 fields) | Note |
|---|---|---|
| persistence | **0.08–0.14** | trivial reference |
| ridge (closed form) | 0.10–0.20 | cheap statistical |
| **neural world model** | **0.30–0.49** | the candidate under test |
| probe (ridge on neural hidden state) | between ridge and neural | representation contains more structure than the head uses |

`[MEASURED]` — the neural world model is a **worse forecaster than doing nothing** (persistence) on aggregate. It wins exactly 1 of 19 fields (emergent churn under citizens). It misses the deterministic `month` counter >90% of the time — a field with zero irreducible uncertainty, proving the failure is architectural/optimization, not noise.

Verifier verdict pinned in `docs/80_ECON_WM_BASELINE_V1.md` [REPO]: `structured_state_selected: true`, `neural_wm_justified: false`.

## 2. Multi-step, calibration, coverage, proper scores

| Metric | Status |
|---|---|
| multi-step forecast error | `[NOT RUN]` as a formal battery; indirectly bounded by search-depth results (deep rollouts unreliable — owner rules record near-zero/negative deeper action rankings) |
| proper probabilistic scores | `[NOT RUN]` — listed in honest gaps of the baseline contract |
| prediction-interval coverage | `[NOT RUN]` — uncertainty head exists but is regime-lagging (E2: 1–4 steps late) `[MEASURED]` |
| distribution-shift adaptation | `[MEASURED]` — E2/shift battery: uncertainty head too slow to gate on; observable field-presence is a zero-cost perfect detector for the citizen regime |

## 3. The decisive question: do better forecasts improve decisions?

This is where the diagnosis inverts the naive reading. Forecast quality and decision value **decouple by regime** `[MEASURED]` (E1, 4 seeds × 4 paired tables):

| Regime | transition substitution effect on survival | interpretation |
|---|---|---|
| in-distribution | neural 0.50 ≈ rules 0.50; persist/ridge 0.375 — neural slightly better but none beat rules | forecasting barely binding |
| shifted_tom (adaptive competitors) | neural 0.75 > ridge 0.625 > persist 0.50 — **+0.25 for neural over trivial** | forecasting binding exactly where opponents respond to you |
| shifted_citizens | ALL transitions collapse to 0.00–0.062 while rules hold 0.375 | forecasting irrelevant — the failure is elsewhere (heads/selection layer) |
| shifted_both | same collapse | same |

**Diagnosis:** the world model's value is not passive-environment prediction — persistence already does that nearly perfectly in this env. Its value is modeling **agent-response dynamics** (competitors reacting to price/positioning), the one place where the future depends on what other agents will do, which persistence cannot represent. Under citizen demand the binding constraint moves to the action-evaluation layer: even perfect transitions would not rescue a policy whose value estimates are wrong, consistent with the oracle analysis (env_oracle 0.938 vs ≤0.375 for every non-oracle policy).

## 4. Verdicts

- **V1.** As a forecaster, the neural WM fails the replacement test against trivial baselines `[MEASURED]`. Retaining it as a *forecasting* component is unjustified.
- **V2.** As a **transition model for search under adaptive competition**, the same network earns +0.25 survival `[MEASURED]`. The component's value is regime-conditional and lives in agent-response modeling, not state prediction.
- **V3.** Improved passive forecasting would NOT improve decisions in most regimes — the binding constraints are elsewhere (selection/estimation layer; integration; citizen-regime value estimation). H6 is therefore *real but mostly non-binding* — a confirmed instance of the investigation's core warning against assuming the neural backbone is the primary bottleneck.
- **V4.** The E3 result compounds this: a 105k GRU over a **deterministic** persist transition ties the full neural WM under ToM. The agent-response structure can apparently be captured in the heads/readout rather than the transition — the cheapest sufficient architecture is smaller than the one that exists.
- **V5.** Reject-complexity rule applied: persistence/ridge transition + small ranker heads is the justified configuration per current evidence; the full neural transition is justified **only** for the ToM regime, pending a regime-aware selection mechanism. `[MEASURED]`-based, consistent with the owner direction decision rules.

## 5. What remains unmeasured

- Proper scores, interval coverage, multi-step error — formal battery `[NOT RUN]`; blocked on nothing but experiment time; low decision-relevance given V3.
- Economic usefulness of forecasts in operator-facing decisions — structurally unmeasurable today because plane-1 decisions never consume forecasts (H11, confirmed `[REPO]`).
