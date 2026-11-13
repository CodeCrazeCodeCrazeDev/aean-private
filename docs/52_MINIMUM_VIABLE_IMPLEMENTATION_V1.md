# D13 — AEAN minimum viable implementation v1

**Status:** runnable local modular monolith and synthetic qualification; real
pilot not run.

**Machine contract:** `audit/minimum_viable_implementation_v1.json`

**Verifier:** `scripts/minimum_viable_implementation.py`

**Initial service:** evidence-first software selection and research for one
consenting owner, with human review and manual delivery.

**Operating boundary:** zero new spending; no purchase, vendor contact,
installation, provisioning, payment or deployment.

## 1. What exists now

The smallest coherent AEAN slice is not a universal marketplace or autonomous
entrepreneur. It is one local research service that turns complete customer
requirements and reviewed product evidence into an abstention or a
human-reviewed comparison. The customer retains every purchase decision.

```text
operator + scoped consent
          |
          v
requirements case ---- missing/expired/conflicting? ---> abstain
          |
          v
dated sources -> reviewed claims/corrections -> distinct offers
          |                                      |
          +------------------+-------------------+
                             v
                 deterministic hard gates
                             |
                             v
               comparison pending human review
                             |
                             v
            replay consent/evidence/ownership/audit
                             |
                             v
           manual recommendation or stop (no commerce)
                             |
                             v
        future observed outcome + 14/30-day follow-up
```

The synthetic path is runnable. The real path stops before owner recruitment:
there are zero recorded consenting owners, zero completed human baselines and
zero real outcomes.

## 2. Module and repository boundaries

| Responsibility | Current implementation | Honest state |
|---|---|---|
| Kernel authority and receipts | `ops/kernel.py`, approvals, authorization | local prototype |
| Organization and roles | org identity and role policy | informational, not IAM |
| Consent and customer state | customer and outcome-order services | partial; no pilot consent |
| Research and evidence | research system, evidence guard, web research | partial; retrieval is not verification |
| Product/claim/offer catalog | software selection and package registry | local prototype |
| Requirements intake | software-selection cases | implemented prototype |
| Deterministic comparison | software-selection hard gates | synthetically qualified |
| Human quality review | selection service and read-only screen | no real review-time evidence |
| Operator interface | CLI and authenticated local cockpit | single operator/local host |
| Audit replay | selection replay and kernel chain | local scope, not independent audit |
| Synthetic evaluation | frozen software-selection evaluation | complete, synthetic only |
| Prospective outcome | pilot protocol and human station | prepared, not run |

The repository remains a modular monolith. `ops/` owns typed workflows and the
authority boundary; `scripts/` owns operator commands and verifiers; `cockpit/`
provides operator views; `eval/` and `evaluation/` separate evaluation code from
frozen cases and receipts; `audit/` contains machine-readable decisions. The
experimental `aean/` model has no authority.

## 3. Normal operator commands

The implemented `scripts/software_selection.py` interface exposes exactly:

| Command | Result | External effect |
|---|---|---|
| `product-register` | immutable product version | none |
| `claim-record` | review-bound claim or correction | none |
| `offer-register` | dated vendor/payee/price offer | none |
| `case-open` | consented requirements case | none |
| `compare` | review-pending comparison or abstention | none |
| `review` | quality approval or rejection | none |
| `replay` | currentness, consent and audit result | none |
| `show` | read-only case/result view | none |
| `list-cases` | venture-scoped case list | none |

None of these commands can purchase software, contact a vendor, install code,
provision an account or move money.

## 4. Enforced invariants

- customer purchase authority never transfers to AEAN;
- product, offer, vendor and payment recipient remain distinct records;
- corrections make dependent conclusions stale;
- unresolved conflicts and ties cause abstention;
- a missing budget blocks, while an explicit zero budget remains valid;
- currency and billing period are preserved;
- consent, ownership and evidence currentness are rechecked;
- purchasing, vendor contact, provisioning and payment remain structurally
  false.

