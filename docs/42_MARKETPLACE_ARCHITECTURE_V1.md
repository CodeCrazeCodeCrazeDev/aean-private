# D07 — AEAN universal marketplace architecture v1

**Status:** as-built/target contract; catalog, comparison and internal order
prototypes exist, but direct commerce and production qualification do not.  
**Machine contract:** `audit/marketplace_architecture_v1.json`  
**Verifier:** `scripts/marketplace_architecture.py`  
**Authority:** zero new spending; no purchase, payment, refund, subscription,
entitlement, provisioning or third-party execution is authorized.

## 1. Architecture decision

Build the marketplace as a **Brain-independent modular monolith**. Preserve the
existing package, search, comparison, quote, order, dispute, settlement,
connector and audit components. Add missing commercial modules behind typed
interfaces only when customer demand, commercial rights, provider eligibility
and security evidence justify them.

The AEAN Brain may propose search terms, comparisons and bounded actions. It
must never be required for authentication, customer data access, order history,
payment records, existing subscriptions, entitlements or core marketplace
availability. It cannot authorize purchases, post financial journal entries or
grant entitlements.

```text
Buyer organization                         Vendor organization
 identity / roles                             intake / verification
        |                                              |
        +---------------- Catalog ---------------------+
                       Product
                           |
                    immutable version
                           |
               capability + evidence records
                           |
        Offer (seller/payee/price/rights/effective time)
                           |
 Requirements -> Search -> Compare -> Human review
                           |
                         Quote
                           |
              Buyer + kernel authorization
                           |
                     Purchase/work order
                           |
       Fulfillment receipt -> acceptance -> dispute
                           |
                  settlement/refund candidate
                           |
        [future independent payment + journal system]

 Brain/research services are advisory sidecars, never the record of money,
 identity, entitlement or authority.
```

## 2. Module map

The contract covers all 25 mandate modules.

| Module | Current implementation | Honest status |
|---|---|---|
| Identity and access | `identity`, `org_identity`, `role_policy` | partial; directory/policy are not managed auth |
| Buyer organizations | `org_identity`, `role_policy` | partial; no production tenant lifecycle |
| Developer/vendor registration | `onboarding_records`, `onboarding` | partial operator-maintained intake |
| Vendor verification | onboarding + commercial-readiness evidence | partial; no qualified due diligence |
| Product catalog | `package_registry` | implemented local prototype |
| Product classification | package metadata/search | partial; no governed taxonomy |
| Capability registry | packages + software-selection claims | partial; assertions remain distinct from verification |
| Pricing and offers | `software_selection`, `quotes` | partial; product/offer separated |
| Compatibility | selection + connector contracts | partial; no live environment inspection |
| Search/discovery | `package_search` | deterministic prototype; advisory only |
| Product comparison | `software_selection` | bounded prototype; synthetic qualification only |
| Evidence recommendation | selection + evidence review | partial; purchase remains separate |
| Order management | `work_orders`, `outcome_orders` | partial; two state models need projection |
| Payment orchestration | `settlement`, outcome-order candidates | candidate only; money movement structurally false |
| Financial ledger | `financial_journal` + operator CLI | local balanced, immutable and reconcilable prototype; no live provider or payment execution |
| Subscription management | `entitlements` + operator CLI | local lifecycle prototype; no billing, proration, provider reconciliation or automatic renewal |
| Licensing/entitlements | `entitlements` + Kernel tables | local lifecycle and effective-access prototype; no live vendor adapter or credentials |
| Provisioning/fulfillment | connector/order/entitlement records | verified receipt recording only; live execution disabled |
| Connector management | `connectors`, `connector_sdk` | local lifecycle/sandbox prototype |
| Reviews/reputation | `review_intake`, `package_reputation` | evidence/counters only; no universal score |
| Disputes | `disputes`, `work_orders` | internal prototype; refunds not executed |
| Audit/compliance | `audit_emit`, kernel, readiness gates | partial |
| Monitoring/observability | `metrics`, `controls` | offline partial implementation |
| Analytics/reporting | metrics + reputation projections | partial derived reporting |
| Customer support | commercial support events, review queue, orders | partial; capacity/SLA unmeasured |

Commercial and production gaps remain explicit. The local entitlement tables
do not establish a vendor relationship, payment, provider-side grant, customer
benefit, tenant isolation or production readiness.

## 3. Commerce data model

The canonical model contains 27 entities:

```text
Identity:     Organization, User, Membership
Supply:       Vendor, VerificationRecord, Product, ProductVersion,
              ProductCategory, Capability
Commercial:   Offer, Price, Currency, CommercialAgreement, Subscription,
              PurchaseOrder, PaymentReference, Refund
Access:       Entitlement, License
Delivery:     Integration, Connector, FulfillmentEvent
Control:      AuditEvent, FinancialJournal
Decision:     CustomerRequirement, Recommendation, EvidenceRecord
```

Required separations:

- `Product` is the stable item; `ProductVersion` is an immutable contract;
  `Offer` states who sells what version under which terms.
