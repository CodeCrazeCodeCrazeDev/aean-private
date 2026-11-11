# 02 — Architectural hypotheses (AWI)

Status: draft, preregistered for the Phase-1 experiment. 2026-11-08.

Central question (mandate §2, §22):

> Does a shared computational core that learns to construct and revise
> world models provide a reproducible, decision-relevant, computationally
> justified advantage over simpler fixed-model approaches on genuinely
> unfamiliar environments?

## Hypothesis register

| ID | Statement (falsifiable form) | Test | Prior from repo evidence |
|---|---|---|---|
| H-STRUCT | When an environment gains a hidden mechanism with a conservation-law fingerprint (settlement delay), residual analysis on realized transitions identifies the correct mechanism class and parameter (lag d) | `awi-mech-v1` detector scan recovers d=3 under settle_delay=3, picks d=0 under settle_delay=0 | plausible — fingerprint is deterministic; NOT the same class as the unmarked spec shifts that defeated all stats in `shift-stat-v1` |
| H-COMPOSE | A constructor that refits/selects with the discovered structural variable beats a stale fixed model on cash prediction AND beats plain retraining without the variable | cash bin-miss + MAE: `constructed < stale`, `constructed ≤ retrain_plain`, oracle ≈ constructed | retraining alone may absorb most signal — this is the real comparison |
| H-DECIDE | The construction improves realized decisions, not just forecast error: paired survival/reward of a model-gated spend policy under the shifted env | gated-policy paired episodes: constructed ≥ stale on survival and reward | unknown; env gate already prevents suicide spends, so the channel is wasted months + trough deaths |
| H-FALSE | The constructor does not promote spurious structure in-distribution (false-discovery rate ≈ 0 on settle_delay=0 eval) | D=0 control cell: promotion rate | plausible — d=0 is a candidate in its own grammar and wins when true |
| H-TRANSFER | Detected mechanism transfers across spec variation (lag inferred on some episodes predicts on fresh spec draws) | detection on probe subset → eval on disjoint eval subset | unknown |
| H-OPS | Explicit BIND/…/RESTRUCTURE ops outperform implicit updates in a conventional net | NOT TESTED this phase | deferred; mandate permits rejection |
| H-NEURAL | A learned neural transition beats ridge+mechanism | reuses `forecast_baselines` priors | AGAINST: neural WM loses 18/19 fields 1-step `[MEASURED]` |
| H-ALLOC | Learned resource allocation beats deterministic | E6, later phase | deferred — deterministic first per mandate §8 |

## Non-hypotheses (explicitly not claimed)

- Verbal discovery: emitting the word "settlement" is not success;
  success requires the computational artifact (lag-d settled-revenue
  variable inside the transition) + measured improvement.
- Unique representation: lag-d settled revenue and a receivables stock
  are observation-equivalent parameterizations at horizon-1 granularity;
  we claim adequacy, not identifiability.
- General shift detection: this experiment says nothing about mechanisms
  lacking an accounting fingerprint (see `shift-stat-v1` negative result).

## Decision criteria for the whole experiment (precommitted)

- H-STRUCT accepted if detector picks the true lag on ≥3/4 of eval draws
  AND d=0 wins in the D=0 control.
- H-COMPOSE accepted if constructed cash miss ≤ stale − 5% absolute AND
  ≤ retrain_plain (paired, same eval transitions).
- H-DECIDE accepted if gated-policy survival or mean reward improves on
  paired eval episodes vs stale arm, with no regression vs oracle arm
  beyond CI overlap.
- Verdict SUPPORTED only if H-STRUCT + H-COMPOSE + H-DECIDE all hold;
  partial support reported per-hypothesis otherwise; NOT SUPPORTED if
  retrain_plain matches constructed (simplest mechanism wins per §20.15).
