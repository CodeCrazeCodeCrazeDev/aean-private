# Entrepreneurial workflow coverage and real ability

AEAN cannot be certified as having **all real entrepreneurial ability** through architecture, module names or software tests. This implementation expands its business workflow; it does not establish successful entrepreneurship, human-level judgment, profitability or autonomous company operation. No real business owner has consented in this session.

`ops.entrepreneur_capabilities.capability_catalog()` is a coverage inventory with 20 capability areas. Every `real_ability` field starts **unmeasured**. Evidence requirements are explicit; a record count or a reviewer's agreement never automatically changes that label.

## Existing components preserved

ResearchSystem, discovery, interviews, hypothesis handling, adversarial checks, financial stress calculations, FieldTrial, kernel permissions, MemorySystem and the compact K3-style backbone remain in place. The local JSONL VentureWorkspace is preserved and is not silently imported into the SQLite business journal.

The RevenueGraph/Venture `winning_patterns` collision is repaired with additive columns preserving IDs and raw legacy values. Metric **names** and numeric metric **values** now have separate fields and record families. RevenueGraph reads only its own pattern family. A 20-sample floor is still not a statistical significance test, independent replication or evidence of general skill.

Legacy RevenueGraph monetary totals lack currency/receipt verification and are excluded from the new actual-money indicators. Reference chains show provenance, not the causal reason a deal closed. Legacy booleans and financial amounts receive stricter input validation.

## New reviewed commercial workflow

`CommercialCycle` connects the existing venture, revenue attribution and kernel layers in a dedicated single-venture database:

1. Link a confirmed, eligible, consenting customer interview. Separately record dated consent for `manual_offer`, `order_records` and `delivery_records`; follow-up needs an additional `followup` scope. Interview consent alone is not blanket commercial permission.
2. Freeze the customer's reported answers, protocol, currency, zero-new-spending limit, deadline, effort cap, minimum contribution and explicit labour-value assumption.
3. Draft a one-time service offer with scope, acceptance criteria, price and effort estimate. Keep every quote version. Counteroffers cannot rewrite the frozen minimum contribution or evidence. Accepted terms need a new reviewed case for further changes.
4. Compare base assumptions with price -20% and labour time +50%. Missing labour valuation stays unknown. Zero stated willingness to pay blocks a paid offer; a bounded free test is separate from a sale. Spending and effort gates remain hard limits.
5. The operator explicitly reviews the exact offer and grants its scoped permission. The kernel reloads consent, evidence/offer hashes, current version, deadline and gates before any linked tool callable. It never sends an offer, signs a contract, collects payment or delivers a service.
6. Record actual customer responses, partial receipts, refunds, delivery acknowledgments, work logs, expenses, support and follow-ups. Dates must be possible; currency is explicit; decimal money is exact. Duplicate source transactions cannot inflate receipts. Zero receipts are not purchases. Negative/nonfinite values and unsupported source types are rejected.
7. Source observations enter as pending reports. An independently registered verifier must review them against their source. The author cannot self-verify. Source excerpts, hashes and role labels do not establish authenticity or actual human independence; those remain substantive review responsibilities.
8. An accepted offer is distinct from reviewed payment, and payment from accepted delivery. Software tests cannot be customer delivery acknowledgment or human work effort. Refunds reduce settlement; follow-up opinions do not establish repeat purchases. Repeat-paid indicators require distinct reviewed paid deliveries for the same consenting interview session.
9. Any reported incremental spending, exhausted effort budget or major open support issue stops new actions. Discovered breaches stay in the record. Journal entry of an observed event never itself issues a refund or incurs expenditure.
10. Close as `delivered_paid`, `delivered_free`, `abandoned` or `inconclusive`. Delivery outcomes require reviewed acceptance, settlement and acknowledgment with no unresolved evidence/issues. Store a private reported lesson, not a verified belief. Later financial/support observations or changed source reviews deprecate the old summary.

ExecutiveCore can route a `commercial_case_id` to this evidence-derived next decision instead of selecting an unchecked candidate action. `EntrepreneurEngine.commercial_cycle(venture)` exposes the same operational client. No route grants autonomous building, training, deployment, hiring or capital allocation.

## What remains unknown or incomplete