- A `Vendor` is not necessarily the `PaymentRecipient` named by an agreement.
- `Price` preserves currency, minor-unit precision, period, effective-from and
  effective-until. Updating a price appends history rather than rewriting it.
- `CommercialAgreement` is the authority source for resale, referral,
  provisioning and settlement rights. A catalog listing is not an agreement.
- `Recommendation` is an evidence-bound decision artifact, not a purchase.
- `PaymentReference` and `FinancialJournal` belong to the financial control
  plane, not cognitive memory.
- `Entitlement` is granted only from an authorized commercial and fulfillment
  event, never by a model answer.
- `EvidenceRecord` keeps provenance separate from verification and carries
  ownership, time, units, uncertainty, expiry and dependent conclusions.

The existing registries remain sources during the prototype. A future database
migration must introduce organization keys, foreign keys, immutable versions,
row-level isolation and balanced journal constraints transactionally. Bulk
merging the current JSON/JSONL/SQLite stores would create false consistency.

## 4. Product categories and type contracts

The architecture can represent SaaS, desktop and mobile software, developer
tools, APIs, AI applications, AI agents, workflow automations, cloud
infrastructure, data products, enterprise software, cybersecurity services,
business productivity software and specialized digital services.

That is extensibility, not a launch plan. Initial scope is limited to **SaaS,
AI applications and business-productivity software** for the software-selection
service. Even this scope remains a hypothesis until a consenting customer
outcome exists.

Type-specific required contracts:

- **SaaS:** billing/seat basis, data regions, DPA/security evidence,
  cancellation/export terms and availability basis. Fulfillment is a verified
  entitlement or vendor invitation after authorization.
- **API:** endpoint/version, authentication, rate limits, metering, data policy,
  SLA and deprecation. Credentials require separate secrets infrastructure.
- **Downloadable application:** platform, publisher signature, artifact hash,
  license, update channel and supply-chain evidence. Download is not execution;
  arbitrary code stays outside identity and financial trust zones.
- **AI agent:** model/provider version, tools, permissions, data and memory
  boundaries, evaluation scope, cost limit, escalation and kill switch. Agent
  execution requires an isolated runtime and kernel authority envelope; it is
  currently unauthorized.

## 5. Command and query interfaces

Every command has organization/venture ownership, actor, versioned input,
request hash and—where it can mutate state—an idempotency key. Protected actions
also require current consent, permission, approval and budget.

| Interface | Mode | Authority boundary |
|---|---|---|
| Catalog read | query | only listed/eligible versions in caller scope |
| Create requirements | command | creates buyer-owned input only |
| Search | query | advisory snapshot-bound candidates |
| Compare | command | returns review-pending result or abstention; no purchase |
| Review recommendation | command | quality review is not purchase authority |
| Issue quote | command | immutable and expiring; does not charge |
| Authorize order | command | requires buyer and kernel authority |
| Record delivery | command | assertion remains pending acceptance |
| Review acceptance | command | may create a candidate, not a payment |
| Open dispute | command | contains work; never auto-refunds |
| Create settlement candidate | command | `payment_executed=false` by contract |
| Replay order | query | frozen local reconstruction; no external action |

External APIs should expose opaque IDs and typed error codes, not internal model
prompts. Queries should state snapshot/effective time. Commands should reject an
idempotency-key reuse when the request hash differs.

## 6. Integration strategy

1. Keep the current modular monolith and independent kernel.
2. Add read-only projections across package, offer, quote, order, fulfillment,
   dispute and candidate-settlement records before changing write paths.
3. Introduce an organization/ownership adapter at every boundary.
4. Preserve immutable product and offer versions; never rewrite historical
   orders when a listing changes.
5. Connect providers only through named adapters with current authorization,
   idempotency, cancellation, receipt capture and reconciliation.
6. Run connectors in a trust zone separate from identity and finance. Do not
   execute marketplace-supplied code in the main process.
7. Keep AI/research services optional: a deterministic baseline must still
   provide catalog, order, support and audit access when models fail.
8. Migrate to PostgreSQL/object storage/job processing only when multi-user
   evidence justifies it; do not introduce microservices or distributed
   consensus by default.

## 7. Billing and financial boundary

Current billing capabilities are deliberately **off**:

- no live payment execution;
- no live refund execution;
- no direct multi-vendor settlement;
- no subscription billing;
- no qualified tax calculation.

The local FinancialJournal now enforces integer minor units, balanced entries,
open posting periods, scoped authorization, reserve floors, immutable postings,
correction by reversal and synthetic provider-record matching. This closes the
implementation absence, not the commercial gate: no provider is connected and
no statement, payment, accounting policy or role separation has independent
production qualification.

Before enabling money movement, AEAN must have an executed commercial agreement,
verified merchant/provider eligibility, currency-minor-unit precision,
payload-bound approval, atomic reservation, idempotent provider request,
provider receipt, balanced immutable journal, provider-statement reconciliation,
refund/dispute controls and incident recovery. A successful HTTP response is not
financial reconciliation, and reconciliation is not customer benefit.

