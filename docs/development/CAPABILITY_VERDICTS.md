# Capability verdicts â€” review claims vs measured state (2026-12-01)

Each verdict below is the honest current state. "Not demonstrated" is a
*recorded* verdict, not an omission â€” the repo's evidence discipline
forbids claiming these without the listed measurements.

| Claim | Verdict | Evidence / gap |
|---|---|---|
| Autonomous reasoning | **NOT QUALIFIED** | No frozen eval protocol exists for reasoning on unseen problem families. C20 (rules+VoI operating policy) is IMPLEMENTED machinery â€” it is not autonomous reasoning. Missing: a preregistered reasoning task battery with baselines. `NOT_RUN`. |
| Autonomous hypothesis generation | **QUALIFIED-SCOPED (bounded mechanism enumeration)** | NEW `data/hypothesis_generation_eval_v1.json` `[MEASURED]` 4/4 checks: generator emits the true mechanism (confounded_assignment), every hypothesis carries a falsifier + discriminating predicted observation, predictions differ across hypotheses, and the randomized arm resolves to the correct mechanism (truth +0.024 vs confounded +0.047 vs controlled +0.024). Scope limit: bounded mechanism-space enumeration over a known phenomenon — NOT free-form creative hypothesizing on unseen families. |
| Experience-to-policy learning | **L3 MEASURED (synthetic-local); L4/L5 NOT MEASURED** | OD suite (`audit/ucr_outcome_decision_results_v1.json` 4/4): confirmed attributed outcomes flip the next decision vs no-confirmation control â€” that IS experienceâ†’policy at L3. Missing: L4 improvement on fresh unseen task families, L5 improved learning process. `PARTIAL`. |
| Neural intelligence | **NO DEMONSTRATED GAIN â€” measured negative** | NBI_QUALIFICATION.md: WM forecast miss 0.33 vs persistence 0.083; puct_det reproduces ToM advantage (heads+search, not backbone); citizen value/policy NOT QUALIFIED; all routes classified, none promoted. `MEASURED negative`. |
| Economic forecasting superiority | **NOT DEMONSTRATED** | `data/forecast_calibration_v1.json`: persistence is the operating baseline; no AEAN forecaster beats statistical baselines on held-out data. Superiority vs *external* forecasters unmeasured. `NOT_RUN`. |
| Recursive self-improvement | **NOT DEMONSTRATED â€” 1/3 cycles** | CSI_QUALIFICATION.md: machinery verified end-to-end, one measured cycle (B1+B3 remediation). Gate requires 3 independently evaluated cycles + rollback + harmful-candidate rejection. `PARTIAL`. |
| Entrepreneurial competence | **NOT DEMONSTRATED** | C11 VALIDATED is *synthetic-scope* only; `real_world_evidence: none` on all 30 constitution rows. ECA is BLOCKED_EXTERNAL pending operator Gate A inputs. `BLOCKED`. |

## What would qualify each (measurable, in order)

1. Experience-to-policy L4: extend the OD harness to held-out *decision
   families* â€” learn on family A, test improvement on unseen family B.
   Locally measurable; CSI cycle candidate.
2. Autonomous hypothesis generation: frozen eval where generated
   hypotheses must contain falsifiers and discriminate between
   competing mechanisms â€” measured against ground-truth synthetic
   causal worlds (machinery exists in belief/causal_gate.py).
3. Autonomous reasoning: reuse the small-task battery pattern with
   held-out problem families; requires a preregistered task set.
4. Recursive self-improvement: two more CSI cycles (candidates already
   identified: citizen value estimation 0.876 gap; T2 demand-shift
   flatness).
5. Neural gain: re-open only if a candidate beats statistical baselines
   on held-out decision metrics (NBI exit protocol already defines this).
6. Forecasting superiority: held-out comparison vs external forecasters â€”
   requires real data feeds (operator-gated).
7. Entrepreneurial competence: one authorized mature pilot outcome â€”
   operator Gate A inputs (action class, participants, approvals,
   privacy review). Cannot be manufactured.

## Update 2026-12-01 — preregistered verdicts now measured fact

`docs/development/neural_promotion/01_EVAL_CERTIFICATE.json` `[MEASURED]`:

- **puct (Kimi-WM search)**: won no regime; died in ToM and both. REJECT.
- **puct_gru**: won shifted_tom 0.75 vs rules 0.25 (+0.50, clearing the
  +0.10 preregistered bar — the ToM advantage is REAL under preregistration)
  but collapsed under citizens 0.0 vs 0.25, violating the protected margin.
  REJECT.
- **EX-05 residual**: normalized residual MLP loses to persistence
  (0.236 vs 0.177 episode-level holdout). Negative.

Neural intelligence standing is no longer 'untested hypothesis' —
it is measured fact: neural providers show a real but NARROW advantage
(ToM competitor regimes) paired with catastrophic citizen-regime
fragility; no neural candidate has earned promotion under any
preregistered protocol. Four independent negative/narrow measurements:
NBI scaling, corrected A-E, citizen-conditional diagnostic, EX-05 +
preregistered bakeoff. Statistical baselines remain the operating
intelligence. 'Continual neural learning' remains UNPROVEN — now as a
measured verdict, not an open question.

## Update 2026-12-01b — first promote_scoped (provisional)

`02_MIXED_EVAL_CERTIFICATE.json` `[MEASURED]`: mixed-dynamics training
repaired the citizen collapse while preserving the ToM win ->
puct_gru-mixed earns promote_scoped (ToM regimes only) under the frozen
protocol. First neural candidate to beat the rules baseline on paired
decision quality with protected regimes intact. PROVISIONAL: underpowered
(2x2) and in-distribution regressed to 0.0 — confirmation run at higher
power required before the promotion is firm. Continual neural learning
proper (experience-driven weight updates) still has zero qualified
positive cycles — this result is about training distribution, not
continual learning.

## Update 2026-12-01c — provisional promotion REFUTED at higher power

`03_MIXED_CONFIRM_CERTIFICATE.json` `[MEASURED]` (4ep x 3 seeds): ToM
margin shrank to +0.09 (below bar), citizens collapsed again (0.08 vs
0.5). The 2x2 promote_scoped was a small-sample artifact — RETRACTED.
`continual_decision_eval_v1` `[MEASURED]`: heads-only continual update
DEGRADED citizens survival (1.0 -> 0.5, adaptation_gain -0.5);
positive_continual_learning=false. Standing verdict: NO neural provider
has beaten rules robustly at adequate power; no positive continual
neural learning cycle exists. Small-sample positive results in this
program have consistently failed to replicate at higher power — the
preregistration+confirmation machinery is the correct scientific
instrument and it keeps returning negative.

## Update 2026-12-01d — first positive scoped neural decision value [MEASURED]

`hybrid_routing_eval_h24_v2` (h24, 2 seeds x 4ep, paired): regime-routed
hybrid (neural only when adaptive ToM rivals present, rules otherwise)
STRICTLY beats rules in ToM (1.0 vs 0.88), MATCHES in citizens (0.88,
collapse routed around) and in-dist (tie). Only failure: combined
regime (0.25 vs 0.75) where neural engages and still loses. Key
implementation finding: env always builds heuristic rivals — routing
must key on RecursiveCompetitor TYPE, not presence. World-model
decision value: POSITIVE-IN-SCOPE for the first time at discriminative
power. Continual learning proper still negative; combined-regime neural
engagement is the next diagnosed weakness.
