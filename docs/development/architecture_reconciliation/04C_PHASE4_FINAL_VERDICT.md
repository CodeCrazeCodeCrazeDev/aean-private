# Phase 4 — FINAL VERDICT, matched A-H comparison (AEAN-ARQ-001)

[MEASURED] 2026-12-03, frozen contract 04, fresh uncontaminated seeds
20-29 (8000-series), n=30/regime/arm, paired episodes, 4 parallel workers,
~5 machine-hours total. Raw data: data/phase4_{cheap,neural1,neural2,
neural3,supplement}.json.

## Final survival/return/cost table

| arm | in_dist | tom | citizens | both | mean surv | ms/decision |
|---|---|---|---|---|---|---|
| A rules | 0.80/1.59 | 0.80/0.67 | 0.87/0.39 | 0.93/0.45 | 0.850 | ~0 |
| B ridge-MPC | 0.90/1.01 | 0.90/0.78 | 0.90/0.46 | 0.90/0.47 | 0.900 | 1.3-2.8 |
| C ranker-d1 | 0.83/7.41 | 0.93/11.65 | 0.87/0.86 | 0.87/0.68 | 0.875 | ~300 |
| D mean-roll | 0.90/2.30 | 0.90/1.37 | 0.87/0.86 | 0.87/0.68 | 0.885 | 390-760 |
| E distrib | 0.90/2.35 | 0.90/4.42 | 0.87/0.86 | 0.87/0.68 | 0.885 | 480-670 |
| F selected | 0.90/2.98 | 0.90/1.00 | 0.93/0.65 | 0.90/0.43 | 0.908 | 440-960 |
| G ensemble | 0.90/19.65 | 0.90/1.72 | 0.77/0.71 | 0.87/0.64 | 0.858 | 1120-2400 |
| H abstain | 0.93/1.81 | 0.90/1.03 | 0.87/0.39 | 0.93/0.45 | 0.917 | 315-535 |

## Verdicts (frozen thresholds applied)

1. **Ensemble harm CONFIRMED on fresh seeds**: G worst citizens survival
   (0.77) and downside risk (0.23) of all arms at highest cost. Rejected.
2. **Distributional dominance DOES NOT REPRODUCE**: D vs E identical
   survival all regimes. Return-distribution effects exist (tom +4.42
   vs +1.37) but the frozen decision metric is survival-first. The
   campaign's central architectural claim is demoted to
   seed-batch-dependent, not reproducible as a population claim.
3. **No neural arm beats the trivial statistical baseline**: B ties or
   beats every neural arm in every regime aggregate comparison at
   1/300th the inference cost. F (best neural) exceeds B only in
   citizens (0.93 vs 0.90 — inside noise floor) while trailing nowhere
   significantly; the frozen +0.05-in-3-regimes bar is met by NOBODY
   over B.
4. **H abstain is the strongest aggregate (0.917) but mechanism-
   uncertain**: variance heads are uncalibrated (corr +0.11/-0.03),
   so the fallback trigger is essentially noise-driven; the benefit
   plausibly comes from mixing rules conservatism rather than measured
   uncertainty. Within noise in every regime. NOT promotable —
   recorded as a hypothesis for the calibration-repair research line.
5. **Operational disposition per contract**: retain rules + statistical
   models. Ridge-MPC is the strongest measured operational candidate
   (+0.10/+0.10 survival over rules in fast regimes, non-inferior
   elsewhere) — but its lower in-distribution return (1.01 vs 1.59)
   means the rules/ridge choice is a survival-vs-return tradeoff for
   the operator, not a dominance.
6. **Neural research verdict**: the K3Loop line demonstrates real but
   instance/seed-dependent decision capability; the honest population
   claim is parity-with-rules at high compute cost, not superiority.
   NO operational promotion. Checkpoints preserved; negative results
   in 09 register.

## Contract fidelity notes

- provenance verification: PROPOSED-vs-EXECUTED divergence confirmed
  latent in training pipeline (0/133 rules, 0/48 neural gated in
  surviving-episode probes; hazard concentrated in crisis states)
- seeded determinism: rules bit-identical across repeats; stochastic
  neural arms use fixed torch seed sequences per process (cross-process
  reproducibility verified structurally; float noise not separately
  quantified — recorded deviation)
- inference cost: measured per-arm in table; peak RSS 220.8MB
- training time: contract-specified from campaign logs (no retraining)
- calibration + prediction error: measured in supplement
STATUS: **QUALIFIED measurement program; NO_ADVANCE for all neural
candidates; statistical/rules baseline retained.**
