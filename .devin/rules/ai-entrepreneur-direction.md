---
description: "AEAN: build an evidence-grounded AI entrepreneur, not just a simulator"
trigger: always_on
---

# AEAN — direction for Devin

This file is the owner's product and engineering brief. When asked to advance AEAN, work from the **first unmet acceptance gate below** rather than adding another model component by default. Read the code and `README.md` before changing anything. Treat this as a direction, not permission to take real-world business actions.

## North star

Build an AI entrepreneur that can perform the *workflows* of a human founder: find a problem, learn from customers, choose a market, design an offer, build and ship a product, acquire and support customers, manage cash and operations, hire/delegate, negotiate, adapt strategy, and eventually wind down or sell. It must keep evidence and accounts, reason under uncertainty, coordinate tools and people, and learn from outcomes. Start with **one narrow, testable business type** (e.g. a small B2B software/service business), one market, and one operator-approved project. Do not claim it can run every business or replace qualified people.

The main unit of progress is not parameters, agent count, plausible prose, or simulated revenue. It is **a useful, verifiable founder decision or completed authorized workflow with a measured real outcome**. The system is an operator-controlled co-founder before it can earn more autonomy.

## How I would build it

1. **Business operating system first:** typed venture/market/customer/competitor/finance/experiment records, dated evidence with source and `known_at`, task queue, ledger, tool permissions, review gates, and outcome tracking. Build this around a single venture. A chat response alone is not a decision system.
2. **Founder loop:** observe and retrieve evidence -> update beliefs -> propose options -> costed experiments -> simulate multiple short futures -> estimate uncertainty and downside -> choose/defer -> request approval -> execute via bounded tools -> log receipts and realized results -> compare with predictions -> revise. Never train on a simulated result as if observed.
3. **World model as a decision aid:** use AEAN's economy, citizens, world state, causal proposals, model ensemble, planner, and sandbox for *hypotheses*. Train on temporally valid evidence, calibrate against held-out outcomes, and default to shallow model rollouts while deeper rollouts are unreliable. A declared causal edge or a `do()` call on an unvalidated model is not causal proof. A model ensemble with shared backbone is not independent evidence.
4. **Adaptive tool-using operator:** domain workflows need tools (research, code/build/deploy, CRM, analytics, finance, support, scheduling). Begin with read-only or draft-only adapters. Implement idempotency, scoped credentials, dry runs, audit trails, retries, monitoring and rollback where possible. No real external side effects without action-specific operator approval.
5. **Layered autonomy:** L0 research/analysis; L1 drafts and recommendations; L2 sandboxed execution; L3 approved bounded operations with budgets and guardrails; L4 broader autonomy only after independently measured performance, consent and operational safeguards. Track level *per action class*, not one global "autonomous" switch.

### Founder capabilities, in business order

| Workflow | First concrete deliverable | What proves it works |
| --- | --- | --- |
| Opportunity discovery | evidence-backed customer/problem brief and competitor map | sources are current, identifiable and checked by a human |
| Customer discovery | interview plan, consent-aware notes, coded pains/objections | real interviews logged; no invented quotes or claimed conversations |
| Validation | falsifiable offer, landing page/draft outreach, experiment budget and stop rule | genuine responses and conversion against a precommitted baseline |
| Strategy | segment/positioning/pricing options; explicit assumptions and counterfactuals | blind/forward comparison of predicted vs realized results |
| Product | spec -> tests -> prototype -> deploy proposal -> support loop | users can complete target job; incidents/defects logged |
| Growth and sales | approved campaigns, lead qualification, pipeline, customer service | verified funnel metrics, retention and complaints, not simulated sales |
| Finance and survival | cash ledger, runway, unit economics, spend gates, financing options | reconciles to actual statements; no simulated money in balances |
| Operations and people | task delegation, vendor reviews, hiring plans, risk register | approvals, owners, deadlines and outcome receipts |
| Governance | contract/tax/privacy/compliance escalation and shutdown protocol | qualified human review; documented decisions and reversibility |

## Current repository: reuse it, do not overclaim it

