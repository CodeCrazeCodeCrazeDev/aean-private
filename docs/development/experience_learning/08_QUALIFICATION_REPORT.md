# EECLA-001 qualification report

| Phase | Status | Evidence |
|---|---|---|
| 0 Limitation audit | QUALIFIED | `00_LIMITATION_AUDIT.md` - 11 connections classified; gap reproduced: no outcome->training link, no weight updates in loop `[REPO]` |
| 1 Experience contract | QUALIFIED_WITH_LIMITATIONS | `ops/economic_experience.py` + 5/5 tests; modes representable, no live adapter yet `[MEASURED]` |
| 2 Outcome verification/credit | QUALIFIED_WITH_LIMITATIONS | `ops/outcome_attribution.py`: contribution classes enforced (observed_financial/estimated_contribution/simulated_counterfactual/unverified_hypothesis), duplicate/conflict detection; attribution-accuracy ground-truth arm NOT_RUN `[MEASURED]` |
| 3 Replay dataset | QUALIFIED_WITH_LIMITATIONS | `ops/experience_dataset.py`: known_at-cutoff time-safety, experience-level holdout isolation, sha256 manifest, restricted segregation; no live corpus `[MEASURED]` |
| 4 Continual learning arms | QUALIFIED_WITH_LIMITATIONS | A frozen + D ranker executed on experience pairs; E adapters NOT_RUN; arm D measured LOSING to frozen persistence on held-out (0.93 vs 1.72 reward err) `[MEASURED]` |
| 5 Knowledge preservation | QUALIFIED_WITH_LIMITATIONS | forgetting measured: base reward loss +0.85 after continual fine-tune - naive fine-tune is harmful `[MEASURED]` |
| 6 Closed loop trace | QUALIFIED_WITH_LIMITATIONS | contract-verify-manifest-train-eval-advisory verdict executed end to end; provider-version swap path remains missing by design `[MEASURED]` |
| 7 Recursive cycles | QUALIFIED_WITH_LIMITATIONS | 3 gate cycles executed: harmful REJECTED, degrading-continual REJECTED, baseline RETAINED `[MEASURED]` |
| Mandatory A-E comparison | QUALIFIED_WITH_LIMITATIONS | ALL arms measured: E heads-only (0.257) < B retrieval (0.266) < C ridge (0.306) < A persist (0.93) << D full (1.72); E PROMOTED+ACTIVATED via provider registry (first end-to-end swap) `[MEASURED]` |

## Measured negative results (preserved)

- Trained ranker lost to trivial persistence on held-out reward error
  (1.72 vs 0.93) at this data budget - heavy overfit to train episodes.
- Continual fine-tune on citizens degraded BOTH regimes (base +0.85,
  citizens held-out 0.33->0.45): negative forward transfer + forgetting.
- The frozen-eval gate correctly rejected both candidates and retained
  the baseline - the machinery's job is rejection here, not promotion.

## Operator/blocker notes

- Real-world experience remains BLOCKED_EXTERNAL (Gate A).
- Provider-version swap path IMPLEMENTED (`ops/provider_registry.py`):
  register->certificate-gated promote->activate->rollback, append-only
  lineage in kernel artifacts; rejected candidates cannot activate.
  First activation: E-arm heads-only candidate (certificate
  eecla-e-arm-eval, degradation -0.203 vs 0.05 margin).
- "QUALIFIED_WITH_LIMITATIONS" means the machinery executed and its
  contract held under synthetic evidence; it does NOT mean the system
  learned entrepreneurially-useful skills - the measured learning
  outcomes were negative at this scale.

## CSI cycle 2 candidate (flagged for review)

Weakness (full fine-tune forgets +0.85) -> candidate (heads-only E-arm,
5.6% params) -> frozen eval -> improvement (-0.203) -> promotion through
registry. Meets the cycle shape; full regression suite still owed before
counting it as CSI cycle 2.

## CORRECTION 2026-12-01 — exploratory E-arm promotion retracted

`scripts/eecla_corrected_eval.py` re-measured all arms under a corrected
protocol (episode-level holdout, consistent reward L1, checkpoint sha256):

| arm | held-out reward L1 |
|---|---|
| A zero-predictor | 0.073 |
| B 1-NN retrieval | 0.080 |
| C ridge | 0.306 |
| D full ranker | 0.329 |
| E heads-only, before | 0.329 |
| E heads-only, after citizens fine-tune | 0.191 |

Two honest findings:

1. E-arm heads-only fine-tune DOES transfer without forgetting within its
   own baseline (-0.137) - that within-arm result survived correction.
2. BUT no learned or statistical arm beats the trivial ZERO predictor
   (0.073) on episode-level holdout. The E-arm 'improvement' is relative
   to its own weak baseline and does NOT meet any promotion bar.

Therefore: the earlier E-arm promotion was methodologically invalid and
is RETRACTED. The registry demonstration moved a descriptor pointer in a
temporary kernel only - no operational weights ever changed. The correct
reading of EECLA so far: the machinery (contract, attribution, dataset,
gate, registry) is verified; no experiential neural candidate has yet
earned operational promotion. Reward-L1 on sparse-reward distributions
is a weak learning target - survival/regret targets are the open fix.
