# DCA-01 Corrected Power Analysis — Measured Paired Statistics

**Status:** final diagnostic measurement, Task 2 of the Final DCA-01 Gate
**Supersedes:** the assumption-based power analysis in `35_TASK1_CONFIG_AND_POWER.md`
  (which assumed correlation 0.5; this document measures actual paired differences)
**Date:** 2026-12-05
**Evidence labels:** [MEASURED] reproducible in this workspace; [EST] estimate

## 1. What was measured

24 fresh paired episodes (seeds 40000+, never pilot-exposed; 12 in-distribution,
12 shifted), horizon 24, identical worlds across arms (environment randomness is a
dedicated `random.Random(seed)` stream per env instance — verified independent of
any planner-consumed RNG, so pairing is exact).

Arms per paired world:
- **rules** — the operating baseline
- **best-effort neural32** — corrected PUCT (n_sims=32, depth=2, eligibility-v1
  selection, deterministic edge semantics) with every best-eligible action
  executed *regardless of deferral status*. This is a diagnostic upper bound on
  neural contribution, NOT a contract-compliant policy.
- **ridge-1step** — a quick one-step ridge recreation. NOT the canonical
  Ridge-MPC baseline (no multi-step predictive control); its numbers are
  indicative only and are excluded from decision-relevant conclusions.

## 2. Episode-level paired results [MEASURED]

| Comparison | mean Δ return | paired SD | survival discordance |
|---|---|---|---|
| neural − rules (n=24) | **−0.468** | 1.089 | 5/24 |
| neural − rules, inD (n=12) | −0.297 | 1.154 | 2/12 |
| neural − rules, shifted (n=12) | −0.639 | 1.042 | 3/12 |

Reference-only (non-canonical ridge recreation): ridge − rules mean −1.114 — an
artifact of the simplified one-step recreation; no conclusion drawn.

Neural decision latency: mean 1.35 s/decision [MEASURED] vs rules ~0.001 s —
roughly three orders of magnitude cost for a negative mean effect.

## 3. Variance correction [MEASURED]

The earlier power analysis assumed paired correlation 0.5. Measured reality:

- unpaired rules episode-return environment SD: 3.55 (`data/dca01_variability.json`)
- **paired neural−rules difference SD: 1.089** — pairing is far more effective
  than assumed (effective variance reduction ≈ 91% vs unpaired)

Paired t-test sample requirements (α=0.05 two-sided, power 0.8) [EST]:

| detectable mean Δ | required n/arm |
|---|---|
| ±0.5 return | 38 |
| ±1.0 return | 10 |

So a confirmation powered for the frozen practical threshold IS affordable
within the previously declared budget (~38 paired episodes/regime/arm — cheaper
than the assumption-based estimate of 98, because pairing works better than
assumed).

## 4. Why confirmation is nevertheless unjustifiable

Power is no longer the binding constraint — the direction of the measured
effect is:

1. **The best-effort upper bound is negative.** Mean paired difference
   −0.468 (n=24, t ≈ −2.1 diagnostic, not a preregistered confirmatory test).
   Unrestricted neural execution degrades episodes rather than improving them.
   The compounding matters: single-decision counterfactuals (one neural action
   followed by rules continuation) averaged +0.25, but sustained neural control
   reverses the sign — neural decisions compound poorly.
2. **No selective mechanism exists.** The margin calibration (document 37)
   showed no confidence indicator predicts which neural decisions are good, so
   the contract-compliant system cannot cherry-pick a positive subset. Its
   behavior is rules plus rare unselective deviations whose unconditional
   episode-level effect is negative.
3. **Survival exposure is real.** 5/24 episodes changed survival outcome under
   best-effort neural vs rules — with negative mean return, this is downside
   exposure, not upside.
4. **Cost is three orders of magnitude** with negative measured benefit.

## 5. Disposition of the statistical questions

- "Is the effect precisely zero?" — not established; n=24 diagnostic does not
  exclude small positive or negative true effects. INCONCLUSIVE at that
  resolution, as previously reported.
- "Is there a credible superiority hypothesis worth a powered confirmation?" —
  **No.** The upper-bound measurement points negative, no selection mechanism
  exists, and the cost ratio is ~1000×. A powered confirmation of a hypothesis
  the diagnostic evidence actively contradicts is not a justified expenditure.
- This is NOT a claim of definitive statistical inferiority of the raw neural
  policy. It is the termination-gate determination that no credible incremental-
  value hypothesis survives to test.

## 6. Final-gate status

Termination gate (mission Task 4 / Task 9): **all conditions met.**
Neural planning remains **SUSPENDED**. Rules remain the operating baseline.
Continual neural learning remains suspended. No new architecture or research
campaign is launched. Confirmation campaign: not launched, not justified.

Raw data: `data/dca01_episode_power.json` (24 paired episodes, per-arm returns,
survival, latency, planner status distributions).
Reproduction: `PYTHONPATH=. python scripts/dca01_episode_power.py`
(CPU ~25 minutes, single process).