| Area | Software coverage | What would establish a bounded real capability |
|---|---|---|
| Opportunity/customer/market research | Existing research and interview workflows | Useful prospective decisions checked against independent sources and behaviour |
| Pricing and negotiation | Supplied terms, versioned counteroffers, labour/adverse-case checks | Real independent customer responses and actual economics; this is not autonomous negotiation |
| Sales/payment/delivery | Reviewed manual records and reconciliation | Authentic receipts, customer acceptance and evidence that AEAN contributed to outcomes |
| Support and retention | Issue records, refunds, distinct repeat-paid indicators | Dated resolved issues, mature cohorts and paid repeat orders |
| Cash/cost/resource management | Per-case zero spending and effort gates | Reconciled complete costs and real staff/capacity constraints; global staffing allocation is not implemented |
| Strategy, learning, novel judgment | Existing hypotheses, memory, self-model and review contracts | Repeated prospective improvements on fresh cases versus a fair human baseline |
| Leadership, relationships, partnerships and fundraising | Human dependent; not implemented as autonomous abilities | Real authorized counterparties and independently assessed outcomes over time |
| Ethics and operational obligations | Permission/privacy controls and critiques | Context-specific human review of actual obligations and consequences |

Collected cash minus recorded incremental costs is labelled a **recorded cash contribution**, not complete profit. Missing expenses and labour records stay null. Taxes, overheads, recurring billing, inventory, payroll, legal contracts, global capacity allocation and payment-provider integrations are not supplied by this bounded workflow. Complex receipt corrections require human reconciliation and source review; rejected evidence is retained and blocks positive closure rather than being silently discarded.

Observed commercial records do not prove AEAN caused sales, beats a human, can predict a new market, or has general entrepreneurial intelligence. Synthetic demonstrations never enter field indicators. Capabilities remain unmeasured until an appropriately designed real evaluation supports a specific claim.

## Operator commands

Use one dedicated database and the existing consent-aware interview CLI. The prepared callback journal can also hold the commercial workflow; its currently empty commercial state does not establish consent or sales.

```powershell
python scripts/commercial_cycle.py --db <journal.sqlite3> --venture reply-time init
python scripts/commercial_cycle.py --db <journal.sqlite3> --venture reply-time create --data case.json
python scripts/commercial_cycle.py --db <journal.sqlite3> --venture reply-time quote --case 1 --data offer.json
python scripts/commercial_cycle.py --db <journal.sqlite3> --venture reply-time approve --case 1 --offer 1 --data review.json
python scripts/commercial_cycle.py --db <journal.sqlite3> --venture reply-time record --case 1 --offer 1 --data observation.json
python scripts/commercial_cycle.py --db <journal.sqlite3> --venture reply-time review --case 1 --event 1 --reviewer reviewer-alias --outcome supported --notes "Source checked by the actual independent reviewer" --independent-source-review
python scripts/commercial_cycle.py --db <journal.sqlite3> --venture reply-time report --case 1
python scripts/commercial_cycle.py --db <journal.sqlite3> --venture reply-time close --case 1 --data closure.json
python scripts/commercial_cycle.py --db <journal.sqlite3> --venture reply-time capabilities
```

The `create` JSON accepts `session_id`, `currency`, `consent_source`, `agreed_at`, `scopes`, `basis`, `effort_cap_minutes`, `minimum_contribution`, `labor_rate_per_hour`, `duration_days`, `operating_constraints`, `review_capacity_minutes` and `followup_days`. Dated operating constraints are required for release. Field approval also requires `review.json` with actual `reviewer`, `source` and measured `seconds`. A quote accepts `scope`, `acceptance_criteria`, `price` as a decimal string, `price_period: "one_time"`, `effort_minutes` and `cash_cost` as a decimal string. See [evidence-chain protections](EVIDENCE_CHAIN_PROTECTIONS.md) for the contract, migration behaviour and limits.

An observation accepts `kind`, structured `data`, `source_kind`, `source_ref`, `source_excerpt`, `observed_at`, `known_at` and optional `author` alias. Use time-zone-aware ISO timestamps. Allowed kinds are acceptance, decline, payment, refund, delivery, effort, expense, support and followup. Payment/refund need payment-record sources; delivery and follow-up need customer-report sources. Work minutes need a work log. Use aliases; keep phone numbers and unnecessary personal details out of records.

Interview deletion purges linked offers, events, source excerpts/reports, commercial lessons and dependent memories, cancels tasks and retains an empty case tombstone. Exported copies and terminal/backup history are outside database deletion. No workflow can enforce a human's physical actions outside the software.

## Evaluation beyond unit tests

Start with the already prepared zero-spending callback test once a real owner consents. Keep the existing frozen-evidence human comparison and timed review. Extend to one manual commercial engagement only with the separate scopes and approval above. Preregister any broader human comparison before seeing customer responses; keep costs, time, abstentions, unsupported claims, refunds, delivery failures and inconclusive outcomes.

For real commercial evaluation, compare recommendations using the same dated evidence and available resources, measure actual human review time, check receipts/source logs independently and evaluate only actions actually taken. The callback comparison does not automatically validate sales/leadership/fundraising. One paid delivery or repeat purchase is a narrow observation, not proof of all entrepreneurial abilities. Do not train or promote changes on the same evaluation cases used to claim improvement.
