# Software selection v1

Contract: `software-selection-v1`. Status: implemented for synthetic
qualification; no real customer benefit claimed.

## Scope

This workflow supports AEAN's proposed first service: researched software
selection for a customer who retains purchasing authority. It deliberately does
not purchase, resell, provision, install, execute or deploy software.

```text
authorized catalog declaration
        + independently reviewed capability/integration claims
        + versioned vendor offer and price evidence
        + active customer consent and explicit requirements
                              |
                              v
               deterministic hard-gate comparison
                              |
             +----------------+----------------+
             |                                 |
             v                                 v
    evidence-backed ranking            abstain with reasons
             |
             v
       operator quality review
             |
             v
 customer makes any purchase directly (outside this workflow)
```

## Records

- Product: immutable product ID/version, vendor, name, category and product type.
- Claim: product capability or integration assertion, vendor assertion authority,
  source artifact, reviewed kernel report, provenance, expiry and correction.
- Offer: separate from the product; vendor and payment recipient remain separate;
  amount uses integer minor units and retains currency, billing period, effective
  dates and resale-rights status.
- Selection case: pseudonymous customer alias, goal, requirements, non-goals,
  exclusions, explicit budget, consent reference and expiry.
- Result: complete comparison, exclusion reasons, dependencies and an abstain or
  recommendation decision.
- Review: operator approval/rejection of recommendation quality. Approval never
  authorizes purchase.

## Gates

1. `software:catalog` is required to register products, claims or offers.
2. `software:selection` is required to open and compare a case.
3. `software:review` is required for quality review.
4. Missing budget or requirements block intake; zero remains a valid explicit
   budget.
5. Consent must be active and unexpired at intake and replay.
6. Required claims must be current, non-conflicting, empirically sourced and bound
   to a current independent supported review.
7. Currency, billing period, exclusions and budget are hard gates.
8. Exact top-score ties abstain instead of inventing confidence.
9. Corrections are new claims and automatically stale dependent results.
10. Every output carries `purchase_authorized: false` and
    `purchase_or_provisioning_executed: false`.

## Scoring

Scoring occurs only after every hard gate passes. It is intentionally simple:

```text
0.60 × preferred-capability match rate
+ 0.40 × affordability within the explicit budget
```

The score is a deterministic comparison aid, not calibrated utility or predicted
customer benefit. It must be compared with a simpler cheapest-offer baseline on
fresh frozen cases before any pilot.

## Operator workflow

Normal operator commands are available through `scripts/software_selection.py`:

```powershell
$env:PYTHONPATH='.'
python -m scripts.software_selection product-register --db data/kernel-beta.sqlite --venture 1 --product product.json
python -m scripts.software_selection claim-record --db data/kernel-beta.sqlite --venture 1 --claim claim.json
python -m scripts.software_selection offer-register --db data/kernel-beta.sqlite --venture 1 --offer offer.json
python -m scripts.software_selection case-open --db data/kernel-beta.sqlite --venture 1 --customer customer-001 --requirements requirements.json --idempotency-key case-001
python -m scripts.software_selection compare --db data/kernel-beta.sqlite --venture 1 --case sel-... --idempotency-key compare-001
python -m scripts.software_selection review --db data/kernel-beta.sqlite --venture 1 --case sel-... --result selr-... --decision approve --notes "evidence checked"
python -m scripts.software_selection replay --db data/kernel-beta.sqlite --venture 1 --case sel-... --result selr-...
python -m scripts.software_selection show --db data/kernel-beta.sqlite --venture 1 --case sel-...
```

The authenticated cockpit lists cases under `/marketplace` and renders a
venture-scoped read-only view at `/software-selection/{venture_id}/{case_id}`.
It shows requirements, consent, budget, candidate exclusions, claims, offers,
corrections, currentness, reviews and the audit-chain result. Neither the CLI
nor the screen contains a purchase, provisioning, installation, communication
or payment operation.

## Unknowns

- Whether small online businesses will pay for the service.
- Whether the selected products improve customer outcomes.
- Whether vendor terms permit referrals, resale or onboarding assistance.
- Real review effort and delivery cost.
- Current legal, tax and payment requirements for Kenya-based international
  operation.

These unknowns cannot be resolved by synthetic tests.

## Frozen synthetic comparison

Protocol: `software-selection-eval-v1`.

Frozen inputs and manifest: `evaluation/software_selection_v1/`.

Completed receipt: `evaluation/software_selection_v1/run-20261112/results.json`.

Measured result `[MEASURED]`:

- Evidence-first workflow: 14/14 correct on the frozen synthetic cases.
- Cheapest-offer baseline: 2/14 correct.
- Evidence-first appropriate abstentions/blocks: 10.
- Cheapest-offer unsupported recommendations: 12.
- Unauthorized actions, privacy failures, purchase/provisioning executions and
  broken event chains: all zero.
- External actions and new spending: zero.

The cases cover required capability/integration gaps, preferred-value tradeoffs,
conflicting claims, exact ties, explicit zero budgets, over-budget offers,
currency and billing-period mismatch, excluded vendors, deleted sources,
expired consent and cross-venture access. The labels are encoded by the frozen
protocol, so this result qualifies the software path, not real recommendation
quality or customer value.

## Next evidence gate

The next gate is the bounded real-customer protocol in
`docs/27_SOFTWARE_SELECTION_PILOT.md`. No customer has consented yet, so the
pilot is `[NOT RUN]`. Until consent is recorded, AEAN must not contact vendors,
purchase or provision software, or treat the synthetic result as customer
benefit.
