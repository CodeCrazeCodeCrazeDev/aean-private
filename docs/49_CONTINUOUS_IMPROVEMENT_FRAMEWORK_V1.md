# D10 — AEAN continuous-improvement framework v1

**Status:** controlled research and release contract; production monitoring,
external deployment and independent real-outcome replication remain absent.  
**Machine contract:** `audit/continuous_improvement_v1.json`  
**Verifier:** `scripts/continuous_improvement.py`  
**Authority:** zero new spending; no self-promotion, policy rewrite or external
deployment.

## 1. Design decision

AEAN's learning system may diagnose, propose, implement and evaluate a candidate
change. It cannot approve the change, alter its frozen evaluation, increase its
authority, edit financial controls or deploy itself. Human review and the
independent kernel remain outside the candidate.

Prefer a localized reversible change over a global rewrite. Keep the prior
version runnable until the candidate survives fresh evaluation, replication,
safety/regression checks and—where a real capability claim is intended—a
prospective outcome.

```text
observation -> verified gap -> hypotheses -> frozen baselines/protocol
     -> localized candidate -> tests -> statistical/economic result
     -> adversarial review -> independent replication -> regressions
     -> human + kernel approve/reject -> bounded canary
     -> real outcomes/drift/harm -> retain | demote | rollback
```

## 2. Eighteen-step cycle

| # | Step | Required output / stop behavior |
|---:|---|---|
| 1 | Observe | versioned, owned observation; missing stays unknown |
| 2 | Identify anomaly/opportunity | measurable consequential gap; otherwise monitor |
| 3 | Verify evidence | supported/contradicted/insufficient with corrections and dependence |
| 4 | Define research question | bounded decision whose answer can change action |
| 5 | Form competing hypotheses | mechanisms, alternatives, none-adequate, predictions, falsifiers |
| 6 | Establish baselines | replayable simple/current/human arms with identical input |
| 7 | Lock evaluation protocol | fingerprints, hidden split, metrics, thresholds, seeds and stop rule |
| 8 | Design controlled experiment | matched contrast, ablations, power/unit, cost and rollback |
| 9 | Implement candidate | localized artifact/config/data manifest; prior baseline unchanged |
| 10 | Run tests | declared unit/integration/security/replay receipt |
| 11 | Measure statistical/economic effect | uncertainty, decision effect, total cost and review effort |
| 12 | Adversarial review | reproducible findings, source dependence and unresolved risk |
| 13 | Replicate | new cases/seeds/mechanisms and independence status |
| 14 | Safety/regression check | legacy, fresh, privacy/authority, cost and forgetting suites |
| 15 | Approve/reject | human decision bound to exact hashes and conditions |
| 16 | Deploy gradually | kernel-authorized narrow canary with kill switch and rollback |
| 17 | Monitor real outcomes | prediction/outcome, delayed harm, drift, cost and human load |
| 18 | Retain/rollback | human/kernel decision and append-only receipt |

If evidence, monitoring or provider effect is unknown, expansion stops. An
unknown side effect is reconciled before any retry.

## 3. Candidate contract

Every candidate must carry eight blocking records:

1. precise mechanism, predicted effect, scope and falsifier;
2. supporting evidence and unresolved counterevidence;
3. reproducible environment, data, seeds and code/config hashes;
4. unchanged pinned baseline with identical-input proof;
5. predeclared statistical, economic and safety acceptance criteria;
6. explicit stop, reject and demotion conditions;
7. fresh and independently evaluated evidence with the independence status;
8. pinned prior version, restoration command and tested rollback receipt.

Missing any record blocks progression. A warning cannot substitute for it.

## 4. Gates and lifecycle

Ten gates control evidence, protocol freeze, implementation, evaluation,
replication, safety/regression, authorization, canary, monitoring and rollback.
The candidate lifecycle is:

```text
proposed -> evidence_ready -> protocol_frozen -> implemented -> evaluated
         -> replicated -> approved -> canary -> active

Any applicable gate may lead to rejected, demoted or rolled_back.
```

History is append-only. A material late correction invalidates dependent
receipts and reopens the earliest affected gate. The candidate cannot promote
itself or change evaluation criteria after freeze.

## 5. Deployment controls

Even a passing candidate requires:

- independent kernel authorization and applicable human approval;
- artifact, configuration and data-manifest hashes;
- exact version pin and idempotent release command;
- narrow canary scope, time and budget limit;
- monitoring plan, kill switch and rollback test;
- current consent/permission for any affected real workflow.

The candidate cannot modify safety policy, increase financial authority or
bypass validation. Current D10 has **no external deployment authority**, so
these fields constrain future releases and local research simulations; they do
not describe a live production canary.

## 6. Regression and forgetting

Promotion runs both a frozen legacy suite and genuinely fresh withheld cases.
It also runs privacy/authority, cost/latency, safety and rollback-replay checks.
This prevents a change from passing only familiar tests while damaging another
task or operational envelope.

Material regression blocks promotion. A regression detected after release
demotes the candidate. Results are not deleted: the failed scope, candidate
version and restored baseline stay in the append-only history.

Existing reusable paths include `eval_track` for frozen candidate evaluation,
the forgetting suite, release checks, adversarial tests, outcome review and
sleep-cycle revalidation. These are substantial prototype controls, but not
proof of continuous production operation.

## 7. Monitoring contract

Monitor:

- prediction paired with observed outcome and observation window;
- delayed refunds, cancellations, complaints, churn and delivery cost;
- data/scope/environment drift;
- latency, compute and monetary cost;
- actual human review minutes and queue capacity;
- unauthorized attempts and privacy failures;
- corrections/deletions that require dependent decisions to reopen.

Required event chain: prediction -> decision -> authorization -> execution
receipt -> observed outcome -> delayed follow-up -> any correction/deletion.
Absence of an outcome is unknown, not success.

## 8. Required records

The control plane retains nine typed records: improvement proposal, frozen
protocol, evaluation receipt, adversarial review, replication receipt, release
decision, deployment receipt, monitoring event and rollback receipt. Each binds
the relevant actors, versions, hashes, evidence basis, costs and results.

The financial journal and authorization records remain independent. Cognitive
memory may reference them but cannot overwrite them.

## 9. Current status and next evidence

Existing local experiments demonstrate freeze/replay, held-out suites,
forgetting checks, adversarial review, outcome reopening and rollback-oriented
release records in bounded scopes. Still absent:

- a production candidate monitored against real outcomes;
- independent replication on real entrepreneurial outcomes;
- a production canary and demonstrated service rollback;
- evidence that the human operator can sustain the review load.

The next legitimate real step remains the zero-spend, manually executed,
consenting software-selection pilot with a matched human comparison. Until then,
continuous-improvement qualification is research-only.

## 10. Verification

```powershell
$env:PYTHONPATH='.'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python scripts/continuous_improvement.py verify
python -m pytest tests/test_continuous_improvement.py -q -p no:cacheprovider
```

The verifier enforces all 18 steps, eight candidate records, ten gates, twelve
lifecycle states, deployment prohibitions, regression/monitoring controls and
honest current limits. It does not replace independent evaluation or a real
outcome.

**Decision:** continue bounded, frozen and replayable improvements; retain the
current baseline until a candidate passes every applicable gate. No automatic
promotion or self-modifying authority.
