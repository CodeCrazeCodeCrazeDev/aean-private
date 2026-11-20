# AECS A/B/C first result — `aecs-abc-v2` protocol

[MEASURED] 2026-11-20, `eval/aecs_bench.py`, seed 7, 6 paired worlds ×
24 months, fixed-fee service env (`env/service_business.py`,
`per_sub_cost=120` delivery obligations). **Simulated environment — a
win here is a necessary condition for the design, not evidence about
real ventures.**

Decision rule under test (spec §3):
`a* = argmax_{a in A_safe} E[V|b] − λ·CVaR95(L) + β·VOI`, implemented in
`aean/aecs.py` (torch-free; estimators injected by the bench).

## Arms

- **A_rules** — statistical forecaster + deterministic greedy
  controller; no planning, no VoI, no risk term.
- **B_mpc** — parametric world model + 24-rollout MPC; argmax E[V]
  only (λ=β=0). Cannot price information: INVESTIGATE's E[V] is scored
  with `credit_info=False`.
- **C_aecs** — same rollouts scored by `aean.aecs.choose` with
  λ·CVaR95 + β·VOI. VoI = E_s[V*(posterior_s)] − V*(prior), estimated
  with 6 signal samples × 6 continuation rollouts.

## Results (λ=1.0, β=1.0)

| arm | mean terminal | insolvency | investigations | calib. err | info cost | regret vs oracle |
|---|---:|---:|---:|---:|---:|---:|
| A_rules | 44,595 | 0% | 1.00 | 0.07 | 50 | 293,508 |
| B_mpc | 89,625 | 0% | 0.83 | 1.75 | 42 | 248,478 |
| C_aecs | 142,393 | 50% | 2.17 | 0.95 | 108 | 195,710 |
| oracle (best fixed policy) | 338,103 | — | — | — | — | — |

λ=3.0 sensitivity (C only): terminal 154,643, insolvency 33%,
investigations 1.67 — higher risk aversion improved **both** value and
survival (it avoids bad acquisitions the 24-rollout CVaR tail misses).

## Findings

1. **C > B > A on terminal value** (+59% / +2× vs B / A). The spec's
   critical comparison — does active experimentation beat MPC without
   it — is positive in this environment.
2. **VoI works as designed**: C investigates ~2.6× more than B and its
   demand calibration is far better (0.95 vs 1.75 log-error). B barely
   probes and stays near its prior.
3. **All arms far below the fixed-policy oracle** — the environment
   still rewards aggressive acquisition; no arm matches `max_acquire`.
   MPC rollout count (24) and MODEL_* priors (cac_eff 0.008 vs true
   mean ~0.011) underestimate marketing ROI.
4. **C's insolvency rate is the wart**: 50% at λ=1, 33% at λ=3. CVaR95
   over 24 rollouts sees only the worst ~2 futures — tail risk is
   undersampled. More rollouts or a dedicated ruin penalty is the next
   lever.
5. **Negative result worth keeping**: an earlier protocol revision
   (`aecs-abc-v1`, flat fixed_cost, degenerate VoI estimator) showed C
   probing 22/24 months and earning *less* than doing nothing — the
   VoI term must be priced against decision-relevant value, not
   outcome spread.

## Honest limits

- Single environment, single seed set, 6 worlds — directional, not
  significant. Needs held-out worlds, more seeds, and a second
  environment type before any claim.
- MODEL_* priors are deliberately misspecified; a learned transition
  (the repo's world model) is the intended upgrade path.
- Terminal value includes `subs × fee` going-concern — favors
  subscriber-heavy strategies.
- No real money, no real customers: [SIMULATED] throughout.

## Next

- λ/β sensitivity grid + more worlds/seeds (CPU-cheap, ~4 min/run).
- Per-sub cost made acquisition risky; next environment variant:
  uncertain CAC (already stochastic) + competitive response.
- Wire `aean.aecs.choose` behind the kernel approval layer for the
  real `aean-beta` venture as a *recommendation* surface (Level 1,
  operator decides) — never autonomous execution.
