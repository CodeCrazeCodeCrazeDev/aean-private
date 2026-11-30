# IBR-1 Phase 7 — bottleneck ranking

Ranking basis: paired decision-regret evidence where it exists, structural dependency analysis where measurement is impossible-in-principle. Confidence intervals are seed-level where data permits. Isolated effects are **not** assumed additive. Nothing here is ranked quantitatively without measurement — ordering within tiers uses measured effect sizes only.

## Tier 1 — confirmed causal bottlenecks (measured or structurally proven)

### B1. Broken cognitive integration (H11) — the dominant bottleneck

- **Evidence**: structural `[REPO]` — plane-1 selection consumes none of the system's estimation machinery; plane-2 machinery never reaches an operator-facing decision. Learning channels are write-only. Confirmed at zero experiment cost (01_BASELINE_RUNTIME §1–2).
- **Effect size**: total for real decisions. Every measured cognitive capability (the ToM edge, VoI safety, rules robustness) has **zero** influence on any operator-facing decision today. The maximum possible value of all other improvements is currently multiplied by zero.
- **Implementation cost**: moderate — the components exist; the work is wiring estimation into candidate generation/scoring inside the qualified control plane, not building new capability.
- **Safety implications**: POSITIVE-direction — integration must route through the kernel authority boundary and evidence gates, preserving the qualified control properties. Integration done wrong would bypass the safety plane; done right it strengthens it by replacing declared [EST] utilities with computed, evidenced ones.
- **Dependency**: nothing upstream required. Everything cognitive is downstream of this.

### B2. Citizen-regime value-estimation collapse (the heads layer, H9)

- **Evidence**: `[MEASURED]` — every learned policy collapses to 0.00–0.062 survival under citizen demand while rules hold 0.375 and oracle shows 0.938 is achievable. Transition-invariant (E1), capacity-invariant (E3). Paired oracle gap for best learned policy: **0.876** — nearly the entire outcome space uncaptured.
- **Effect size**: the largest measured decision-regret deficit in any regime.
- **Confidence**: seed-level SE ~0.06–0.16; the collapse margin (learned 0.062 vs rules 0.375) exceeds intervals comfortably.
- **Implementation cost**: unknown — requires diagnosing why value/reward heads misestimate under endogenous demand. VoI probe is citizens-safe (E4) and is the existing clue.
- **Dependency**: independent of B1 in the synthetic plane; worthless in production until B1 is fixed.

### B3. Absent decision-time experience use (H12)

- **Evidence**: structural `[REPO]` — no channel exists by which outcomes affect later decisions at decision time (05_EXPERIENCE_LEARNING). The one exception (domain uncertainty penalty) is a scalar per domain.
- **Effect size**: unmeasurable directly (channel absent) — but bounded below by zero and above by the oracle gap; the write-only learning infrastructure is substantial sunk complexity with zero return.
- **Implementation cost**: low-moderate — connect existing belief/evidence records to decision-time scoring; no new measurement capability needed.
- **Safety**: requires care — experience feedback must preserve provenance (never train on simulated outcomes as if real).

## Tier 2 — real but non-binding or regime-conditional

### B4. Forecasting representation mismatch (H6, partial)

- `[MEASURED]` neural WM is a worse forecaster than persistence (0.30–0.49 vs 0.08–0.14 baseline contract; 0.393 vs 0.118 at scale-40 in X6) yet earns +0.25 survival under ToM. Verdict: use trivial representations for passive forecasting; reserve learned computation for agent-response structure. Non-binding in 3/4 regimes.

### B5. Uncertainty-head latency (H10, partial)

- `[MEASURED]` head lags 1–4 steps; but the zero-cost observable field-presence detector exists and solves detection. Non-binding once the correct detector is wired — residual work is integration (B1), not capability.

## Tier 3 — falsified in scope (do not invest)

| Hypothesis | Verdict | Evidence |
|---|---|---|
| H4 neural capacity | falsified — 105k ties 2.15M | E3 `[MEASURED]` |
| H14 resource constraints (for decision quality) | falsified — smaller+faster ties larger | E3 `[MEASURED]` |
| H1 observations | void/falsified in-sim | env fully observed `[REPO]` |

## Tier 4 — untested, honestly open

- **H5 data scaling**: measured for forecasting (06) — data helps neural but cannot close the representation gap. Decision-level scaling `[NOT RUN]`, dominated by the representation verdict.
- **H7 causal estimation**: no component exists; untested. Lower priority — selection-layer defects explain more variance.
- **H13 skill transfer**: no component exists; untested.
- **H15 evaluation validity**: partially evidenced sound — paired design, seed intervals, negative controls exist; formal power audit `[NOT RUN]`. The infrastructure detected the collapse and the ToM edge at measured effect sizes, which is itself evidence of sensitivity.

## Interactions and dependencies

1. **B1 gates the value of everything**: no plane-2 improvement has any production effect until integration exists. This is why the remediation sequencing (09) puts integration first — not because it is the most interesting deficit, but because it multiplies all others.
2. **B2 dominates the measured synthetic regret** but its value is unrealizable until B1 is fixed.
3. **Fixing B4 alone in citizens yields nothing** (collapse is transition-invariant) — proven interaction, not speculation.
4. B3 compounds B1: even if integration existed, decisions could not improve over time without decision-time experience reads.

## Estimated cost/impact matrix

| Bottleneck | measured impact | implementation cost | sequence |
|---|---|---|---|
| B1 integration | total (multiplicative) | moderate | first |
| B3 experience use | unmeasured, bounded large | low-moderate | first-with-B1 (same wiring) |
| B2 citizen value estimation | 0.876 oracle gap | unknown, research-needed | second |
| B4 representation use | +0.25 in ToM only | low (adopt trivial+GRU config) | cheap immediate adoption |
