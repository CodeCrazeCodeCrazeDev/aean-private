# IBR-1 remediation results — B1+B3 decision-time evidence channel

Evidence label: `[MEASURED synthetic-local]` throughout. This document
reports machinery behavior inside the qualified control plane. It is not
evidence of real-world economic judgment, customer competence, or
venture outcomes. No external action occurred; no default policy
changed; no candidate was promoted.

## 1. What was implemented

The frozen design in `09_REMEDIATION_EXPERIMENT.md` — unchanged — called
for one advisory estimation channel inside the qualified control plane:
when `AgentLoop.score_action` evaluates a candidate naming a metric,
validated outcome history for that metric is read at decision time and
the declared benefit is discounted when that history contradicts it.

Implementation, exactly as scoped:

- `ops/agent_loop.py` — `evidence_adjustment(c)` public pure method +
  integration into `score_action`; optional constructor injection of
  `belief_source` and `evidence_mode`. No injected source → exactly zero
  adjustment → bit-identical baseline behavior.
- `ops/cognitive_runtime.py` — `_belief_source()` adapter wired into the
  evaluate stage. The adapter is plumbing only; provenance filtering is
  enforced inside the scoring plane, not the adapter.
- Adjustment formula (implementation choice the frozen design left open,
  documented here): over validated one-step deltas of the candidate's
  metric, `contradiction = max(0, 2*(neg_frac - 0.5))`;
  `adjustment = -contradiction * max(0, benefit_sum)`. Never positive;
  bounded by the declared benefit; zero when fewer than 3 validated
  observations exist.
- Validated bases are an inclusive list — `observed`,
  `reported_by_source`, `operator_input` — so simulated, inferred,
  counterfactual, proxy, missing and any unknown future basis fail
  closed. (`operator_input` cannot currently appear in the numeric
  stream; it is retained for forward-compatibility.)

## 2. The frozen confirmation caught a real defect

The first confirmation run failed 4/13 scenarios. One failure was the
frozen design working exactly as intended:

- **EAC12 discriminant failure**: the per-metric arm applied a full
  contradiction discount to a candidate whose metric had no validated
  history. Root cause: `metric_stream` extracts every numeric field
  regardless of its filter parameter (the parameter controls strictness,
  not selection), and neither adapter filtered observations by field.
  Candidates were being penalized for declines in metrics they never
  claimed. Fixed in both adapters; the discriminant scenario now
  separates the arms exactly as designed.

Two failures were arithmetic errors in pre-commit scenario design
(delta-count miscounts in EAC03/EAC05 series — a 5-point series has 4
deltas, not 5), corrected before the manifest was committed or
qualified. One was a missing required argument in the outcomes seeder.
None of the corrections weakened any pass predicate.

## 3. Frozen pass conditions — final evidence

| # | Condition | Result | Evidence |
|---|---|---|---|
| 1 | corrected outranks original on history-dependent cases by the designed margin | PASS — margins 0.55 / 0.55 / 0.15 / 0.55 vs designed minimums 0.5 / 0.5 / 0.1 / 0.5 | `audit/ucr_evidence_adjustment_results_v1.json` EAC01–04 |
| 2 | zero regression on the existing 20-scenario qualification suite | PASS — 20/20, `qualified: true`, with the channel wired into the runtime | `audit/ucr_lifecycle_qualification_results_v1.json` regenerated post-change |
| 3 | zero simulated/inferred leakage | PASS — EAC08/09 zero adjustment under uniform simulated/inferred decline; EAC10 proves simulated records cannot inflate the validated count; 24/24 unit negative tests | results artifact + `tests/test_evidence_adjustment.py` |
| 4 | retention: reversion test | PASS — control scenarios bit-identical across arms; unit test proves removing the channel restores exact baseline scores | EAC06/07/11/13 `control_equal`; `test_reversion_removing_channel_restores_bit_identical_scores` |

## 4. Frozen three-arm comparison — measured

| Scenario class | original | corrected (per-metric) | simpler alternative (pooled) |
|---|---|---|---|
| full contradiction | promotes overclaimer | demotes to honest, margin ≥ 0.15 | degenerates to `wait`/`abstain` |
| partial contradiction (3/5) | overclaimer +0.45 margin | same ranking, margin shrunk by exactly −0.2 (proportional, no cliff) | same as original |
| supportive/flat/insufficient history | baseline | bit-identical to baseline | bit-identical |
| decline in unclaimed metric | overclaimer | overclaimer (correct) | penalizes even metric-free candidates — `wait` wins |
| no metric field | baseline | bit-identical | penalizes metric-free candidates |

The cheaper pooled statistic is measured-worse in both directions: it
penalizes blameless candidates (EAC12/13) and collapses to degenerate
inaction exactly when a decision matters (EAC01–04). The per-metric
corrected candidate is the only arm that is never worse than baseline
and strictly better on contradicted claims.

## 5. Scope, limits, and non-claims

- The estimator is magnitude-blind and noise-sensitive at small n: a
  balanced oscillation yields exactly zero adjustment (EAC11), but an
  unbalanced small-sample fluctuation can yield a small spurious
  discount. The error is bounded by the declared benefit, is never
  positive, and errs in the conservative direction (under-action).
  Refinement is a measured follow-up, not a v1 addition.
- Staleness is not yet weighted; flat-but-stagnant metrics produce no
  contradiction signal (only active decline is detected).
- Candidates can omit the `metric` field and evade discounting — but
  evasion yields baseline behavior, never an inflated score, so the
  channel can only help relative to baseline.
- `operator_input` stream entries cannot currently arise; the basis is
  forward-compatible inert.
- The channel is advisory ranking inside the qualified control plane.
  It authorizes nothing, executes nothing, and changes no default
  policy. Deployment remains subject to the independent release
  process; UCR re-qualification evidence is the regenerated 20-scenario
  certificate above.

## 6. Fresh-case confirmation and disjointness

All 13 confirmation scenarios are structurally disjoint from the 20
ucr-1 qualification scenarios: they carry `role` labels, explicit
`metric` fields, and pre-seeded workspace history — none of which exist
in the ucr-1 family. The scenario family is frozen as
`audit/ucr_evidence_adjustment_scenarios_v1.json` with embedded
parameters, designed margins, and the contradiction measure pinned in
`designed_margins`.

## 7. Verdict

`[MEASURED synthetic-local]` The smallest sufficient correction is
implemented and confirmed against its frozen protocol: validated outcome
history now reaches operator-facing candidate ranking, with provenance
enforced in the scoring plane, exactly zero regression on the qualified
lifecycle suite, and measured superiority over both the original
baseline and the simpler alternative on history-dependent cases. What
remains unproven is everything real: no validated real-venture outcome
history exists, so the channel has never adjusted a real decision. That
evidence can only accrue through the operator-controlled venture path —
ECA gates unchanged.
