# Capability verdicts — review claims vs measured state (2026-12-01)

Each verdict below is the honest current state. "Not demonstrated" is a
*recorded* verdict, not an omission — the repo's evidence discipline
forbids claiming these without the listed measurements.

| Claim | Verdict | Evidence / gap |
|---|---|---|
| Autonomous reasoning | **NOT QUALIFIED** | No frozen eval protocol exists for reasoning on unseen problem families. C20 (rules+VoI operating policy) is IMPLEMENTED machinery — it is not autonomous reasoning. Missing: a preregistered reasoning task battery with baselines. `NOT_RUN`. |
| Autonomous hypothesis generation | **NOT QUALIFIED** | `ops/hypotheses.py` `propose()` exists and is used inside UCR cycles (mechanically exercised, 20/20), but no experiment measures hypothesis *quality/originality/falsifiability* on fresh families. Missing: discriminating-experiment quality eval. `NOT_RUN`. |
| Experience-to-policy learning | **L3 MEASURED (synthetic-local); L4/L5 NOT MEASURED** | OD suite (`audit/ucr_outcome_decision_results_v1.json` 4/4): confirmed attributed outcomes flip the next decision vs no-confirmation control — that IS experience→policy at L3. Missing: L4 improvement on fresh unseen task families, L5 improved learning process. `PARTIAL`. |
| Neural intelligence | **NO DEMONSTRATED GAIN — measured negative** | NBI_QUALIFICATION.md: WM forecast miss 0.33 vs persistence 0.083; puct_det reproduces ToM advantage (heads+search, not backbone); citizen value/policy NOT QUALIFIED; all routes classified, none promoted. `MEASURED negative`. |
| Economic forecasting superiority | **NOT DEMONSTRATED** | `data/forecast_calibration_v1.json`: persistence is the operating baseline; no AEAN forecaster beats statistical baselines on held-out data. Superiority vs *external* forecasters unmeasured. `NOT_RUN`. |
| Recursive self-improvement | **NOT DEMONSTRATED — 1/3 cycles** | CSI_QUALIFICATION.md: machinery verified end-to-end, one measured cycle (B1+B3 remediation). Gate requires 3 independently evaluated cycles + rollback + harmful-candidate rejection. `PARTIAL`. |
| Entrepreneurial competence | **NOT DEMONSTRATED** | C11 VALIDATED is *synthetic-scope* only; `real_world_evidence: none` on all 30 constitution rows. ECA is BLOCKED_EXTERNAL pending operator Gate A inputs. `BLOCKED`. |

## What would qualify each (measurable, in order)

1. Experience-to-policy L4: extend the OD harness to held-out *decision
   families* — learn on family A, test improvement on unseen family B.
   Locally measurable; CSI cycle candidate.
2. Autonomous hypothesis generation: frozen eval where generated
   hypotheses must contain falsifiers and discriminate between
   competing mechanisms — measured against ground-truth synthetic
   causal worlds (machinery exists in belief/causal_gate.py).
3. Autonomous reasoning: reuse the small-task battery pattern with
   held-out problem families; requires a preregistered task set.
4. Recursive self-improvement: two more CSI cycles (candidates already
   identified: citizen value estimation 0.876 gap; T2 demand-shift
   flatness).
5. Neural gain: re-open only if a candidate beats statistical baselines
   on held-out decision metrics (NBI exit protocol already defines this).
6. Forecasting superiority: held-out comparison vs external forecasters —
   requires real data feeds (operator-gated).
7. Entrepreneurial competence: one authorized mature pilot outcome —
   operator Gate A inputs (action class, participants, approvals,
   privacy review). Cannot be manufactured.
