# D11 — AEAN security, governance and compliance v1

**Status:** control architecture and evidence-readiness specification; not legal
or tax advice, provider approval, production security qualification or authority
to transact.  
**Machine contract:** `audit/security_governance_compliance_v1.json`  
**Verifier:** `scripts/security_governance_compliance.py`  
**Current operating stage:** local research preparation below Gate A; zero new
spending and no external action.

## 1. Security decision

AEAN treats every model, worker, outside source, vendor listing and provider
response as untrusted with respect to authority. They may supply data or propose
an action. Only an applicable human authorization through the independent
kernel may permit a protected action.

```text
untrusted input/model/worker
          |
          v
 typed proposal + evidence + exact payload hash
          |
          v
 human review ---- deny/revoke/expire
          |
          v
 independent kernel
 ownership | consent | permission | dependency | budget | idempotency
          |
          v
 isolated named provider ---- receipt / unknown effect
          |
          v
 reconciliation + outcome evidence + incident/reopen path
```

No passing compliance checklist grants legal authority. No software test grants
provider eligibility. No settlement or refund candidate moves money.

## 2. Authority and protected actions

The kernel must deny by default, enforce least privilege, bind approval to the
payload hash, recheck permission/consent/ownership/dependencies at execution,
reserve budget, support cancellation, reject unsafe idempotency reuse and
produce an execution receipt. Authority expires and can be revoked.

All eleven mandate actions require both human approval and kernel authorization:

1. spending money;
2. entering contracts;
3. creating paid subscriptions;
4. issuing refunds;
5. accessing sensitive customer data;
6. granting software permissions;
7. deploying production changes;
8. publishing customer communications;
9. modifying financial records;
10. sharing data with vendors;
11. executing third-party software.

Some local prototypes enforce parts of these controls. Financial postings now
have a bounded local double-entry implementation, but paid subscriptions,
provider execution and production financial qualification remain disabled.
Nothing in this document authorizes an external transaction.

## 3. Financial integrity

| Control | Current status | Live-commerce requirement |
|---|---|---|
| Double-entry accounting | local prototype | balanced integer-minor-unit journal with posting periods and reversal |
| Immutable financial journal | local prototype | SQLite immutability triggers plus Kernel audit chain; production separation absent |
| Provider transaction reconciliation | synthetic prototype | operator-recorded statement input, three-way match and exception queue; no live connector |
| Refund workflow | record/candidate only | payment-bound amount, approval, idempotency and provider receipt |
| Idempotency keys | prototype implemented | scope + request hash + unknown-effect reconciliation |
| Currency precision | partial | ISO currency, minor units/exact decimal, period, no implicit FX |
| Cash-reserve constraints | partial assumptions | available cash minus obligations/refund/chargeback reserve |
| Spending limits | kernel prototype | atomic venture/task reservation and actual-cost reconciliation |
| Human approval thresholds | single-operator prototype | separation thresholds required for production finance |
| Financial event auditability | partial | source, actor, time, ownership, immutable receipt and replay |

All ten are mandatory before live commerce. The Kernel event chain remains
audit evidence rather than accounting by itself. `financial_journal.py` adds
the separate double-entry semantics; `commercial.py` still records evidence
and `settlement.py` still records instructions. None is a bank/provider ledger
or proof of money movement.

Required future money flow:

```text
executed agreement -> buyer authorization -> budget reservation
-> provider request -> provider receipt -> balanced journal entries
-> provider statement reconciliation -> exception/refund/dispute handling
-> customer outcome
```

A timeout after provider submission becomes `unknown_effect`, stops automated
retry and requires reconciliation.

## 4. Marketplace threat model

| Threat | Core controls | Honest state |
|---|---|---|
| Malicious vendor listing | unverified default, versioned evidence, review, suspension | partial |
| Supply-chain attack | publisher/signature/hash, SBOM, sandbox, version pin, isolation | design only |
| Unauthorized provisioning | order, current consent, kernel, idempotency, receipt | partial; execution off |
| Credential theft | secret store target, redaction, least privilege, rotation, audit | design only |
| API abuse | tenant auth, quotas/rates, budgets, alerts, revocation | design only |
| Prompt injection | outside content untrusted, quarantine, typed tools, policy outside model | partial |
| Fraudulent product | vendor/claim verification, counterevidence, dispute/suspension | partial |
| Payment manipulation | vendor/payee separation, exact approval, journal/reconciliation | design only |
| Cross-tenant disclosure | ownership at read/write, deny default, clearance, isolation tests | partial |
| Model malicious instruction | proposal-only output, grounding, kernel, approval, receipt | partial |
| Unauthorized agent execution | shrinking envelope, ownership, limits, termination | design only |

