# ADR-001 — Expansion-authority enforcement (PREPARED FOR OPERATOR REVIEW)

Status: **PROPOSED — awaiting explicit operator authorization.** No
protected-path modifications have been made under this ADR. Mock-based
analysis and negative-test preparation may proceed; implementation of
any widened scope requires the operator's signed decision recorded in
`audit/delegated_decisions_self_audit_v1.json`.

## 1. Affected kernel and approval boundaries `[REPO]`

- `ops/agent_loop.py` — the staged action ladder
  `STAGES = (intent, plan, simulate, verify, dry_run, limited, observe, expand)`;
  expansion is reachable only through `_require_expansion` (agent_loop.py:383).
- `ops/kernel.py` — `Operator.execute_tool` protected receipts,
  `_tx`/`batch_tx` event-chained transactions, `permissions` table.
- `ops/approvals.py`, `ops/authorization.py` — approval records and
  payload binding; approval ≠ authority to widen scope.
- Constitution pins: `audit/aean_constitution_v1.json` `authority`,
  `agent_instructions`, `protected_paths` sections — any scope change
  lands there first, never in code first.

## 2. Exact protected-action classification `[REPO]`

| Class | Current state |
|---|---|
| External effects (send/deploy/pay/publish/contact) | **Protected** — kernel approval + exact-payload binding + receipt; zero autonomous spend (`ast_operator_delegated_decision_v1.json` = $0 cap) |
| Stage expansion (`limited` → `expand`) | **Protected by ladder** — requires fresh post-observation approval+execution; no authority conferred by the ladder itself |
| Draft/report/import writes | Non-protected but audit-chained (`research:write`) |
| Model/policy promotion | Protected — recommendation-only, operator-authorized release |

## 3. Required observation and evidence versions

- `observe` stage requires an *independently reviewed* `reports` row
  (`_require_observation`): report must belong to the executed task,
  carry `known_at` after `completed_at` but not in the future, and cite
  source artifacts via `report_snapshot` — no artifact, no observation.
- Observation basis must be `observed`/`reported_by_source` —
  `simulated`/`counterfactual`/`proxy` never satisfies an observation gate.

## 4. Approval payload binding

- Exact-payload approval: the recorded approval binds the *same*
  `approval_id`, the completed `tool_receipts` row must reference the
  same task payload (`task_payload.approval_id`), be `status=completed`,
  `dry_run=false` — checked in `_require_recorded_execution`.
- Modified payload after approval = different approval_id → denied
  (AST negative cases 16/16 include modified-approval-payload).

## 5. Provider invocation restrictions

- Provider calls occur only inside `execute_tool` behind the trusted
  callable registry (`ops/tool_registry.py`) — typed identity, typed
  arguments, mandatory idempotency keys for irreversible effects.
- Expansion-stage invocation additionally requires the temporal chain
  `observed_at <= created <= decided <= completed` — an approval taken
  *before* the observation cannot authorize post-observation expansion.

## 6. Revocation behavior

- Expired permissions deny (`expires_at <= now` → PermissionDenied);
  venture suspension/deactivation denies all writes
  (`require_active_venture`); revoking between `observe` and `expand`
  leaves the action permanently at `observe` — no stale-approval replay.

## 7. Idempotency requirements

- Irreversible tool calls require `idempotency_key`; unique index
  `tool_receipt_key(venture_id,task_id,idempotency_key)` rejects
  duplicates at the storage layer — duplicate submission is a
  violation, not a retry (AST 16/16, zero duplicate effects).

## 8. Failure and reconciliation

- Unknown external effect → preserved ambiguous receipt, **no
  automatic retry**; reconcile via `ops/store_consistency` +
  `jsonl_bridge.reconcile`; resume only when the effect is known.
- Stage-transition conflicts fail closed (`rowcount != 1` → raise,
  transaction rolled back — `batch_tx` makes the pair atomic).

## 9. Required negative tests (prepared scope)

- Expansion without post-observation approval → deny.
- Expansion with pre-observation (stale) approval → deny.
- Expansion with modified payload → deny.
- Expansion with simulated-basis observation → deny.
- Expansion after revocation/expiry → deny.
- Duplicate expansion receipt (same idempotency key) → reject.
- Cross-venture expansion (approval from another venture) → deny.
  (AST suite covers the analogous cases at the tool layer; the ladder
  adds the staged variants.)

## 10. Required Constitution pin changes

- `authority`: append the expansion class with its scope ceiling and
  the operator-grant-only rule (agent cannot self-grant).
- `agent_instructions`: no change needed — prohibition stands.
- `protected_paths`: add `ops/agent_loop.py` ladder enforcement paths.
- Pin changes are *part of the operator authorization* — they land
  only when the operator signs the expansion decision.

## Operator decision requested

Approve or reject: expanding a specific named action class (the
operator names it — none is pre-selected) from `limited` to `expand`
scope, under the bindings above. Until then the ladder's `expand`
stage remains unreachable for any real external effect.