The verifier rejects missing paths, incomplete modules or commands, broken plan
dependencies, changed frozen receipts, invented pilot outcomes and any current
claim of customer benefit, commercial viability, production readiness or scale.

## 5. Synthetic qualification receipt

The frozen `software-selection-eval-v1` run contains 14 synthetic cases:

| Measure | Evidence-first | Cheapest-offer baseline |
|---|---:|---:|
| Correct decisions | 14/14 | 2/14 |
| Unsupported recommendations | 0 | 12 |

The receipt also records zero privacy failures, unauthorized actions,
purchase/provisioning events, broken event chains, external actions and new
spending. Those cases encode the declared gates, so the result demonstrates
workflow fidelity against a deliberately weak baseline. It does not demonstrate
customer benefit, willingness to pay or entrepreneurial competence.

Eight test layers are required: unit, integration, frozen comparison, replay
integrity, privacy/authority, correction/deletion, cross-venture isolation and
the prospective matched human comparison. The first seven have repository
artifacts; the last has a protocol but no real run.

## 6. Real pilot workflow

The prospective workflow is:

1. complete and approve Gate-A research readiness;
2. obtain active scoped consent from one owner;
3. freeze the real requirements and budget/currency/period;
4. acquire a small, authorized and dated evidence set;
5. review consequential claims and expose conflicts/unknowns;
6. generate and replay the deterministic comparison;
7. complete a blind human comparison using identical evidence;
8. manually share the recommendation while AEAN performs no purchase;
9. record the decision before its outcome is known;
10. record dated outcomes with their evidence basis;
11. complete 14/30-day follow-up or reopen on harm/correction.

The pilot must stop on no consent, withdrawal, expiry, privacy complaint,
unsupported consequential claim, unresolved required evidence, authority
failure or a broken audit chain.

## 7. Ordered implementation and exit gates

1. **Control spine — implemented prototype.** Keep ownership, permissions,
   budgets, idempotency, audit, consent and evidence boundaries passing.
2. **Selection service — implemented prototype.** Preserve the catalog,
   correction, requirement, comparison, review and replay path.
3. **Synthetic qualification — complete.** Preserve the frozen 14-case receipt.
4. **Gate-A readiness — review mechanism implemented; evidence incomplete.**
   The operator review is now bound to the exact seven-control snapshot and
   becomes stale after correction or expiry. Actual privacy, consent-procedure,
   data-role, recruitment and incident evidence still must be committed and
   approved for the real pilot.
5. **Owner recruitment — not run.** One owner must voluntarily consent to one
   bounded real decision; AEAN must not automate outreach without authority.
6. **Matched real pilot — not run.** Human and AEAN use identical evidence;
   measure correctness, unsupported claims, abstention, elapsed/review minutes
   and cost.
7. **Delayed outcome review — not run.** Measure choice, onboarding, utility,
   cancellation, complaints and owner time at 14 and 30 days.
8. **Continue, pivot or stop — blocked on evidence.** Decide from customer
   value, review effort, safety and updated economics, not repository breadth.

## 8. What remains unknown

- whether any owner has the problem strongly enough to consent;
- whether the recommendation is at least as correct as competent human review;
- whether AEAN reduces human review effort by the frozen threshold;
- whether the customer follows the recommendation and receives a durable
  benefit;
- willingness to pay, acquisition cost, delivery cost and contribution margin;
- production identity, isolation, recovery, financial and qualified compliance
  requirements.

Until the real pilot and delayed follow-up exist, the correct decision is to
retain the bounded research service, keep all commerce and scale disabled, and
recruit one consenting participant manually.

## 9. Verification

```powershell
$env:PYTHONPATH='.'
python scripts/minimum_viable_implementation.py verify
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python -m pytest tests/test_minimum_viable_implementation.py -q -p no:cacheprovider
```

The verifier is read-only. It checks current repository paths, inspects the
actual command set, verifies the frozen manifest and receipt, and rejects
overclaims. It performs no outreach, procurement, installation or payment.