- `aean/model.py`, `planner.py`, `worldsim.py`, `sandbox.py`, `worldsystem.py`: working toy architecture and inference interfaces. `env/economy.py`, `population.py`, `agent_model.py`: synthetic economy and lightweight citizens/cohorts, **not** billions of LLM-powered people or a validated society.
- `training/wm_pretrain.py`, `pipeline.py`, `eval/harness.py`, `eval/tier3.py`: training and evaluation scaffolds. A prior toy run reported approximately +0.18 one-step action-ranking Spearman and near-zero/negative deeper rankings; a later tiny-versus-mid run reported -0.058 versus 0.000 field-ranking Spearman on a small shared corpus. These are noisy, incompatible experiments; neither demonstrates reliable entrepreneurial judgment or benefits from scale. Reproduce with seeds, held-out sectors and uncertainty intervals before claiming progress.
- `env/edgar.py` and `data/edgar_corpus.jsonl`: historical **public-company filings**, not observed startup decision/action trajectories. The importer infers actions and approximates burn, leaves missing fields zero-filled, selects XBRL facts without a full as-of filing protocol, and labels stale filings as dead. Do not use those inferred labels or death status as ground truth. `eval/tier3.py`'s EDGAR valuation multiple is a proxy, not market valuation; latest filings cannot substitute for the decision's exact 6/12/24-month as-of horizon. Validate source, dates, fiscal periods and survival externally.
- Existing `WorldSystem.step()` predicts WAIT even when a different action is executed, corrupting prediction-error attribution. `sandbox_decide()` currently simulates each candidate twice and indexes candidates by action type (colliding when parameter variants share a type). Fix these before interpreting certificates. The decision certificate clearing a gate does **not** grant permission to spend, contact people or deploy.
- Tests passing and `scripts/device_audit.py` reporting zero potential violations only verify limited code paths/static patterns; they do not prove real-world validity or CUDA correctness. Check actual GPU hardware before making GPU claims. See README for runnable commands and limitations; verify them instead of quoting stale counts.

## Roadmap: take the earliest unmet gate

### Gate 0 — make the evidence and decision loop trustworthy

- Fix duplicate simulation/candidate identity in `sandbox.py`; test same action with different params, budgeted number of calls, seeded counterfactual fairness and conservative defer.
- Log predictions for the **actual proposed/executed action** before taking it; pair with the subsequent observation after execution. Test attribution and no-real-action path in `worldsystem.py`.
- Repair SEC ingestion: separate balance-sheet instants from quarterly duration facts; deduplicate amended filings by filing/availability date; distinguish absent fact from zero; preserve raw units, accession, period end and `filed_at`; never equate missing filings with bankruptcy; do not call inferred cash increases observed raises.
- Make Tier-3 scoring append-only, reproducible across process reloads and contingent on evidence available at each exact forward horizon. Human-confirmed outcomes separately from proxy values. Add negative tests for future leakage and stale data.
- **Exit gate:** tests fail on these bugs before fixes, pass after; a decision-to-outcome audit trail can be replayed and every field says observed/inferred/simulated/proxy/missing with timestamps.

### Gate 1 — one venture and one full founder workflow

- Choose the first sector/problem **with the operator**. Create a venture workspace holding hypotheses, evidence, cash assumptions, experiments, contacts (only with consent), product tasks and decisions.
- Deliver one vertical slice: sourced market brief -> explicit assumption -> proposed low-cost customer discovery experiment -> operator review -> recorded real result -> updated belief -> next recommendation. Make draft-only the default.
- Define an operator-friendly report: recommendation, alternatives, cash cost/runway effect, evidence links and `known_at`, simulated scenarios with explicit assumptions, epistemic/aleatoric *estimates*, failure modes, what would change the decision, permissions needed, and stop/rollback conditions.
- **Exit gate:** an operator can trace a recommendation to real sources, correct a mistaken assumption, decline execution, and later compare a preregistered prediction to a real observation.

### Gate 2 — product, distribution and operations tools

- Add typed, least-privilege adapters for product tasks, analytics, CRM, customer support and finance (only where the operator has selected a provider). Draft and sandbox first; external communications, deploys, data mutations, contracts, hiring, purchases and financial actions require explicit approval for each scoped action.
- Track acquisition -> activation -> retention -> revenue/costs -> runway as separate observed metrics. Protect personal/customer data, obey source licenses and retention rules, and require qualified review for legal, tax, employment and regulated claims.
- **Exit gate:** one approved campaign/product experiment has a budget cap, receipts, real outcomes, automated stop rule and operator-visible audit trail.

