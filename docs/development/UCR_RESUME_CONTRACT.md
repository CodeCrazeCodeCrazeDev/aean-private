# UCR proposal resume contract

This increment tests a read-only operator checkpoint for one venture and proposal. The durable inputs are the verified venture JSONL chain and one read transaction over the existing SQLite approval, task and receipt rows. It has no registry or execution callback.

The frozen test matrix exercises unknown proposal, missing ledger, invalid chain, missing ground evidence, draft, rejected review, corrected evidence, missing kernel, unknown venture, missing request, pending approval, rejected approval, expired approval, approved without a linked receipt, failed approval, duplicate request, wrong-venture request, invalid receipt, approved execution awaiting outcome, and attributed outcome. A synthetic restart checks equivalent reports on both sides of the receipt boundary. If execution is potentially unresolved, only operator reconciliation is indicated. No action retry is inferred.

Pass requires identical output for unchanged stores, strictly scoped references, no provider invocation through the checkpoint, and no completion without a verified ledger, approved review, linked successful receipt and dated result. The check does not certify atomic cross-store visibility, independently authorize action, or substitute for the full UCR gate.

Run the checkpoint from the local operator CLI.

```sh
python scripts/decision_trace.py --ventures-dir PATH --db PATH \
  --venture SLUG --resume-proposal ID
```

A successful outcome links the proposal, its grounded evidence, the ledger review, one venture-scoped kernel approval, the completed task receipt and a numeric result. The result must be recorded after the receipt, and its observation day cannot precede the receipt's completion day. Observation dates have day precision. The kernel snapshot and ledger read occur separately. Reconciliation is indicated when approval or execution evidence is ambiguous. The checkpoint derives its state on each read and scans the selected ledger and the selected venture's approvals.

The 20 frozen cases are checkpoint cases. One restart test runs the CLI in fresh processes before and after a mock execution. Another terminates the executing process immediately after writing a synthetic effect marker and verifies that the subsequent checkpoint requests reconciliation without replay. These tests leave the broader end-to-end UCR requirements open.

## Verification

Source commit `2e5435f2edb0153ee2892849a01b4ff02b193f81`. The focused decision trace, approvals, decision spine, outcome and recovery suite passed 69 tests. The full offline selection recorded 2,249 passed, 48 failed, 8 skipped and 4 setup errors in 86.97 seconds. Its failed and errored test IDs match the prior review baseline. The checkpoint adds 22 passing tests. See the [experiment registry](07_EXPERIMENT_REGISTRY.md) for the suite command and prior pins.

## Recovery attempt evidence

The checkpoint now lists same-venture approval tasks and their receipt IDs and statuses when execution requires reconciliation. An approved request without a recorded attempt has an empty list. If the process dies after the mock provider starts, the checkpoint shows the durable task and running receipt even when the approval row has yet to link that receipt. An additional matching task prevents attribution through a completed receipt. The report does not infer that an effect occurred or grant permission to retry. Legacy tasks with no exact approval payload reference cannot be attributed through this lookup.

The checkpoint also requires a recorded operator decision and ordered request, approval, receipt start and completion timestamps before attributing an outcome. A completed receipt alone cannot resolve contradictory history. The scoped attempt remains visible for reconciliation and produces no belief projection.
