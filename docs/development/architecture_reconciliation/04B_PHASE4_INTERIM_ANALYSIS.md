# Phase 4 interim analysis — fresh-seed matched comparison (AEAN-ARQ-001)

Measurements at n=30/regime/arm on uncontaminated seeds 20-29 (8000-series)
per the frozen contract. G/H arms pending at time of writing.

## Survival table [MEASURED]

| arm | in_dist | tom | citizens | both | ms/decision |
|---|---|---|---|---|---|
| A rules | 0.80 | 0.80 | 0.87 | 0.93 | ~0 |
| B ridge-MPC | 0.90 | 0.90 | 0.90 | 0.90 | 1.3-2.8 |
| C ranker-depth1 | 0.83 | 0.93 | 0.87 | 0.87 | ~300 |
| D mean-rollout 6001 | 0.90 | 0.90 | 0.87 | 0.87 | 390-760 |
| E distributional 6001 | 0.90 | 0.90 | 0.87 | 0.87 | 480-670 |
| F selected 6003 | 0.90 | 0.90 | 0.93 | 0.90 | 440-960 |

## Verdicts against the frozen thresholds

1. **Distributional-vs-mean dominance DOES NOT REPRODUCE on fresh seeds**
   for unselected instance 6001: identical survival in all 4 regimes.
   The campaign's paired powered result was measured on campaign seeds;
   fresh measurement finds no survival benefit (returns differ: tom +1.37
   mean vs +4.42 distributional — return-distribution effects persist).
   Sampling machinery verified live (direct probe: sampled outputs
   differ per call, mean outputs identical, sampled != mean).
   The identical slow-regime numbers across C/D/E reflect behavioral
   convergence of the search in slow-feedback worlds, not a flag bug.
2. **Selected instance F vs rules**: +0.10/+0.10/+0.067 survival in
   three regimes, worst regime -0.033 (inside the -0.05 non-inferiority
   margin) — F passes the frozen superiority-over-rules bar, MARGINALLY,
   at noise-floor adjacency (n=30 noise +-0.05-0.09).
3. **The trivial-baseline gate decides against neural**: ridge-MPC
   (arm B) ties or beats F in 3/4 regimes at ~1/300th the inference cost
   (1.3-2.8ms vs 440-960ms per decision). No neural arm demonstrates
   superiority over the statistical baseline on fresh seeds.
   Per the frozen contract and directive: retain rules + statistical
   models as the operational default; neural remains experimental.
4. **Variance heads are uncalibrated** [MEASURED supplement]:
   predicted-variance vs realized-error correlation +0.11 (6001) and
   -0.03 (6003) on held-out transitions — the uncertainty signal carries
   essentially no information about actual error, explaining the
   campaign's null uncertainty-gating result and undermining arm H's
   premise before it completes.
5. **Resource conformance**: peak RSS 220.8 MB during a distributional
   depth-2 episode [MEASURED] — inside the 8GB policy with headroom;
   neural inference cost 300-960ms/decision vs rules ~0ms is the real
   resource differentiator.
6. Contract deviations recorded honestly: per-episode regret decomposition
   computable post-hoc from stored ep_rets; downside risk measured
   (table in data/phase4_*.json); RAM for training not re-measured
   (no retraining per contract — training-cost evidence is from campaign
   logs); between-seed variance captured per arm in stored artifacts.

## What this does to the campaign claims

The fresh-seed measurement DEMOTES the campaign's superiority claims:
selection-conditional superiority reproduced only marginally and only
against rules — not against the statistical baseline the directive
correctly required as a comparator. Instance variance, seed-batch
sensitivity and baseline strength together mean: no operational promotion
of any neural candidate is justified. This is exactly the class of
correction AEAN-ARQ-001 was commissioned to produce.
