# D02 — software-marketplace opportunity evidence v1

Date checked: 2026-11-13. Status: current public-source research; customer pain
and willingness to pay remain unverified. This document is not a market-size or
product-market-fit claim.

The first-party capability claims were rechecked on 2026-11-13. AWS still
documents private offers, consolidated account billing, purchasing controls and
subscription management; Microsoft still documents public/private offers,
RBAC and its enterprise-workflow integration limitation; Google still documents
multi-type listings, private offers, consolidated billing and private-marketplace
governance. Shopify still requires platform billing for ordinary App Store
charges. Capterra and G2 still expose broad comparison/review/advisor surfaces,
while Tropic and Vendr still document supplier, contract, procurement and
renewal workflows. The Salesforce partner page was interactive/partially
blocked during recheck; current official Salesforce installation guidance still
states that publicly listed AppExchange applications receive periodic security
review. This access limitation is retained rather than guessed around.

## Research question

Is there a narrow, defensible entry market for an evidence-first software
selection and guided-onboarding service, despite mature cloud, platform-app,
review/discovery and enterprise-procurement marketplaces?

## Method and evidence boundary

This pass used current first-party documentation and product pages. Platform
descriptions are observed public documentation; savings, ROI and quality claims
made by vendors are `reported_by_source`, not independently verified. No
customer interviews, purchases, vendor contracts or legal opinions were
performed. Failed or absent customer research is retained as missing evidence,
not converted to a zero score.

## Existing systems — verified facts and bounded inferences