### Gate 3 — train/calibrate planning for decisions

- Build time-safe venture event/action/outcome datasets with consent/license/source IDs; keep inferred actions and public-company proxies out of supervised labels unless evaluated explicitly as noisy proxy tasks. Prevent leakage across companies, time, amendments and generated futures.
- Compare rules and human/expert baselines, shallow learned WM, deeper search, ensemble and no-planning ablations on held-out sim, history and prospective decisions; report survival, regret, runway violations, action-ranking Spearman by horizon, Brier/calibration, tail loss, defer rate, latency and cost, with intervals and preregistered splits. Fix known PUCT and stochastic transition issues before treating it as sound search.
- Train reward, transitions, agents and uncertainty jointly only if calibration improves; use counterfactual simulation for prioritization **not** proof of causal benefit. Keep best validated checkpoint immutable until a candidate beats it on held-out and forward gates.
- **Exit gate:** observed improvements over simple baselines and reliable defer on detected harm to predictions; no deployment merely because model loss improved. Scope (measured 2026-11-07, `shift-stat-v1` + `defer-shift-v1` detect-only): defer covers **marked** shifts — the observable-citizen-field gate that `trt_w06_defer` earned promotion on — and prediction-error breaches on preregistered metrics. It does NOT claim to detect unmarked dynamics drift: every tested observable statistic (residual CUSUM, transition discriminator, trajectory slopes/rates, action frequencies, per-episode ridge residuals) stays below |d|~1 under rules even at 3x the probe spec-shift — the deployed policy's compensation removes the footprint. That class is bounded by outcome-side control instead: preregistered prediction -> recorded outcome pairing, `reopen_on_outcome`, periodic sleep-cycle revalidation, and the operator takeover path.

### Gate 4 — expand cautiously

- Add more business models/markets and higher-fidelity stakeholder agents *after* validating the first venture. Use cohorts/surrogates for population-scale dynamics, high-fidelity agents only at decision boundaries; measure error against real market data. Never advertise simulated-agent count as real-world scale or human equivalence.
- Allow wider autonomy only where forward-tested outcomes and permissions warrant it; audit irreversible decisions and maintain an operator takeover path. Actual 3B training, CUDA benchmarking and long-horizon Tier-3 scores require compute/hardware/calendar evidence.

## Non-negotiable operating rules for Devin

- Prioritize a working, small founder workflow over adding another huge model, feature checklist, or architecture diagram. Implement one gate at a time: reproduce, test, fix, measure, report. Keep a list of missing external inputs and ask the operator for sector, access, budget and permissions where necessary.
- Keep `observed`, `reported_by_source`, `inferred`, `simulated`, `counterfactual`, `proxy`, `missing` distinct at field/record level. Record acquisition time, observation period and source ID. Never turn a simulation, model uncertainty score, SEC proxy or generated customer conversation into a fact. Disclose non-identifiability and confounding.
- Uncertainty numbers must be *calibrated empirically*. If out-of-distribution, uncalibrated or conflicted, defer and request information/human review; do not let more imagined futures create false confidence. Constrain compute by decision stakes and validated fidelity.
- External actions require explicit operator authorization **even if** a model/sandbox says commit: no sending messages, using live customer data, changing production services, signing contracts, hiring/firing, making payments or placing trades on the system's own initiative. Respect privacy, rate limits and source terms; no secrets in artifacts.
- For each milestone report: code changed, tests run, measured results with baselines and data provenance, what remains unproven, and a recommended next gate. Do not mark external-data, hardware, customer traction or calendar-outcome gates complete without evidence.

## Phase 2 direction — derived from measurement (Oct 2026)

This section supersedes "add another component" thinking. It records what the repository has **measured** and the predeclared experiments that decide what gets built. Read `README.md` §"Baseline bakeoff" for the numbers; reproduce before extending.

### Thesis (derived, falsifiable)