Every threat has a reproducible validation plan in the machine contract. Current
unit tests and synthetic cases are not an independent penetration test.

## 5. Privacy lifecycle

Privacy is an end-to-end dependency, not a prompt-redaction feature:

1. document purpose, controller/processor role and jurisdiction;
2. retain proof of scoped consent, expiry and withdrawal method where consent is
   the basis;
3. minimize direct identifiers using aliases, private storage and redaction;
4. enforce ownership, clearance and least privilege;
5. attach retention/expiry and prevent stale evidence authorizing new action;
6. append corrections and invalidate/reopen dependents;
7. stop new processing on withdrawal/restriction;
8. delete supported content and retain only necessary auditable tombstones;
9. propagate access/deletion/correction to summaries and conclusions;
10. block cross-border/vendor sharing until processor and transfer evidence is
    applicable;
11. provide an incident and complaint route.

Deletion must be honest: supported live records can be cleared and dependents
cancelled, but AEAN must not claim erasure from terminal history, independent
exports, OS storage or backups it cannot control. This limitation must appear in
the user-facing procedure.

## 6. Trust zones and fault isolation

```text
Public edge
   -> Application/control plane (kernel)
       -> Experimental AI/research (no authority, redacted data)
       -> Connector execution zone (future isolated runtime)
       -> Identity/secrets zone (future managed IAM/secrets)
       -> Financial-records zone (future independent journal/reconciler)
```

The experimental AI zone cannot directly reach secrets or financial records.
Connector/agent code must never run inside identity or financial infrastructure.
The current connector registry describes contracts and sandbox evidence; it is
not the future isolated execution environment.

The marketplace must continue to expose authentication, existing order/payment/
subscription/entitlement records and customer data access when the Brain is
unavailable. Several of those production modules do not exist yet, so this is a
required target property, not a current availability claim.

## 7. Kenya and international compliance

The existing source review in
`docs/29_KENYA_INTERNATIONAL_COMPLIANCE_V1.md` remains the legal evidence map.
The D11 contract covers eleven activity-specific domains:

- Kenyan business registration and permits;
- KRA PIN, income tax, VAT/eTIMS, withholding and exported-service treatment;
- customer invoicing;
- consumer/remote-agreement disclosures, correction, cancellation and refunds;
- international payment classification and permitted money flow;
- exact merchant/provider eligibility;
- vendor referral, procurement, onboarding and resale rights;
- digital-service classification;
- ODPC registration/role, lawful basis, rights, DPIA/transfers and processors;
- cross-border contracts, tax, privacy, sanctions and dispute forum;
- US outreach, state sales-tax nexus, privacy/consumer and contract issues.

Public guidance supports the need for these reviews. It does not resolve them
for AEAN's actual facts. A Kenyan tax/legal professional and the applicable
payment/data/software providers must supply the missing determinations.

## 8. Commercial readiness stages

The stages are cumulative and evidence-readiness only.

### Gate A — zero-spend research pilot

Requires scoped consent/withdrawal, data-role/ODPC assessment, privacy notice,
tested correction/deletion, recruitment-method review, incident/complaint route
and structural proof of no commerce/provisioning. It still does not authorize
outreach; each message needs its own basis and approval.

### Gate B — AEAN's paid fixed-fee advisory service

Gate A plus business/tax review, customer terms, invoicing/journal procedure,
merchant approval for the exact service, provider-hosted payment data,
cross-border eligibility and contribution margin. This would not authorize
software resale or vendor settlement.

### Gate C — multi-vendor marketplace

Gate B plus vendor agreements/resale rights, marketplace-provider approval,
money-flow legal classification, KYB/fraud/sanctions, double-entry
reconciliation/reserves, entitlement/fulfillment records, marketplace terms,
settlement/refund/dispute recovery, cross-border data terms and independent
security/legal review.

All stage outputs structurally retain:

```json
{"authority_granted": false, "payment_authorized": false, "legal_clearance": false}
```

Actual authority remains a later human/kernel/provider/legal decision.

## 9. Resilience and incident response

Current logging, metrics and rollback helpers are partial. The following remain
required:

