# AEAN: from entrepreneurial plans to measured field performance

Status: the software supports one bounded manual callback trial. **No real owner has consented in this session. Actual business outcomes, actual human review effort and entrepreneurial ability remain unmeasured.** The prepared field journal must remain `awaiting_consent`.

The callback recommendation policy is a small, transparent rule policy (`bounded-callback-v1`). It is not a trained K3 entrepreneur. Naming a backbone, passing tests, recording consent or winning a synthetic task does not establish customer benefit. No model training, deployment, external messaging or downloaded-code execution is performed by this workflow.

## One decision policy

`EntrepreneurEngine.tick`, `EntrepreneurEngine.assess_business` and `ResearchSystem.assess_business` use `ops.business_gates.assess_business`:

1. Inactive/paused venture or explicitly stopped/deleted interview: stop.
2. Require one unambiguous, confirmed, eligible interview owned by the venture. Filled-in standalone pain records cannot substitute for this.
3. Treat zero willingness to pay as a real answer. Recommend reviewing a kill/pivot for a paid product; a free operational test can still be useful.
4. Keep unknown willingness to pay unknown. Positive stated willingness is still not a purchase.
5. Require explicit currency, units and monthly churn period for supplied economics. Store/label the evaluation as operator-supplied assumptions, never verified demand.
6. Failed base/adverse economics: review a kill/pivot. Favourable assumptions: review a small experiment. No path automatically returns `build` or authorizes expenditure.

The kernel rechecks ownership, current interview status, baseline, stop rule and operator review before executing a linked customer-experiment tool. Manual trial release additionally checks scoped permission, the frozen evidence hash, both comparison records, current consent, deadline and zero-spending protocol. Human actions outside the software remain the operator's responsibility; this is a journal and preflight, not a telephone enforcement system.

The fixed input failures are negative/nonfinite/bool experiment costs, empty experiment batches and negative confidence after many unknowns. Opportunity features must be finite normalized numbers; the bounded confidence value remains explicitly **heuristic, not calibrated**. A strict zero task budget also now detects and records an unexpected positive actual cost as a breach.

## Trial contract

- One consenting business owner; existing inbound enquiries only. No scraped contacts or automated outreach.
- Seven recent baseline days, followed by up to seven calendar days of the selected manual practice. Use comparable operating hours and record closures, capacity limits and unusual demand in the source log.
- Owner uses the existing phone and resources. New spending cap: **KES 0** (or the explicitly selected single currency). Owner effort cap: **60 minutes** over the experiment. This does not mean labour is free.
- Owner returns eligible missed calls on the same business day, within existing capacity. Count unique eligible calls, unique returned calls and confirmed bookings; exclude opted-out callers and duplicates. Apply the same booking attribution convention to both periods.
- Primary measure: bookings / eligible missed calls. Also record owner minutes, minutes per booking and actual new spending. Bookings do not prove collected revenue or profit.
- Frozen target: descriptive booking-rate improvement of at least 0.10. At least five eligible calls in each period is a *workflow feasibility floor*, not a statistical power calculation or proof of benefit.
- Stop on withdrawal, deadline, any new spending or effort-cap exhaustion. Record a discovered cost/effort breach honestly and stop further work; never erase it to make the budget pass.
- Zero willingness to pay does not turn into paid demand because callbacks helped. A later paid offer needs separate evidence and authorization.

## Fair AEAN versus human comparison

The journal freezes a dated evidence snapshot and hash before recommendations or outcomes. Both participants receive the same snapshot: confirmed reported answers, dated baseline aggregates, consent scope and bounded protocol. The human responds first and attests not seeing AEAN's output. AEAN receives only the snapshot, not the human response or later results. Both responses become immutable.

Each response contains an action, mechanism/alternative explanation, falsifier and a forecast (or explicit abstention) for each allowed practice. AEAN currently abstains from numerical response-rate forecasts because no calibrated estimate exists for this owner.

The operator chooses one practice and explicitly releases that scoped trial. Record daily anonymous aggregates from the owner's logs. Only predictions for the practice actually executed can be checked against the result. The unexecuted recommendation is a counterfactual: one trial cannot establish which entrepreneur's policy would have produced more value.