The smallest value-producing system is a **deterministic operator** (append-only evidence ledger with provenance + `known_at`, preregistered experiments, budget gates, a few rules) around a **statistical belief state** (persistence + per-field EWMA/ridge delta). Learned neural computation is currently justified for exactly one measured sub-problem — **ranking actions against adaptive competitors** — and *not* for state forecasting. A new foundation model is not required for the first value-producing system; scale has an evidence gate, not a roadmap slot.

### Evidence labels — use them in every report

`[MEASURED]` run in this workspace, reproducible · `[REPO]` verified by reading code/data · `[USER]` user-reported · `[EST]` unmeasured estimate · `[NOT RUN]` proposed. Never present planned metrics as observed.

### What has been measured (do not re-derive; re-run if in doubt)

- **Closed-loop (4 seeds × 4 paired worlds, horizon 20):** PUCT beats rules only under ToM competitors (0.75±0.14 vs 0.31±0.16, ≥ rules on 4/4 seeds). In-distribution tie (0.50). Under citizen demand PUCT 0.06 vs rules 0.38. `env_oracle` 0.94–1.00 everywhere → headroom exists and is uncaptured.
- **Forecast isolation (`scripts/forecast_baselines.py`, identical held-out histories):** 1-step mean bin miss — persistence 0.08–0.14, ridge 0.10–0.20, neural WM 0.30–0.49. Neural wins 1/19 fields (emergent `churn` under citizens) and misses the deterministic `month` counter >90%. **PUCT's ToM advantage is not from state prediction.**
- **Uncertainty head:** regime-aware (0.29 vs 0.85) but lagging (~5 steps); gating PUCT on it changed nothing. Gate-3 "defer under shift" is NOT met.
- **Unmarked-shift detectability (`scripts/shift_stat_battery.py`, `data/shift_stat_battery*.json`, n=24/regime):** every observable statistic class — per-field slope/means, recovered rates, action frequencies, per-transition discriminator, per-episode ridge-transition residuals — stays below |d|~1 under rules at h16/h32, INCLUDING at 3x the probe spec-shift (max 0.84, no stat stably top-ranked). Rules' compensation erases the footprint; observable-stream detection of this class is not a tuning problem, it is an information limit. Gate-3 defer scoped accordingly: marked shifts + prediction-harm only; unmarked drift falls to outcome-side control and operator takeover.
- **Machine (Yoga 11e, m3-7Y30, 8.47 GB, no CUDA):** tiny model 2.15 M params, forward 104 ms, 1 epoch/107 pairs 8.9 s at 436 MB peak RSS. 3 B training infeasible locally by ≥6× `[EST]`. Co-tenant processes slowed identical work 2–20×; log co-tenancy with every benchmark.
- **Real loop:** `reply-time` venture, 3 real evidence items, preregistered 0.55 = realized 0.55 (n=20 public reviews — weak tier), hash-chained, zero external actions. Gate 1 exit still needs operator-sent outreach (`data/ventures/reply-time-outreach-drafts.md`).
- **Canonical verdict v1 (`scripts/canonical_verdict.py`, `data/canonical_verdict.json`, 4 train × 4 withheld eval seeds × 6 paired eps, 4 regimes, h=24, 79 min):** paired survival Δ vs rules — GRU ties in-dist/ToM (ns), collapses citizens −0.31 / both −0.26 (Holm sig); orderless MLP wins ToM +0.21 but collapses in-dist/citizens/both → mixed, not promotable; `ranker_defer` defers to rules at step 0 under citizens (exact +0.00); frozen seed-7000 ckpt verdict replicates. Seed 4202 GRU died everywhere in-dist → train-seed instability. **NO-ADVANCE: rules + VoI probe stays the operating policy.**

### Predeclared experiments (run in this order; each can delete a component)

