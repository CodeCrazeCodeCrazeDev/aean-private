# IBR-1 — executive findings

Investigation: fundamental intelligence bottleneck discovery. Evidence labels throughout. Artifacts 01–10 in this directory. Nothing here bypasses UCR/AST/ECA gates; no external action was taken; no candidate was promoted.

## Answers to the mandated questions

### 1. What currently prevents AEAN from making better economic decisions?

Three causes, in causal order `[REPO]`+`[MEASURED]`:

1. **Integration zero-multiplier**: no estimation machinery reaches any operator-facing decision. Utility values arrive declared on input candidates from outside the system; evidence, hypotheses, forecasts, beliefs, and retrieval are written but never read at decision time. Every cognitive improvement measured anywhere in the system is currently multiplied by zero.
2. **Citizen-regime value-estimation collapse**: where decisions ARE measurable (synthetic plane), learned value estimation collapses under endogenous citizen demand — 0.00–0.062 survival vs 0.375 for trivial rules, with 0.938 achievable. This is the largest measured decision defect and it is in the evaluation layer, not forecasting, capacity, or data.
3. **No decision-time experience use**: outcomes never inform later decisions; learning is write-only. The system cannot improve from experience because nothing at decision time reads experience.

### 2. Which component improvement would yield the greatest measured benefit?

**Wiring validated estimation and outcome history into the qualified decision path** (B1+B3) — because its effect is multiplicative across everything else. In the synthetic plane alone, the largest single-component measured benefit would be correcting citizen-regime value estimation (oracle gap 0.876), but that benefit is unrealizable in production until integration exists. Sequencing is not optional: integration first, estimation second.

### 3. Does AEAN need more data, better representations, better reasoning, better learning, better neural models, or better integration?

Measured decomposition:

| Candidate | Verdict | Evidence |
|---|---|---|
| more data | **No** — helps neural forecaster but cannot close the gap at any feasible scale | X6 learning curve `[MEASURED]` |
| better neural models | **No** — 105k ties 2.15M; capacity falsified as bottleneck | E3 `[MEASURED]` |
| better representations | partially — trivial structured representations already beat neural for passive forecasting; adopt them | baseline contract + X6 `[MEASURED]` |
| better reasoning | wrong frame — the deficit is not reasoning quality but the absence of any reasoning output in the decision path | structural `[REPO]` |
| better learning | yes in one precise sense: decision-time experience use does not exist | structural `[REPO]` |
| **better integration** | **yes — the primary need** | structural + multiplicative logic |

### 4. What is the achievable performance ceiling in the controlled evaluation?

`env_oracle` survival 0.938–1.000 across all four regimes `[MEASURED]` — with the caveat (handoff §weakest-links) that the oracle is not causally constructible, so the true causal-policy ceiling is lower and unknown. Measured current best: rules+VoI at 0.31–0.50 depending on regime; best learned (ToM only) 0.75. **Uncaptured headroom exists in every regime and is largest exactly where the economy is most realistic (citizen demand).**

### 5. What is the smallest economically justified architectural correction?

One advisory estimation channel in the qualified control plane: decision-time reads of validated outcome history (belief summaries that are already computed) supplementing declared utilities, with provenance exclusion of simulated evidence, through the existing kernel authority boundary. Frozen design in `09_REMEDIATION_EXPERIMENT.md`. Every piece already exists; the correction is a read-path, not a capability.

### 6. Did the correction improve fresh held-out outcomes without unacceptable regressions?

**MEASURED (post-investigation)** — the frozen 09 design was implemented as the B1+B3 work package and passed its frozen confirmation family: `11_B1B3_REMEDIATION_RESULTS.md`, EAC suite 13/13, UCR regression 20/20, negative/provenance tests 24/24. The advisory channel improves ranking on history-dependent contradictions with zero regression and fail-closed provenance. It remains advisory — no authority change. The follow-on specified items (calibration, causal gate, small-task battery, det-transition oracle arms) are built and measured in `12_POST_REMEDIATION_MEASUREMENT.md`; notably the `puct_det` arms replicate neural PUCT's exact profile, confirming the transition model is not where the value lives. Separately, the canonical verdict still stands: no learned policy beat rules+VoI on aggregate `[MEASURED]`.

### 7. What uncertainty remains?

- X6 scaling curve is single-seed per scale point (3-seed confirmation needed before final architecture decisions).
- The causal-policy ceiling below the oracle is unknown — how much of the 0.876 citizen gap is achievable by any causal policy is unmeasured.
- The root mechanism of the citizen-regime value collapse is localized to the heads/estimation layer but not yet diagnosed within it.
- Whether corrected integration produces real decision improvement is untested by construction.
- Real-world transfer of every synthetic measurement is unknown and unclaimed.

### 8. Which next research direction is justified?

In dependency order:

1. **B1+B3 wiring work package** (the frozen 09 design) — highest multiplicative value, moderate cost, uses only existing components.
2. **Citizen-regime value-estimation diagnosis** — why heads misestimate under endogenous demand; the VoI probe's citizens-safety is the existing clue. Largest single synthetic oracle gap.
3. **3-seed X6 confirmation + causal-ceiling bound** — cheap statistical tightening.
4. Explicitly not justified: larger models, more data collection for its own sake, passive-environment forecasting improvements, new foundation-model architectures — all measured non-bottlenecks.

## Program status effects

This investigation changes no qualification status. UCR remains QUALIFIED synthetic-local; AST QUALIFIED-SCOPED; ECA BLOCKED_EXTERNAL. It adds a research-evidence layer that did not exist: the first causal decomposition of why AEAN's measured intelligence is limited, with the neural-backbone assumption explicitly tested and falsified as primary.