- structured secret-safe logs and actionable observability;
- tenant-aware rate limiting and abuse controls;
- encrypted versioned backups with an inventory;
- isolated restore drills measuring approved recovery point/time objectives;
- disaster-recovery scenarios, dependencies and runbooks;
- versioned, transactional, rollback-capable migrations;
- full-service rollback, not merely a local pointer or one provider adapter;
- an incident function that can detect, triage, contain, preserve evidence,
  reconcile, recover, review, close and reopen on late harm.

The private Git remote is source-code redundancy, not a database/object backup.
Simulator snapshot/restore tests are not business-data recovery evidence.

## 10. Current gaps and stop conditions

Ten gaps remain, including critical technical gaps in production IAM/tenant
isolation, managed secrets, production-separated and live-provider financial
reconciliation, disaster recovery, and isolated connector/agent execution.
Legal/tax/data-role/provider decisions and real-pilot privacy/support evidence
are also absent.

Stop paid or marketplace progression if any required control is missing,
expired, contradicted, legally unresolved, provider-rejected, unreconciled or
untested. A permission/privacy breach, unknown financial effect, cross-tenant
exposure or failed restore is a demotion/containment event, not a warning.

## 11. Verification

```powershell
$env:PYTHONPATH='.'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python scripts/security_governance_compliance.py verify
python -m pytest tests/test_security_governance_compliance.py -q -p no:cacheprovider
```

The verifier enforces all protected actions, financial controls, threats,
privacy controls, trust zones, legal domains, resilience controls and cumulative
commercial stages. It deliberately fails if software is presented as legal
clearance or any current production/payment qualification becomes true.

**Decision:** keep AEAN below Gate A until the pilot privacy/role evidence is
complete. Keep all paid and marketplace commerce disabled until the missing
financial, provider, security, resilience and qualified compliance evidence is
independently established.

## 12. Tenant-access control result

The Kernel now enforces a local organization boundary for protected actions on
owned ventures. Active organization state, active and unexpired membership,
exact action policy and minimum role level are checked after the normal Kernel
permission check. Tool calls recheck that decision under the reservation lock
and preserve a flagged receipt if access changes while an effect is running.
Organization suspension, membership revocation and released ownership fail
closed on the next check.

The focused synthetic suite passes foreign-member, missing-policy,
insufficient-role, expiry, revocation, suspension, last-owner, ownership-hijack,
strict-mode and execution-race cases. This is application-layer evidence, not
production IAM assurance. Local aliases are not authenticated identities;
secure sessions, MFA/recovery, complete read/search/export coverage, production
RLS and an independent isolation assessment are still missing. SGC-01 remains
critical and `multi_tenant_isolation_qualified` remains false.

The subsequent `tenant-data-surface-v1` migrations now enforce and audit
explicit reader principals for entitlement, finance, outcome-order, software-
selection, approval, authorization and marketplace-aggregate records. Approval
and authorization control-plane mutations also require exact tenant policy.
Fresh two-organization fixtures deny missing, unknown, foreign and revoked
readers, filter cockpit aggregates and block foreign approval/revocation.
`tenant-contacts-v1` additionally binds private contact labels to canonical
owned ventures without copying PII and gates import, inbound, outreach and
operator-report contact paths. The expanded static inventory recognizes
instance venture identifiers, finds 245 candidate surfaces and 163 without a
directly visible guard. Because the scanner over-approximates and does not prove
control-flow dominance—and because the remaining count is nonzero—the
production isolation decision remains false.

## 13. Research/evidence tenant enforcement

The research/evidence migration adds exact tenant policies for research read,
write, correction, deletion and export. Kernel artifacts, reports, evidence
bundles and snapshots; memory and dependency invalidation; and research
contracts, hypotheses, attacks, policy outcomes and synthesis now reauthorize
the acting principal. Fresh synthetic cases reject missing, foreign and
revoked principals, prevent cross-venture correction/deletion and report
linking, and retain only metadata in access events. Report verification and
commit paths use the real reviewer/agent identity rather than a synthetic
global actor.

This reduces SGC-01 and SGC-07 exposure but closes neither finding. The static
inventory reports 151 of 308 candidate surfaces without a directly visible
guard; backup copies, cached exports, analytics and lifecycle projections are
not completely qualified. Managed authentication, sessions/recovery,
production RLS/object authorization, secret management and independent tenant
testing remain absent. `multi_tenant_isolation_qualified` therefore remains
false. See `docs/75_TENANT_RESEARCH_EVIDENCE_V1.md`.