For review, response arm labels are withheld; style and metadata may still reveal authorship. A reviewer judges correctness against the frozen evidence, counts unsupported claims and judges forecast abstention. Interactive wall time measures response collection/review effort. Do not enter guessed human seconds. Synthetic collector timing is labelled separately and never reported as measured human effort.

The report includes correctness judgments, unsupported claims, abstention judgments, completion time, human review seconds, descriptive outcomes, owner effort and new spending. Missing review stays null. A positive result leads to **review replication**; a failed target or guardrail leads to **review stop/pivot**, not automatic escalation or building.

Closing the trial stores a private, reported outcome memory with dependencies on the interview, without promoting it to a verified belief or changing model weights. Interview deletion removes dependent trial records and memories and cancels associated tasks. Exports, backups and terminal history are outside database deletion.

## Local operator workflow

Run from `C:\Users\peterson\aean`. Use a dedicated single-venture database, as required by the research coordinator: legacy memory tables do not provide universal multi-venture isolation. The field-trial API and kernel preflight refuse a mixed-venture workspace. Replace journal paths and identifiers with the actual prepared journal values. All commands below are local; none sends a callback or message.

```powershell
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time prepare --currency KES
```

Leave the draft pending until an owner agrees. Once they agree, run the existing reviewed interview in **the same database and venture**:

```powershell
python scripts/customer_interview.py --db <journal.sqlite3> --venture reply-time --session owner-001 --currency KES --consented
```

Create a consent JSON containing `session_id`, `owner_alias`, a source/reference explaining how agreement was obtained, `agreed_at` (ISO timestamp with time zone), and scopes `interview`, `manual_callbacks`, `aggregate_records`. The owner must actually agree to those scopes. This is a recorded operator attestation, not independent consent verification.

```powershell
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time consent --trial 1 --data consent.json
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time record --trial 1 --data baseline-day.json
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time freeze --trial 1
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time human --trial 1
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time aean --trial 1
```

Each aggregate JSON contains `phase` (`baseline` or `experiment`), `observed_at` (time-zone-aware ISO timestamp), `source` (dated owner-log reference), `missed_calls`, `callbacks`, `bookings`, `effort_minutes`, `new_spending`, and `currency`. Counts are nonnegative integers with bookings <= callbacks <= missed_calls. Batches must be disjoint, chronological and reference distinct sources. Keep names and telephone numbers out of the aggregate journal. Frozen baselines cannot be revised; corrections require a fresh trial.

After reviewing both recommendations, the operator may explicitly grant the one-trial permission and choose the bounded practice:

```powershell
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time approve --trial 1
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time start --trial 1 --action manual_callbacks
```

The owner now manually performs the agreed protocol. AEAN does not make calls. Record the actual logs, including any discovered breach. At the deadline or an earlier stop:

```powershell
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time record --trial 1 --data experiment-day.json
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time stop --trial 1
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time review --trial 1 --reviewer reviewer-alias
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time close --trial 1
python scripts/field_trial.py --db <journal.sqlite3> --venture reply-time report --trial 1
```

On withdrawal, stop immediately; if deletion is requested, use the existing session deletion command in the same journal:

```powershell
python scripts/customer_interview.py --db <journal.sqlite3> --venture reply-time --session owner-001 --delete-session --actor <authorized-principal>
```

## What would support a stronger capability claim?

Independent checking of source logs, repeated prospective trials with new consenting owners, actual payment/retention evidence where relevant, and fresh blinded human comparisons. Freeze outcome definitions and acceptance thresholds before seeing results. Measure uncertainty, failures and operator work as carefully as successes. A single descriptive pilot cannot establish causality, profitability, general entrepreneurial judgment, negotiation ability, or superiority to humans.

The separate JSONL `VentureWorkspace` and domain-specific revenue/offer libraries are preserved. They are not automatically migrated into the SQLite field journal or granted execution authority by this change. This implementation establishes one auditable path, not a claim that every legacy subsystem now shares one data store.