| System | Documented capability | What this rules out | Possible remaining gap (inference, not fact) |
|---|---|---|---|
| AWS Marketplace | Public/private offers, custom price and EULA terms, consolidated AWS billing, predefined deployment experiences, private catalogs, IAM controls and software requests. [AWS purchasing FAQ](https://aws.amazon.com/marketplace/resources/faqs), [AWS Private Marketplace](https://aws.amazon.com/marketplace/features/private-marketplace) | AEAN cannot claim that cloud software lacks an Amazon-like marketplace, consolidated procurement or governed catalogs. | A cloud-account-centric marketplace may not solve cross-platform selection for a very small business without an AWS procurement function. This requires interviews. |
| Microsoft Marketplace | Public and private offers, plans, RBAC-governed purchase, Azure-commitment treatment, consolidated invoicing, private catalogs and cost management. Microsoft explicitly says Marketplace currently lacks out-of-the-box integration with enterprise procurement/workflow systems. [Purchasing overview](https://learn.microsoft.com/en-us/marketplace/purchasing-overview), [procurement overview](https://learn.microsoft.com/en-us/marketplace/procurement-overview), [procurement playbook](https://learn.microsoft.com/en-us/marketplace/marketplace-procurement-technical-playbook) | AEAN cannot claim that enterprise cloud procurement, negotiated offers, AI-agent listings or consolidated invoices are absent. | Cross-system requirement capture and workflow integration are documented seams, but Microsoft positions this for enterprise Azure buyers—not evidence that small firms will pay AEAN. |
| Google Cloud Marketplace | SaaS, VM, Kubernetes, data, AI-agent and professional-service listings; subscriptions, usage and custom pricing; private offers require a Cloud Billing account and supported listed products. [Partner documentation](https://docs.cloud.google.com/marketplace/docs/partners), [private offers](https://docs.cloud.google.com/marketplace/docs/offers/discover-private-offers) | AEAN cannot claim multi-type cloud commerce or private-offer purchasing is missing. | Cross-cloud and non-cloud products may fall outside the purchasing boundary. Whether that matters to an initial customer is unknown. |
| Salesforce AppExchange | Apps, components and consulting services for the Salesforce ecosystem; public listings require security review, and Salesforce advises testing an app in a sandbox before production installation. [Security review](https://partners.salesforce.com/s/education/appinnovators/Security_Review), [installation guidance](https://help.salesforce.com/s/articleView?id=000385226&language=en_US&type=1) | AEAN cannot claim that ecosystem-specific discovery, trust review or installation guidance is absent. | A neutral comparison spanning products outside Salesforce may be useful, but customers may prefer ecosystem-native trust and deployment. |
| Shopify App Store | More than 16,000 apps, categories, reviews, platform recommendations and a stated 100-checkpoint review; store rules require platform billing for app charges in the ordinary case. [Shopify App Store](https://apps.shopify.com/), [app requirements](https://shopify.dev/docs/apps/launch/shopify-app-store/app-store-requirements), [finding apps](https://help.shopify.com/en/manual/apps/finding-choosing-apps) | AEAN cannot claim that online retailers lack discovery, recommendations, reviews, quality gates or integrated app billing. | Merchants may still need requirement-specific comparison across overlapping apps and total-stack constraints. Public store breadth alone does not prove this pain is severe or payable. |
| Capterra and G2 | Broad discovery, reviews and side-by-side comparison; Capterra discloses paid featured placement separately from its product lists. [Capterra](https://www.capterra.com/), [Capterra comparison](https://www.capterra.com/compare/), [G2](https://www.g2.com/), [G2 comparison](https://www.g2.com/compare) | AEAN cannot claim broad cross-category software comparison and review evidence are absent. | A customer-specific, source-dated requirements audit and onboarding record differs from a generic comparison page; its incremental value is unmeasured. |
| Tropic and Vendr | Procurement intake, supplier/contract records, renewals, spend intelligence, negotiation support and AI-assisted workflows are already sold. Their savings/ROI claims are vendor claims, not independent evidence. [Tropic platform overview](https://help.tropicapp.io/hc/en-us/articles/30723517336475-Tropic-Platform-Overview), [Tropic product page](https://www.tropicapp.io/platform-overview), [Vendr renewals](https://www.vendr.com/renewals), [Vendr automation](https://www.vendr.com/procurement-automation) | AEAN cannot claim there is no software-procurement operating system or AI-assisted buying service. | These products appear oriented toward teams with material software spend. A low-cost, one-decision service for smaller firms is a hypothesis, not an established gap. |

## Precise opportunity hypothesis

The remaining hypothesis is narrower than “Amazon for software”:

> A small organization without a procurement team will pay for a fixed-scope,
> platform-neutral service that converts one operational problem, current stack,
> integrations and budget into a dated, evidence-bound comparison and optional
> guided onboarding, while the customer retains purchasing authority.

This is differentiated by case-specific requirements, provenance, correction
handling and an auditable recommendation—not by having the largest catalog or
processing the payment. Every part of the hypothesis after “will pay” remains
unverified.

## Competing entry markets

The following ratings are research priors, not measured scores. `Unknown` means
the required customer evidence is absent.

| Candidate | Pain | Willingness to pay | Competition | Acquisition | Integration complexity | Regulatory exposure | Capital | Repeat/expansion | Current decision |
|---|---|---|---|---|---|---|---|---|---|
| Small online businesses: cross-platform software selection | Plausible: large platform catalogs and overlapping apps | **Unknown** | High: platform stores, Capterra/G2, consultants | **Unknown**; prior outreach produced no replies, not a valid demand estimate | Medium; many SaaS products, heterogeneous stacks | Low–medium if advisory only; rises with data access or resale | Low for manual research | Plausible renewals and adjacent categories | Keep as one hypothesis; do not select yet |
| Professional-service firms: one workflow problem | Plausible: scheduling, CRM, billing and document workflows | **Unknown** | High: vertical SaaS and consultants | **Unknown** | Medium; existing client-data and compliance constraints | Medium; sector-dependent privacy/professional rules | Low for advisory research | Plausible if workflow inventory becomes recurring | Interview alongside online businesses |
| Small marketing agencies: AI-tool selection | Plausible: rapid product change and overlapping capabilities | **Unknown** | Very high and fast-moving | **Unknown** | Medium–high; client accounts, content and model terms | Medium; client data, IP and disclosure risk | Low for comparison; higher for testing | High tool churn, but also high self-service substitution | Test only if evidence freshness can be maintained |
| Developer API procurement | Plausible: pricing, limits, data terms and reliability are consequential | **Unknown** | High: cloud marketplaces and developer portals | Likely technically reachable, not measured | High; integration and load testing required | Medium–high for data/security and usage billing | Medium due technical evaluation effort | Strong usage/monitoring expansion if won | Defer until AEAN can test compatibility safely |
| Software integration for online retailers | Plausible: stores expose many app categories and stack interactions | **Unknown** | High: app partners and agencies | **Unknown** | High; production store changes and rollback | Medium; customer/order data and platform policies | Medium; manual delivery workload | Strong onboarding/support potential | Research after selection-only service is usable |

No candidate wins because willingness to pay, acquisition cost, delivery minutes,
customer outcome and repeat demand are missing for every row. Selecting the
initial market now would convert assumptions into fake precision.

## Zero-spend customer research required

Recruit at least three consenting participants in each of the first three
candidate groups before choosing an entry segment. Use the same interview and
task protocol:

1. Record the last real software decision, alternatives considered, time spent,
   mistakes, switching cost and delayed consequences.
2. Ask the participant to bring one current decision; do not manufacture a need.
3. Produce a manual comparison and ask for a purchase decision at the
   preregistered test prices: free, USD 29 research, USD 79 guided onboarding.
4. Record refusal and silence as outcomes, without interpreting silence as a
   reason.
5. Measure delivery minutes, evidence-review minutes, unsupported claims,
   customer acceptance, independent purchase, onboarding completion and 14/30
   day outcome.

Predeclare segment selection: advance only if one segment has at least two paid
commitments (payment may remain uncollected until an authorized rail exists), no
privacy/authority failure, zero unsupported consequential claims, median manual
delivery time compatible with positive contribution margin at the tested price,
and at least one completed customer-selected onboarding outcome. Otherwise keep
the market decision unresolved or reject the service.

## Current conclusion

Supported: substantial software marketplaces and procurement platforms already
exist; they cover discovery, governed catalogs, private offers, billing,
deployment, reviews, renewals and negotiation in different scopes.

Plausible but unverified: a platform-neutral, evidence-bound one-decision service
may serve small organizations below enterprise procurement platforms.

Rejected: “there is no Amazon for software” and “AEAN is the first AI software
procurement platform.”

Unresolved: customer pain severity, willingness to pay, acquisition channel,
delivery economics, preferred entry segment, legal obligations and repeat demand.

## Executable evidence contract

`audit/market_opportunity_v1.json` preserves the 13 source records, the blocked
Salesforce retrieval, seven market-system comparisons, five rejected broad
claims, five unverified gap hypotheses, five candidate segments and the matched
customer-research gate. `scripts/market_opportunity.py` verifies this document's
hash and refuses to convert provider documentation into independent customer or
market evidence.

```powershell
$env:PYTHONPATH='.'
python scripts/market_opportunity.py verify
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python -m pytest tests/test_market_opportunity.py -q -p no:cacheprovider
```

The current machine result is zero verified gaps, zero selected segments, zero
consenting interviews and zero real outcomes. Passing this verifier means the
research boundary is represented faithfully; it does not mean an opportunity
has been validated.
