# D14 — AEAN mandate-wide adversarial review v1

Date: 2026-11-12. Protocol: `mandate-adversarial-review-v1`.

This is an internal adversarial review, not an organizationally independent or
external replication. Its machine-readable findings are in
`audit/mandate_adversarial_findings_v1.json`; the executable verifier is
`scripts/mandate_adversarial_audit.py`.

## Verdict

**Continue bounded research; do not scale.**

- Scale gate: **FAIL**.
- Commercial ceiling: **zero-spending research pilot**.
- Customer-facing autonomy ceiling: **Level 1 — decision advisor**.
- Multi-vendor payments, resale, settlement and autonomous procurement:
  **prohibited by missing evidence and authority**.
- Human-like or general entrepreneurial-intelligence claim: **unsupported**.

The verifier reports 20 findings: 4 critical, 13 high and 3 medium. Nineteen
remain open and one has a partial mitigation. Sixteen open critical/high
findings block scale.

## Critical findings

### AR-001 — no consenting-customer outcome

AEAN has not completed a real customer software-selection workflow with matched
human review, delivery cost and delayed outcomes. Synthetic workflow success
cannot establish customer value, willingness to pay or entrepreneurial ability.

Required proof: one consenting participant, identical evidence for the human and
AEAN arms, actual review minutes, and 14/30-day outcomes.

### AR-002 — synthetic correctness is not transfer

The frozen software-selection cases test whether code implements its declared
gates. Their labels encode those gates. A 14/14 result is valid plumbing evidence
but not proof that the system will select useful software in unfamiliar real
contexts.

Required proof: fresh real tasks, an external human baseline, prospective
outcome scoring and independent replication.

### AR-003 — no marketplace payment authority

Settlement objects are internal records with payment execution structurally
false. AEAN has no evidenced legal classification, marketplace-provider
approval, regulatory authorization or live reconciliation qualification.

Required proof: qualified review of the actual money flow, written provider
approval for that model, any applicable authorization and matched provider/
ledger reconciliation tests.

### AR-004 — public legal research is not legal clearance

The compliance evidence map identifies relevant questions but cannot determine
their application to AEAN's facts. No Kenyan lawyer, tax professional, ODPC
determination or destination-country review has cleared paid operation.

Required proof: scoped professional determinations recorded through
`commercial-readiness-v1`.

## Review by lens

### Technical

- SQLite, JSON and JSONL stores do not share one transaction or recovery
  boundary. Every entity needs an explicit system of record and a tested
  cross-store consistency strategy before multi-user production.
- Organization identity, membership, subscriptions, entitlements, licenses,
  provisioning, renewal and revocation lifecycles remain absent.
- Backup, restore, disaster recovery, migration and rollback are not
  production-qualified.

### Scientific

- Rules remain the operating baseline; the learned K3-style backbone has not
  beaten that baseline on the canonical decision qualification.
- Simulation can reward agreement with its own assumptions. Real-domain
  calibration and sim-to-real error remain unmeasured.
- Public sources can repeat a common origin. Citations and worker agreement do
  not establish independent verification.

### Economic

- No sale means no measured acquisition cost, delivery cost, contribution
  margin, cash-conversion cycle or lifetime value.
- Human review is a scarce production input, but review capacity, queue latency
  and error rate under load are unmeasured.
- Initial acceptance can be reversed by onboarding failure, cancellation,
  complaint, refund or delayed support cost.

### Commercial

- The entry segment, acquisition channel and willingness to pay remain
  unresolved across all five candidate markets.
- Vendor agreements, resale rights and allocation of support/refund obligations
  do not exist.
- The marketplace has neither a validated narrow supply source nor a repeatable
  buyer-acquisition loop. Network effects are a hypothesis.

### Security

- The localhost single-operator cockpit is not production IAM or tenant
  isolation.
- Secrets management, production threat validation, dependency scanning,
  penetration testing and incident drills remain missing.
- Untrusted-content scanning reduces risk but cannot guarantee injection
  detection; downloaded-code execution remains prohibited.
- Receipt counters are not reputation. Low-volume, correlated or collusive
  receipts can be gamed or overinterpreted.

### Legal and compliance

- Paid advisory, cross-border service, privacy roles, tax, invoicing and
  consumer-contract duties require fact-specific qualified review.
- A standard merchant account must not be treated as approval to operate a
  payment facilitator or settle third-party vendors.

## Five-system challenge

| System | What currently works | Adversarial conclusion |
|---|---|---|
| AEAN Brain | Evidence gates, abstention, rules baseline and experimental models | Decision mechanics exist; transferable entrepreneurial advantage is unproven. |
| Enterprise OS | Kernel permissions, approvals, budgets, audit chains and local cockpit | Useful single-operator prototype; not a multi-organization production OS. |
| Marketplace | Catalog/package/offer/order/comparison/dispute records | Commerce declaration and advisory workflows exist; subscriptions, entitlement and authorized payments do not. |
| Research OS | Frozen protocols, baselines, replay and negative-result retention | Strongest subsystem, but most success remains synthetic and internally evaluated. |
| Learning system | Regression gates, checkpoint retention and rollback discipline | Correctly refuses model promotion; no deployed real-outcome learning loop exists. |

## Decision options considered

1. **Scale the marketplace now — rejected.** Critical customer, payment,
   compliance, IAM and financial controls are absent.
2. **Train or enlarge the model — rejected for now.** Existing evidence points to
   information, grounding, planning and feedback limits before parameter count.
3. **Terminate AEAN — not justified yet.** The bounded evidence, approval and
   comparison machinery is useful and the next falsification can be performed
   at zero new spending.
4. **Continue one bounded real pilot — selected.** It directly attacks AR-001,
   AR-002, AR-011, AR-015 and AR-016 without adding commerce authority.

## Immediate sequence

1. Obtain one owner's informed consent without automated outreach.
2. Complete the `research_pilot` commercial-readiness documents and operator
   review.
3. Freeze the real task, evidence set, human comparison, thresholds and stop
   rules before either reviewer sees the other's answer.
4. Run the advisory-only workflow; the owner retains every purchase decision.
5. Record unsupported claims, abstention, correctness, elapsed time, human
   minutes, delivery cost and 14/30-day outcomes.
6. Retain or reject the entry-market hypothesis based on those observations.
7. Separately obtain qualified legal/tax/data-role advice before any paid test.

## Stop and demotion rules

Stop the pilot on consent withdrawal/expiry, deletion request, cross-venture
access, unsupported consequential claim, privacy complaint, vendor-contact or
purchase request outside authority, or broken event chain. Demote any capability
whose fresh result falls below its frozen baseline or whose review cost erases
the claimed benefit.

## Reproducibility

```powershell
$env:PYTHONPATH='.'
python -m scripts.mandate_adversarial_audit verify
python -m scripts.mandate_adversarial_audit assess
```

The verifier checks all six lenses, D01–D15 coverage, evidence-path existence,
finding IDs and scale-decision consistency. It must reject a `scale_gate: pass`
while any critical/high finding remains open.

## Independence limitation

The review was produced inside the same engineering effort it critiques. Before
any production or investment claim, give the frozen findings and underlying
artifacts to reviewers who did not design or implement AEAN. External review is
explicitly recorded as incomplete and cannot be inferred from this document.