## 8. Security controls

The machine contract includes all 11 mandate threats:

| Threat | Required controls | Current state |
|---|---|---|
| Malicious listing | unverified default, versioned evidence, review, suspension | partial |
| Supply-chain attack | signatures/hashes, SBOM, sandbox, version pin, isolation | design only |
| Unauthorized provisioning | order + kernel authorization, idempotency, receipt | partial |
| Credential theft | managed secrets, least privilege, rotation, access audit | design only |
| API abuse | tenant auth, rate limits, budgets, anomaly detection, revocation | design only |
| Prompt injection | untrusted-content boundary, typed tools, policy outside model | partial |
| Fraudulent product | vendor/claim verification, counterevidence, disputes | partial |
| Payment manipulation | payee separation, exact approval, double entry, reconcile | design only |
| Cross-tenant disclosure | ownership on read/write, deny default, isolation tests | partial |
| Model-generated malicious instruction | proposals are not authority; kernel gate | partial |
| Unauthorized agent execution | isolated runtime, narrow envelope, limits, kill switch | design only |

Security design is not security qualification. Independent threat testing,
secrets review, restore drills, provider failure tests and cross-tenant cases are
required before production.

## 9. Evidence-gated rollout

1. Keep the current software-selection comparison as the only pilot candidate.
2. Recruit one consenting owner and compare AEAN-assisted versus human review on
   the identical evidence; keep purchasing manual and spending zero.
3. Measure correctness, unsupported claims, abstention, time, human minutes,
   chosen-software outcome, onboarding effort and delayed problems.
4. If the service creates value, qualify organization identity and catalog
   operations. Do not add payments.
5. Retain the local double-entry journal and read-only synthetic reconciliation
   prototype. Only after agreements and provider/legal/security evidence,
   qualify a provider adapter and independent accounting/reconciliation process.
6. Retain the local subscription, entitlement and provisioning state machine as
   a non-commercial prototype. Connect a provider only when an actual validated
   offer requires it and commercial, identity, isolation and reconciliation
   gates have independently passed.

## 10. Verification and verdict

```powershell
$env:PYTHONPATH='.'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python scripts/marketplace_architecture.py verify
python -m pytest tests/test_marketplace_architecture.py -q -p no:cacheprovider
```

The verifier proves structural coverage and prevents missing modules, fake
implementations, commerce-boundary collapse, Brain financial authority and
unsafe universal launch from being recorded as a valid D07 contract. It does
not prove market demand, production reliability or legal/commercial authority.

**Decision:** retain the evidence-first discovery/selection service and the
existing internal commerce state machines. Do not activate multi-vendor
payments, subscriptions, entitlements, provisioning or agent execution.

## 11. Local organization boundary added

`tenant-access-v1` now provides the marketplace's canonical local organization,
membership, role, membership-expiry, action-policy and venture-ownership
records in the Kernel database. Protected actions on an owned venture require
both ordinary Kernel permission and a current same-organization tenant
decision. A released venture remains denied and cannot be rebound or fall back
to legacy access. See `docs/72_TENANT_ACCESS_V1.md`.

This advances the identity and buyer-organization modules from informational
directories to an enforced local prototype. It does **not** qualify customer or
vendor accounts: principal names are still unauthenticated aliases, legacy
query paths are not all guarded, and managed sessions, account recovery,
production row-level security and independent isolation testing are absent.
Direct commerce and every production launch flag therefore remain false.

Two query migrations now guard entitlement, financial, outcome-order,
software-selection, approval, authorization and cockpit marketplace-aggregate
reads with explicit principals and metadata-only access events. Approval and
authorization mutations also enforce exact tenant policies. The executable
inventory now pins 23 direct sensitive reads, four guarded delegations and 11
actions, while reporting 163 expanded-inventory database surfaces without a
directly visible guard. `tenant-contacts-v1` explicitly binds the separate PII
store to a canonical venture without copying PII into the Kernel and wires the
contact-facing commands. This partial result reduces exposure but does not
change the production or commerce decision. See
`docs/73_TENANT_DATA_SURFACE_V1.md` and `docs/74_TENANT_CONTACTS_V1.md`.

## 12. Research evidence and Brain fault boundary

`tenant-research-evidence-v1` now carries the acting principal through the
marketplace's evidence dependencies: artifact/report reads and writes, frozen
evidence snapshots, corrections, deletions, memory, research hypotheses and
derived exports. Missing, foreign and revoked principals fail closed in the
fresh organization-A/organization-B cases. The `aean` package also loads its
public components lazily, so importing deterministic outcome-package,
outcome-order and marketplace modules does not require Torch or initialize the
experimental Brain.

This verifies a local import boundary and selected application-layer tenant
checks; it does not prove process/host fault isolation, production uptime or
complete query isolation. The current inventory still reports 151 of 308
candidate surfaces without a directly visible guard, and managed identity,
RLS, backups, payment authority and independent security qualification remain
absent. All commerce and production launch flags remain false. See
`docs/75_TENANT_RESEARCH_EVIDENCE_V1.md`.
