# Phase 5 — Economic world-model qualification (AEAN-ARQ-001)

Status date: 2026-12-03. Consolidates [MEASURED] repo evidence; fresh
decision-value numbers arrive from the running Phase-4 A-H comparison.

## 1. Forecasting quality: neural vs trivial baselines [MEASURED]

One-step mean bin miss on identical held-out histories
(scripts/forecast_baselines.py):
- persistence 0.08-0.14 · ridge 0.10-0.20 · neural WM 0.30-0.49
- neural wins exactly 1/19 fields (emergent churn under citizens) and
  misses the deterministic month counter >90% of the time
VERDICT: as a state forecaster the neural model is strictly dominated by
persistence. It is NOT qualified as a forecasting component, and no
operational path uses it as one (Phase-3 §2).

## 2. Where the neural model DOES add decision value [MEASURED]

The world model's value is action-conditional imagination inside search,
not state prediction:
- campaign final: hard-routed distributional K3Loop + PUCT, selected
  instance: superior to rules in all 4 regimes at n=30 resolution
  (survival 0.89/0.89/1.00/0.933 vs rules 0.78/0.78/0.80/0.833)
- mechanism evidence: mean-rollout dominated everywhere by distributional
  (paired, powered); ensemble voting harmful; depth/sims scaling rejected
- Phase-4 fresh-seed A-H comparison re-measures all of this on
  uncontaminated seeds 8000-series — in progress at time of writing

## 3. Reliable forecast horizons [MEASURED]

- 1-step: trivial baselines reliable, neural unreliable (§1)
- multi-step neural rollouts: degrade fast; depth-3 search powered test
  was slightly WORSE than depth-2 in slow regimes — deeper imagination
  exploits model error (campaign verdict 2026-12-02)
- operational consequence: imagination depth frozen at 2; anything deeper
  is unjustified by evidence

## 4. Uncertainty quality [MEASURED]

- heteroscedastic variance heads: regime-aware (0.29 vs 0.85 in/out) but
  temporally lagging ~5 steps behind regime onset
- gating search on the uncertainty head changed nothing (measured)
- calibration infrastructure exists (belief/forecast_scoring.py: Brier,
  interval coverage) — full calibration curves for the variance head are
  measured in the Phase-4 contract where fresh; NOT yet measured:
  decision-time abstention value (arm H of the running comparison)

## 5. Causal-assumption register [REPO]

belief/causal_gate.py implements evidence-gated causal levels:
unidentified / observational_association / (higher levels require
temporal precedence + more). Rules are asymmetric: observational
evidence can never upgrade a claim. The ontology + hard constraints
validated exact in real dynamics (month advance, equity/team move only
on their actions) are the only structural causal claims wired into the
model — and the decomposition experiment found the constraint BUNDLE
degraded slow-regime survival, so they are granular flags, not defaults.
No counterfactual claim from simulation is treated as observed evidence
anywhere in the decision spine (verified Phase-2 gate predicates).

## 6. Distribution-shift failure characterization [MEASURED]

- pre-campaign closed-loop: neural collapsed under citizen-demand shift
  (0.06 vs rules 0.38) — the campaign diagnosed this as (a) training
  distribution lacking crisis/slow-regime dynamics and (b) instance
  variance, not architectural inadequacy
- post-campaign selected instance: no shift failure at n=30 in any
  tested regime — but this is SELECTION-conditional, not
  population-level: unselected instances span 0.11-0.78 citizens survival
- unmarked dynamics drift remains undetectable by every tested
  observable statistic (direction file, measured): outcome-side control
  (prediction-outcome pairing, reopen_on_outcome, periodic revalidation)
  is the standing mitigation

## 7. Decision value vs simpler alternatives — the running measurement

The Phase-4 frozen contract directly measures arms A (rules), B (ridge
MPC), C-H (neural variants) on identical fresh episodes with regret,
downside risk, between-seed variance, and inference cost. Until it
completes: the standing evidence supports rules+statistics as the
operational default with neural search as a measured experimental
superiority in synthetic regimes only.

STATUS: QUALIFIED_WITH_LIMITATIONS for the consolidation questions
(horizons, shift characterization, causal register documented); the
decision-value ordering awaits the Phase-4 completion — this document
will be updated with those numbers.
