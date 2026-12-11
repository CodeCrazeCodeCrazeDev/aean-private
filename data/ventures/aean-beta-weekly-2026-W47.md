# aean-beta weekly report — 2026-W47

Chain: OK (23 events verified)

## Observed counts

- **reply_rate**: 0/7 → 0.00 (wilson [0.00,0.35]) — underpowered
- **problem_confirm_rate**: 0/0 → — — underpowered
- **pilot_optin_rate**: 0/0 → — — underpowered
- **signup_rate**: 0/n/a → — — denominator caveat: count only

## Validation sprint

- contacted 6/20 (1 hard bounce(s) excluded); replies 0; interviews 0; problem-positive interviews 0; strong commitments after problem confirmation 0
- horizon due: False; recommendation: collecting_evidence
- payment recorded: false — commitments are demand signals, not receipts

## Economics

- economic inputs measurable-now: 0/32 (28 blocked, 2 partial, 1 infrastructure gap) — upgrades operator-gated, scan is read-only
- measurement gaps: llm_calls: every row has venture_id NULL — model cost cannot be attributed per venture, so; operator minutes: no time rows recorded yet — scripts/record_operator_time.py is the feed;

## Predicted vs realized

- none yet — no metric has closed

## Approvals

- no pending items

## Marketplace

- packages: draft 1; 0 invalidating claims

## Venture lifecycle

- position: **operate** — next: operate exit gate (operator-verified): one approved real-world action class executed end-to-end with receipts reconciled to observed outcomes; today no external action class is authorized beyond dry-run
  - discover: records_present
  - create: records_present
  - validate: records_present
  - operate: kernel_records_present
  - manage: no_records

## Self-development

- [p0] 8 self-improvement candidates awaiting verdict (cap 8) (8 evidence-bootstrap, 8 missing eval contract) — new proposals are blocked until the operator decides, rejects or rolls back — operator verdicts on pending candidates (decide/reject/rollback) — never self-resolved; evidence-bootstrap rows need a real customer/operator workflow or operator rejection/reclassification — simulation cannot close them
- [p1] reply-time at 'outcome_measured' — next rung 'paid_validation' — no recorded customer payment — recorded receipts only; simulated basis never counts
- [p1] review-gap at 'outcome_measured' — next rung 'paid_validation' — no recorded customer payment — recorded receipts only; simulated basis never counts
- [p1] aean-beta at 'problem_identified' — next rung 'hypothesis_tested' — no approved (reviewed) proposal — recorded receipts only; simulated basis never counts
- [p1] no-show-followup at 'problem_identified' — next rung 'hypothesis_tested' — no approved (reviewed) proposal — recorded receipts only; simulated basis never counts
- [p2] decision corpus 3/500 outcomes across 3/20 ventures (S6 qualification gate) — real dated venture decisions with recorded outcomes — the only currency the S6 gate accepts
- [p2] 3 of 20 entrepreneurial capabilities are human-dependent unimplemented; 5 partial; measured layer: 7/20 have real-basis evidence, 3 outcome-measured — real counterparties and qualified human assessment — not a code change this system can make alone

## Recommendations (founder-tick-v1)

- **[self_development]** Self-development: 8 self-improvement candidates awaiting verdict (cap 8) (8 evidence-bootstrap, 8  — operator verdicts on pending candidates (decide/reject/rollback) — never self-resolved; evidence-bootstrap rows need a real customer/operator workflow or operator rejection/reclassification — simulation cannot close them — 6 more agenda item(s) in the self-development scan
- **[advance_lifecycle]** Lifecycle position: operate — operate exit gate (operator-verified): one approved real-world action class executed end-to-end with receipts reconciled to observed outcomes; today no external action class is authorized beyond dry-run
- **[review_experiment]** Review experiment: reply_rate — Predicted 0.2, cost cap 0.0, stop rule: stop after 20 delivered sends or 14 days after last send, whichever first. Approve or reject in the decisions view.
- **[review_experiment]** Review experiment: problem_confirm_rate — Predicted 0.4, cost cap 0.0, stop rule: close when all received replies are coded or 14 days after last reply. Approve or reject in the decisions view.
- **[review_experiment]** Review experiment: pilot_optin_rate — Predicted 0.15, cost cap 0.0, stop rule: close when all received replies are coded or 14 days after last reply. Approve or reject in the decisions view.
- **[review_experiment]** Review experiment: signup_rate — Predicted 0.1, cost cap 0.0, stop rule: stop after 200 qualified visits or 30 days. Approve or reject in the decisions view.

## Decision corpus (S6 gate)

- 3 decisions with outcomes across 3 ventures (gate: 500 / 20; met: False)


## Operator load & spend

- operator decision time: 0.0 min (decide() calls)
- recorded tool spend: $0.00

## Contacts

- 21 total, 20 eligible, 1 suppressed
