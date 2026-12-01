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
| Mandatory A-E comparison | PARTIAL | A vs D measured (frozen baseline wins on held-out); B/C/E arms + full metric matrix NOT_RUN |

## Measured negative results (preserved)

- Trained ranker lost to trivial persistence on held-out reward error
  (1.72 vs 0.93) at this data budget - heavy overfit to train episodes.
- Continual fine-tune on citizens degraded BOTH regimes (base +0.85,
  citizens held-out 0.33->0.45): negative forward transfer + forgetting.
- The frozen-eval gate correctly rejected both candidates and retained
  the baseline - the machinery's job is rejection here, not promotion.

## Operator/blocker notes

- Real-world experience remains BLOCKED_EXTERNAL (Gate A).
- Provider-version swap path is the required next build before any
  experiential candidate can affect inference - deliberate isolation
  by design.
- "QUALIFIED_WITH_LIMITATIONS" means the machinery executed and its
  contract held under synthetic evidence; it does NOT mean the system
  learned entrepreneurially-useful skills - the measured learning
  outcomes were negative at this scale.
