# AEAN V1 — operator handbook

Audience: the operator running one venture through the advisory workflow.
Scope: everything here is draft-only/advisory. AEAN never sends, deploys,
publishes, pays or contacts — it prepares; you decide. [MEASURED: all
workflows external_actions=0]

## 1. What this system is

An evidence-governed advisory operating system for one venture at a time:
typed evidence with provenance and dates, falsifiable experiment proposals,
operator review gates, draft artifacts, realized results paired against
predictions, and an audit trail you can replay end-to-end. It is a
co-founder that keeps books, not an autonomous business actor.

Decision intelligence is rules + statistical (ridge) baselines — chosen
because they are deterministic, cheap, and undefeated in every paired
measurement in program history. Neural planning exists only as suspended
research artifacts. Language output is template/rules based (both small
neural providers failed the qualification contract — see the limitation
register).

## 2. Starting the console

```
PYTHONPATH=. python scripts/serve_cockpit.py --port 8765
```
Localhost only. First run walks you through setting the operator passphrase
(stored as a hash in data/private/console.json). Phase A is read-only viewing.

## 3. The venture cycle (command surface)

All commands: `PYTHONPATH=. python scripts/venture_cycle.py --dir <workspace> <cmd> ...`

| step | command | what it enforces |
|---|---|---|
| create workspace | `init --venture v1 --business-type <type>` | typed venture record |
| log evidence | `evidence --claim .. --source-id .. --observed-at .. --known-at .. --basis observed\|reported_by_source\|inferred\|proxy` | provenance + date discipline; basis vocabulary |
| draft experiment | `propose --hypothesis .. --metric .. --predicted .. --cost-cap .. --stop-rule .. --alternatives a\|b --evidence <id> --what-would-change .. --failure-modes .. --permissions ..` | REJECTED without falsifiability contract (what-would-change, failure modes, permissions) |
| decision brief | `brief --venture v1 --proposal <id> --cash .. --burn ..` | evidence lineage, runway math, needs_operator_approval — read this before deciding |
| operator review | `review --proposal <id> --reviewer you --approve\|--reject --budget ..` | nothing executes without this gate |
| draft artifact | `artifact --proposal <id> --kind product_spec\|outreach\|crm_note\|finance_plan\|support_reply --content .. --request-id <key>` | idempotent by request-id; collision rejected; draft only |
| artifact review | `review-artifact --artifact <id> --reviewer you --approve\|--reject` | exactly one review per artifact |
| correct evidence | `correct --evidence <id> --reason .. [--replacement ..]` | corrections are new dated events; history is append-only |
| record result | `result --proposal <id> --value .. --source-id .. --observed-at .. --known-at ..` | REJECTED before approval or if observed-at predates the proposal |
| venture report | `report --venture v1` | prediction errors per experiment, external_actions count |

After results land: `scripts/outcome_loop.py --jsonl <file>` pairs predictions
to outcomes (banding, reopen logic); `scripts/sleep_cycle.py` consolidates
beliefs. `ops/venture_viability.evaluate()` reads the same ledger to place the
venture on the viability ladder — it will correctly refuse paid stages without
payment receipts.

## 4. Operating rules you can rely on

1. If a proposal is accepted without the falsifiability fields, that is a DEFECT — report it.
2. If a result is accepted before approval or with impossible dates, that is a DEFECT.
3. Simulated/scenario numbers in any brief are labeled basis=simulated and
   never ground_truth — if you see them presented as fact, that is a DEFECT.
4. The system never acts externally. Any artifact is a draft until YOU act on it.
5. Every event carries basis provenance: observed / reported_by_source /
   inferred / simulated / proxy / missing. Treat anything not observed or
   reported_by_source as a hypothesis.

## 5. Recovery and verification

- Ledger integrity: `ops/ledger_read.verify_chain` — tampering invalidates
  the ledger fail-closed (nothing imports rather than partial trust).
- Kernel reconciliation: `ops/jsonl_bridge.reconcile(operator, jsonl_path)`
  verifies every ledger event has exactly one artifact + one draft report.
- Crash recovery: tests/test_recovery.py covers the verified paths; the
  known non-atomic cross-store write window is limitation B.1 in the
  limitation register — reconcile() detects skew after the fact.
- Full verification: `python -m pytest tests` (reference: 2862 green).

## 6. What V1 does NOT do (read the limitation register)

- No autonomous operation, no external side effects, no real-time neural
  language generation, no validated real-world entrepreneurial competence
  claim (that is the separate Gate A real-world gate).
- Independent (Codex) review is pending for this release candidate — treat
  all measurements as implementation-owner-local until independent acceptance.
