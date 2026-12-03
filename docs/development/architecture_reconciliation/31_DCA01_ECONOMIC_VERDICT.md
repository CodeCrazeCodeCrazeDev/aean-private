> **CORRECTION [2026-12-04]** � the arm-F (corrected PUCT-8) numbers below are reclassified by 34_CONTRACT_VALIDATION_AND_PILOT_CONFOUND.md: the pilot harness executed best-eligible actions WITHOUT honoring deferral/escalation status. These are best-effort research numbers only, small-n, INADMISSIBLE as qualification evidence. Contract-compliant behavior at n_sims=8 is 100% fallback (structurally dominated). See addendum 32b_PROTOCOL_ADDENDUM_v1_1.md.

# DCA-01 economic qualification verdict [MEASURED 2026-12-04, pilot]

## Paired pilot comparison (4 episodes/regime, identical seeds/axes,
horizon 24 — pilot scale, noise caveats below)

| arm | inD surv/ret | sh surv/ret | latency/dec |
|---|---|---|---|
| A rules | 1.0 / 1.16 | 1.0 / 0.68 | ~0s |
| B ridge-MPC | 0.75 / 0.09 | 0.75 / -0.14 | 0.003s |
| D one-step exhaustive neural | 0.75 / 1.45 | 1.0 / 0.78 | 0.1-0.24s |
| E PUCT-8 HISTORICAL (defect control) | 0.75 / 1.47 | 0.75 / 0.60 | 0.3-0.4s |
| F PUCT-8 CORRECTED | 1.0 / 0.90 | 1.0 / 0.67 | 0.36s |

## Findings

1. The selection defect is economically costly, not cosmetic: seed 9502
   killed E (both regimes), B and D-inD — F survived it everywhere.
   Paired-structure evidence that coverage-aware selection repairs real
   decision damage.
2. F (corrected PUCT-8) is the FIRST neural planner configuration in
   the program to match rules survival in both regimes at any scale —
   and it is the configuration where the world model is measurably
   decision-relevant (0.833 divergence). The planner uses its model.
3. Rules remain the operating baseline: equal survival at ~0 cost and
   higher inD return. F does not beat rules anywhere — it matches at
   0.36s/decision. No promotion case exists.
4. D one-step: surprisingly competitive in shifted (1.0/0.78, cheaper
   than PUCT) but died in-distribution — not dominant.
5. Ridge underperformed at these seeds (n=4; inconsistent with its
   stronger Phase-4 showing at n=30 — noise caveat cuts both ways).

## Verdicts per Task 8 termination policy

- corrected low-budget planner: RETAINED AS RESEARCH CANDIDATE —
  valid decision behavior demonstrated at pilot scale
- neural planning NOT suspended — but also not promoted: confirmation
  requires noise floor + powered paired eval vs rules AND ridge
- continual neural learning: remains suspended per parent directive;
  the planner correction changes the substrate any future learning
  experiment must use, nothing more
- next gate: evaluation-noise measurement then powered confirmation
  (n justified by measured variance), oracle-restricted diagnostics,
  independent Codex review

## Honest caveats

n=4/cell pilot — directional, not confirmatory; survival granularity
0.25; axes/seeds shared but planner stochasticity uncontrolled in E/F
(sampled imagination ON in harness core but this comparison used the
deterministic persist_step path — fidelity note: the deployment-intent
configuration question remains open per audit doc 30).
