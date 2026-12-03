# Task-1 versioned config + Task-5 variability/power [2026-12-04]

## Task 1 — COMPLETE (bb53cb4)
Mutable puct_plan.coverage_aware shim REMOVED (raises if set truthy).
PlannerConfig frozen dataclass: config_id, selection, budgets, escalation
params, edge semantics, min_coverage. PUCT_LEGACY_V0 (reproduction-only)
and PUCT_ELIGIBILITY_V1 named configs. config_id stamped into every
PlanResult receipt. Coverage-sufficiency: cov < min_coverage -> deferred
with explicit reason. decide_eligible plumbs config. Pilot script migrated
to explicit selection. Regression 13/13. Wrapper audit classification:
eval/baselines.py legacy arms (lines 117-266) are reproduction-path
historical baselines that unpack action_idx unconditionally BY DESIGN
(they exist to measure the defective/legacy behavior); the enforced
decision path for all confirmation arms is decide_eligible.

## Task 5 — variability measured [MEASURED] data/dca01_variability.json
Fresh seeds only (20000+/21000+; pilot seeds 9500-9503 excluded).
- Environment variability (rules, deterministic, 24 fresh worlds):
  sd(return) = 3.55 — large relative to plausible improvement sizes.
- Planner sampling variability (mc16 config, 3 worlds x 3 reps):
  ZERO within-world variance in every world — because ~90-100% of
  decisions fall back to deterministic rules (34_), the fallback-enabled
  system inherits rules determinism. Planner stochasticity only matters
  insofar as qualification rate rises.

## Power calculation [EST]
Paired design, sd_diff <= sqrt(2)*3.55 ~ 5.0 unpaired worst case;
with pairing correlation ~0.5, sd_diff ~ 3.5.
- detect delta=1.0 return at power 0.8, alpha 0.05: n ~ 16*(3.5/1.0)^2 ~ 196/arm worst-case unpaired; paired ~ 98/arm
- detect delta=2.0: paired ~ 25/arm
- survival non-inferiority margin 0.05 at base rate ~0.9: n > 300/arm (Farrington-Manning class) — survival NI is the binding constraint
CONFIRMATION BUDGET DECLARED: 60 paired episodes/regime/arm x 2 regimes,
5 arms, horizon 24 — powered for delta>=1.6 return; survival NI reported
as a bounded-confidence measurement, not a powered test (INCONCLUSIVE
if discordance CI crosses margin). Estimated CPU: n_sims=16 arm at
~0.3-0.9s/decision x 24 x 120 eps ~ 1-2h/arm neural; total campaign
~4-6 CPU-hours single-process.

## Honest status vs the directive
DONE: Task 1 full; Task 5 measurement+power; versioned config.
PENDING (gated): Task 4 Codex protocol review is EXTERNAL — package
ready (protocol v1 + addendum v1.1 + closure register + reproduction
tests). Task 6 confirmation is BLOCKED on that review and on budget
approval for the ~4-6 CPU-hour campaign; harness design is specified
above and must use decide_eligible contract arms exclusively.
NOT CLAIMED: any neural economic superiority; pilot arm-F remains
reclassified best-effort-only.
