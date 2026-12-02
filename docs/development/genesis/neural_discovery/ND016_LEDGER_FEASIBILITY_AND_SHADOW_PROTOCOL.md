# ND016 prospective cash-shortfall shadow evaluation

**BLOCKED_EXTERNAL before live feasibility.** ND015 closed the synthetic arrears-alerting line. No pilot ledger, consent scope, or independent reviewer for cash forecasting is available in this session. The planned software-selection pilot does not by itself authorize the use of customer financial records. The operator owns the pilot scope. This draft describes a method for review before enrollment.

## Repository evidence and feasibility boundary

| Required input | Available implementation | Evidence required from the authorized pilot export |
| --- | --- | --- |
| As-of cash | `ops/financial_journal.py` stores immutable journal lines and distinct occurrence and creation timestamps. Provider rows also record retrieval time and verification status. | Opening cash and complete posted movements in one currency. A statement reconciliation and a cutoff that accounts for when each item first became known. |
| Outstanding invoices and partial receipts | Journal entries carry a business reference, and provider records can link to a business reference. Source inspection did not establish complete invoice balances or payment allocation. | Invoice ID, original amount, issue and due dates, known-at time, and each allocated payment or credit. Confirm that partial and multi-invoice payments reconcile. |
| Reversals | Journal reversal entries reference the original entry. Order refunds have separate records in `ops/outcome_orders.py`. | The original allocation, reversal identifier, amount and first-known time. Demonstrate that a later reversal changes subsequent forecasts while the earlier forecast stays unchanged. |
| Known obligations | Financial and order records provide supporting events. A complete future obligation schedule was not established. | Obligation amount, due date, applicable currency, confirmation time, and all amendments or cancellations. Record exclusions and responsibility for missing entries. |

Use a read-only, venture-scoped export with sensitive identities removed where possible. Before accepting it, an independent reviewer must reconcile opening cash and the reporting currency with the source statements. On representative historical cutoff dates, reconstruct outstanding balances and check that adding a later event does not change earlier inputs. Include actual examples of a partial receipt, a reversal, a late-posted item and a revised obligation if those cases occur. A missing or unprovable cutoff makes the corresponding forecast ineligible. A structurally incomplete export blocks enrollment.

## Proposed shadow protocol for operator review

- **Decision-time unit** — One scheduled weekly cutoff per authorized venture in its declared time zone. Freeze the cutoff identifier, source digest and previous-known timestamp. Wait for each 28-day outcome window before finalizing its label. Account for overlapping windows by reporting distinct shortfall events and grouping dependence by venture.
- **Observable comparator** — The operator completes a checklist independently, using the same reconciled snapshot as the simple tracker. Record the up-front forecasts and the checklist version. Tracker uses current cash, scheduled obligations, and only confirmed receipt dates. Flag when its conservative schedule goes below zero. If the records are incomplete, record abstention and why. Freeze both methods before the first prospective observation.
- **Forecast and label** — Binary alert or abstention for a shortfall within 28 calendar days. Proposed label is a verified negative unrestricted cash balance or a confirmed inability to fund an eligible obligation by its due date. Capture the first event time and independent evidence identifier. A disputed, missing or unreviewed outcome remains unresolved.
- **False-alarm budget** — Draft limit is at most one extra tracker false alarm per ten resolved non-shortfall windows relative to the checklist. Use integer cross-multiplication at the recorded denominator. The operator and reviewer must agree that this matches the cost of human review before freezing it. Publish raw counts, denominators and uncertainty. A small feasibility pilot cannot establish superiority.
- **Safety and independence** — Generate timestamped forecasts before outcomes and keep them advisory. The protocol grants no authority for outreach, payments or changes to live operations. A reviewer resolves labels after both forecasts are sealed, using the original evidence and independent chronology.
- **Usefulness measures** — Record misses, false alarms, abstentions, unresolved outcomes, first-warning lead time in days, and operator review minutes per forecast. Track alert lead time against the same first verified event for both arms. Record whether an alert provided enough time for an operator to review options. Review costs and usefulness alongside forecast accuracy.
- **Scope of a positive result** — A tracker gain can nominate it as the practical baseline for a later neural challenger. It does not qualify economic autonomy. Keep rules and persistence as the operating defaults.

## Exact operator input needed

Provide the permitted venture and date range, reporting currency and time zone, a consented read-only export or approved local path, and the reviewer who will independently attest cutoff reconstruction and score outcomes. No credentials, payment details or personal identifiers belong in Git. Until the feasibility check passes, the tracker and checklist comparison has zero forecast pairs and no observed outcomes.

## Repository-only verification

The isolated financial journal, settlement evidence, and order projection selection passed 33 tests. These tests establish component behavior on fixtures. Real-ledger completeness and cutoff reconstruction remain open. Reproduce with `PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 python -m pytest -q -p no:cacheprovider tests/test_financial_journal.py tests/test_settlement_evidence_gate.py tests/test_order_projection.py`.

## Proposed first cutoff

Choose `aean-beta` as the candidate venture because it already has a tracked decision ledger. For a first feasibility sample, propose November 23–29, 2026, with a cutoff at 23:59:59 on November 29 in Africa/Nairobi. Confirm the time zone against the export's accounting convention. Include the opening cash anchor and invoices or obligations from earlier dates that were still active in this window. The reporting currency must match the reconciled ledger and is unconfirmed.

Repository review found a software-selection protocol limited to one consenting owner and one software decision. It supplies no financial-data consent, approved ledger location, or identified independent reviewer for this cutoff. The tracked venture decision ledger does not establish the required financial export. Mark this cutoff pending rather than reconstructing from incomplete or unapproved records. The operator must explicitly approve this venture, cutoff and data handling scope and supply the export path and reviewer before financial records are opened.