| ID | Experiment | Decides |
|---|---|---|
| ~~E1~~ | PUCT with persistence(+ridge+noise) transitions vs neural, all 4 tables, 4 seeds | **DONE [MEASURED]** — ToM gradient neural 0.75 > ridge 0.62 > persist 0.50 > noise 0.50 > rules 0.31: heads+structure beat rules alone, the neural transition adds +0.25. Citizens: all transitions collapse identically (~0.06) → the citizens bottleneck is in the **action-ranking/heads layer, not the transition**. `puct_defer` (observable-field gate) rescues citizens to rules-level. `data/e1_merged.json` |
| ~~E2~~ | residual-CUSUM shift gate vs the uncertainty head | **DONE [MEASURED, corrected]** — CUSUM false-fires in both regimes; ~~field-presence never fires~~ **correction: field-presence fires at step 0 under citizens, never on aggregate — a perfect zero-cost detector** (the earlier empty-slice bug read `obs[0,256:304]` instead of `obs[0,16:19]`). The unc head lags 1–4 steps. Conclusion: detection is solved by the observable citizen fields; the `puct_gated` failure was detector choice (unc head too slow), not an observability limit. Re-test the gate with the field-presence detector. |
| ~~E3~~ | 105k-param GRU ranker + persist transition vs 39k MLP pool vs E1's 2.15 M PUCT, same protocol | **DONE [MEASURED]** — `puct_gru` ties `puct` on ToM (0.75) and beats it in-dist (0.69 vs 0.50) at ~20x fewer params and ~50x faster decisions; GRU > MLP everywhere → sequence position matters. Verdict: **Simplify** — the earned learned component is a ~100k GRU head-module over a deterministic transition. `data/e3_results.json` |
| ~~E4~~ | analytic VoI probe (ensemble disagreement / action cost) vs random vs rules, 4 seeds | **DONE [MEASURED]** — `voi_probe` ≥ rules on all 4 tables (ties in-dist/citizens/both at 0.50/0.38/0.38, beats on ToM 0.44 vs 0.31), dominates random everywhere. VoI earns its code — and it is citizens-safe where PUCT is not. `data/e4_merged.json` |

Protocol invariants: paired worlds, ≥4 independent training seeds, hold the controller/planner interface fixed when testing estimators, `shifted_both` stays held out of training, primary metric = paired survival with P(cash<0) as the downside bound, minimum worthwhile improvement = +0.15 survival with 95% interval excluding 0, Holm correction across the policy family, ≤2 CPU-hours per experiment logged, report failures and inconclusive results.

### Decision rules

- **Advance** (admit the learned ranker into the operator): E1 keeps the ToM edge **and** PUCT-over-persistence ≥ rules under citizens.
- **Simplify**: PUCT-over-persistence ≥ PUCT-over-neural everywhere → delete the neural transition, keep r/V heads only.
- **Revise**: E1 loses the ToM edge → the neural transition matters despite poor 1-step accuracy; pursue the 120k GRU spec (README/proposal §6) via E3.
- **Stop the learned-core line**: nothing learned beats rules by ≥0.15 survival in any regime after E1–E3, or no real dated decision rows exist after 3 months of operator use.
- **Entry gate for any larger model**: ≥500 real dated decisions with outcomes across ≥20 ventures, time-split, **and** the small module's held-out proper score plateaued across 3 seeds with more data not helping.

### Build order (dependency-ordered)

1. `operator/`: migrate `aean/memory.py` JSONL ledger to SQLite (append-only, hash chain, basis, `known_at`, idempotency keys, budget counters, permission table). Keep JSONL readable for the existing `reply-time` record.
2. `belief/`: persistence + per-field EWMA + ridge delta; residual CUSUM; typed `BeliefSummary`.
3. E1 (reuse `eval/baselines.py` — add a `puct_persist` policy; do not alter the simulator to favor it).
4. E2, then E3 only if E1 says "Revise".
5. Real-venture outreach outcomes logged as `observed` evidence; preregister the aggregate prediction **before** replies arrive.

Never: modify environment dynamics inside an experiment branch, train anything >10 min without a logged budget, call simulated payloads facts, send messages/spend money/deploy on the system's initiative.

## How to use this file

This is a Devin project rule and is read automatically for work in the AEAN repository.

- **Phase 2 (current):** ask **"Follow `.devin/rules/ai-entrepreneur-direction.md` Phase 2. Reproduce the relevant measured number first, then run the next predeclared experiment (E1 → E2 → E3 → E4) or the next build-order step, apply the decision rules, and report with evidence labels."**
- **Gate work:** ask **"Follow `.devin/rules/ai-entrepreneur-direction.md`. Start at the first unmet gate; show a short plan, then implement and verify the smallest complete slice."**

If the task is design-only, produce a plan and wait for approval before implementation. Business operations always require separate, action-specific approval.
