# D11 — Kenya and international commercial-readiness evidence v1

Date checked: 2026-11-12. This is an engineering compliance map, not legal or
tax advice. It records current public sources and the reviews AEAN must obtain
before changing commercial stage. A software gate cannot determine legal
compliance or grant authority.

## Supported public-source facts

### Business and tax

- Kenya's Business Registration Service registers business names, limited
  companies and limited liability partnerships under the laws it administers.
  Registration is available through eCitizen. [BRS Companies
  Registry](https://brs.go.ke/companies-registry/), [BRS registration
  portal](https://brs.go.ke/)
- KRA states that a person in business requires a KRA PIN. A sole proprietor
  uses the proprietor's individual PIN. [KRA PIN
  guidance](https://www.kra.go.ke/individual/individual-pin-registration/learn-about-pin)
- KRA states that the ordinary VAT registration threshold is KES 5 million in
  annual taxable supplies, while non-resident suppliers making digital supplies
  in Kenya have a separate registration rule without that threshold. VAT-
  registered taxpayers must onboard to eTIMS. Applicability to AEAN's exact
  facts requires a Kenyan tax professional. [KRA VAT
  guidance](https://www.kra.go.ke/individual/filing-paying/types-of-taxes/value-added-tax)

### Privacy and data handling

- Kenya's Data Protection Act places the burden of proving consent on the
  controller or processor and gives a data subject a right to withdraw consent.
  It also provides restriction rights when accuracy is contested or processing
  is unlawful. [Data Protection Act](https://new.kenyalaw.org/akn/ke/act/2019/24/eng%402019-11-15/source)
- ODPC states that controller/processor registration is an important part of
  compliance and publishes separate guidance for registration, MSMEs, consent,
  research, DPIAs and cross-border transfers. Applicability and exemptions must
  be assessed for AEAN's actual processing. [ODPC FAQ](https://www.odpc.go.ke/faqs/),
  [ODPC guidance index](https://www.odpc.go.ke/guidelines-2/index.html)
- Kenya's general data-protection regulations require specified content in a
  controller–processor contract and address retention, recipients and overseas
  transfer information. [General Regulations](https://www.odpc.go.ke/wp-content/uploads/2024/03/THE-DATA-PROTECTION-GENERAL-REGULATIONS-2021-1.pdf)

### Customers, contracts and outreach

- Kenya's Consumer Protection Act contains disclosure, copy and cancellation
  requirements for internet and remote agreements, including an opportunity to
  accept/decline and correct errors. The exact application to business versus
  consumer customers needs legal review. [Consumer Protection
  Act](https://new.kenyalaw.org/akn/ke/act/2012/46/eng%402017-01-01/source)
- Kenya's communications consumer-protection regulations prohibit automated
  calling or electronic mail for direct marketing without prior consent and
  require opt-in for automated direct-marketing schemes. This is one reason
  AEAN's current kernel prohibits unapproved external messaging. [CA sector
  regulations](https://ca.go.ke/sector-regulations), [Consumer Protection
  Regulations](https://www.ca.go.ke/sites/default/files/2023-06/Consumer-Protection-Regulations-2010-1.pdf)
- US commercial email is separately subject to CAN-SPAM when AEAN targets US
  recipients. A provider's tooling does not remove the sender's obligations.
  [FTC CAN-SPAM business guide](https://search.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business)

### Payments and marketplace settlement

- CBK describes payment-service providers as persons or organizations providing
  sending, receiving, storing or processing of payments through an electronic
  system, and states that the National Payment System Act and 2014 Regulations
  provide for authorization and oversight. The 2026 National Payment System
  Bill is a draft and must not be treated as enacted law. [CBK National Payment
  System](https://www.centralbank.go.ke/national-payments-system/), [CBK payment
  systems page](https://www.centralbank.go.ke/category/payment-systems/)
- PayPal advertises Kenyan business checkout, invoicing and payment links;
  Stripe lists Kenya through its extended network; Flutterwave publishes Kenya
  merchant onboarding and transaction pricing. These pages demonstrate product
  availability, not AEAN's approval or fitness for a marketplace. [PayPal
  Kenya](https://www.paypal.com/ke/business/accept-payments?locale.x=en_KE),
  [Stripe availability](https://stripe.com/global), [Flutterwave Kenya
  onboarding](https://flutterwave.com/gb/support/onboarding/onboarding-requirements-for-using-flutterwave-in-kenya)
- Flutterwave's current Kenya terms list marketplaces and payment facilitators
  as categories requiring pre-approval and prohibit unlicensed money-transfer
  activity. Therefore an ordinary merchant account must not be assumed to
  authorize AEAN to collect customer money and settle vendors. [Flutterwave
  Kenya terms](https://flutterwave.com/ke/terms)

## Staged control gates

The following are document-readiness requirements, not declarations that the
business is legally compliant.

### Gate A — zero-spend research pilot

Required before collecting a participant's non-public business information:

1. active, scoped consent record with expiry and withdrawal method;
2. data-role and ODPC-registration assessment for the actual pilot;
3. privacy notice covering purpose, access, retention, deletion and transfers;
4. tested deletion/correction procedure;
5. direct-marketing assessment for the recruitment method;
6. named operator and incident/complaint route;
7. structural confirmation of no payment, purchase, vendor contact or software
   provisioning.

This gate does not require a participant to purchase anything. It does not
authorize outreach; each external message still needs its own applicable
permission and recipient basis.

`commercial-readiness-v1` enforces control-specific evidence types at Gate A:
the data-role/ODPC record requires `professional_review`; deletion/correction
requires `test_receipt` or `professional_review`; direct-marketing requires
`authoritative_source` or `professional_review`; and the no-commerce boundary
requires `test_receipt`. Consent, privacy-notice and incident-route procedures
may use a reviewed `internal_procedure` or `professional_review`. These labels
describe the evidence record; they do not establish legal clearance.
The report snapshot binds the independent registered verifier identity, and a
`professional_review` record must name that verifier. Registration as a local
verifier is not evidence of legal, privacy or tax qualification; the reviewed
source must separately establish the reviewer's applicable credentials and
scope.

### Gate B — paid fixed-fee advisory service

Gate A plus:

1. business-structure and registration review;
2. KRA PIN, income-tax, VAT and eTIMS applicability review by a Kenyan tax
   professional;
3. customer terms, scope, price, currency, deliverable, correction opportunity,
   cancellation, refund and complaint procedure;
4. invoice and immutable financial-journal procedure;
5. merchant approval from a payment provider for the exact business model;
6. card/payment data kept with the authorized provider rather than AEAN;
7. sanctions, country and customer-eligibility procedure for cross-border sales;
8. contribution-margin calculation including payment fees, refunds, tax and
   operator time.

Gate B permits only AEAN's own fixed-fee service after human authorization. It
does not permit software resale, customer-fund custody or vendor settlement.

### Gate C — multi-vendor marketplace commerce

Gate B plus:

1. executed vendor agreements and product-specific distribution/resale rights;
2. legal classification of AEAN's money flow and written payment-provider
   approval for a marketplace/payment-facilitator model;
3. confirmation whether CBK authorization or another regulated arrangement is
   required;
4. seller identity/KYB, sanctions and fraud controls;
5. segregated ledger, double-entry journals, reconciliation and reserve policy;
6. entitlement, license, fulfillment and revocation records;
7. marketplace terms allocating tax, refunds, chargebacks, support, IP and data
   responsibilities;
8. tested duplicate-payment, refund, dispute and failed-settlement recovery;
9. cross-border transfer assessment and written processor/vendor data terms;
10. independent security and legal review before production.

AEAN remains below Gate C. Its current settlement records are internal
candidates with `payment_executed: false` and do not prove payment capability.

## Enforceable engineering decision

`commercial-readiness-v1` records evidence-backed control reviews and evaluates
the three gates. A passing record means only that the required documents are
present and current. Its outputs must always retain:

```json
{
  "readiness_only": true,
  "authority_granted": false,
  "payment_authorized": false,
  "legal_clearance": false,
  "pilot_execution_authorized": false
}
```

The kernel, human approval, provider approval and applicable law remain
independent. A web page, model answer, repeated source or passing software test
cannot turn a missing legal determination into authorization.

Operator usage:

```powershell
$env:PYTHONPATH='.'
python -m scripts.commercial_readiness record --db data/kernel-beta.sqlite --venture 1 --record control.json --idempotency-key control-001
python -m scripts.commercial_readiness assess --db data/kernel-beta.sqlite --venture 1 --stage research_pilot
python -m scripts.commercial_readiness review --db data/kernel-beta.sqlite --venture 1 --stage research_pilot --decision approved --expected-snapshot-hash <current-hash> --reviewed-by operator --notes "Documentation review only" --idempotency-key gate-a-review-001
python -m scripts.commercial_readiness list --db data/kernel-beta.sqlite --venture 1
```

The review command is fail closed: every control must first be current and
satisfied, and the operator must supply the exact current snapshot hash. The
decision is append-only and idempotent. Any corrected, expired or unavailable
evidence makes the latest review stale. Approval remains documentation review
only and cannot establish participant consent or authorize execution. See
`docs/53_RESEARCH_PILOT_GATE_A_RUNBOOK.md` for the operator procedure.

## Unresolved questions requiring professionals or providers

- Exact Kenyan business form and county permits for the chosen operation.
- Income-tax, VAT, eTIMS, withholding and invoice treatment for domestic and
  exported advisory services.
- ODPC registration category, exemption status and controller/processor roles.
- Contract and consumer-law treatment for Kenyan and foreign business buyers.
- US state sales-tax nexus and other destination-country obligations.
- Whether a provider will approve the eventual marketplace money flow and what
  reserves, chargeback liability or settlement restrictions apply.
- Whether each vendor permits referral, onboarding, resale or procurement on a
  customer's behalf.

Until these are answered for the actual facts, AEAN may research and prepare
operator-reviewed documents but must not represent itself as legally cleared for
paid marketplace commerce.
