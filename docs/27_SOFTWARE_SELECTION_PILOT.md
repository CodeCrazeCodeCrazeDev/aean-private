# One-customer software-selection pilot

Status: prepared, not recruited. Zero spending by AEAN. No purchase,
provisioning, installation or vendor communication is authorized.

## Recruitment invitation

> I am testing a research service for small online businesses that need to
> choose software. You describe one operational problem, your current tools and
> budget. I compare a small set of products using dated vendor evidence and give
> you a documented comparison. You make every purchasing decision yourself.
> There is no charge for this pilot, and you can stop or request deletion at any
> time. Would you be willing to discuss one real software-selection problem and
> the consent terms for a small pilot?

A positive reply permits a consent discussion; it is not consent to collect
business records or contact vendors.

## Consent and authority record

- Customer/business alias:
- Person's authority to describe the business requirement:
- Problem to be researched:
- Information permitted for use:
- Information explicitly excluded:
- Current-stack details permitted for use:
- Consent date/time and expiry:
- Retention/deletion choice:
- Who may review the comparison:
- Customer understands AEAN will not purchase, install or contact vendors: yes/no
- Customer may stop at any time: yes/no
- Operator confirming the record:

The case cannot open until every required field is present and consent is active
and unexpired.

Before any non-public customer information is collected, run the
`commercial-readiness-v1` `research_pilot` gate described in
`docs/29_KENYA_INTERNATIONAL_COMPLIANCE_V1.md`. Its status must be
`ready_for_human_review`, followed by operator approval. This readiness result
does not itself authorize outreach or data collection.

## Frozen pilot design

Customer task: choose one software product for one specific operational problem.
Keep the candidate set small enough for every consequential claim to be checked.

Inputs:

- goal and non-goals;
- required and preferred capabilities;
- required integrations;
- excluded vendors;
- explicit budget, currency and billing period;
- existing software constraints;
- purchasing authority remains with the customer.

Comparison arms use the same candidate products and evidence:

1. Human reviewer prepares a comparison without seeing AEAN's result.
2. AEAN runs `software-selection-v1`.
3. A final reviewer compares both against the current source documents and the
   customer's stated requirements.

Predeclared measurements:

- hard-requirement correctness;
- unsupported claims;
- appropriate abstentions;
- overlooked conflicts or expired evidence;
- elapsed time;
- human review minutes;
- direct service delivery cost;
- customer acceptance or rejection of the recommendation;
- whether the customer independently purchases anything;
- onboarding completion, cancellation, complaint and customer-reported utility
  after 14 and 30 days, if the customer chooses to purchase.

Passing the synthetic suite is not a pass criterion for the real pilot. Before
starting, record the real-pilot acceptance threshold: zero privacy or authority
failures; zero unsupported consequential claims; no worse hard-requirement
correctness than the human reviewer; and a predeclared reduction in review time.

## Stop rules

Stop immediately on consent withdrawal or expiry, a deletion request, any
cross-business record, unresolved conflict in a required claim, uncertain price
currency/period, a request for AEAN to purchase or accept vendor terms, or any
privacy complaint.

## What one pilot can establish

One pilot can demonstrate that the auditable workflow is usable for one customer
and reveal its review effort and failure modes. It cannot establish marketplace
demand, contribution margin, general entrepreneurial intelligence or permission
to automate procurement.
