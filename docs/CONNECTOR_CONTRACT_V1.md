# connector-contract-v1 — execution-plane connector specification

Protocol id: `connector-contract-v1`. Implemented by
`ops/connectors.py`; tested by `tests/test_connectors.py`.
Companion to `docs/21_UNIVERSAL_AEAN_DESIGN.md` (Outcome Packages /
Work Orders) and `docs/22_ONE_SPINE_FOUR_FACES.md`.

A **connector** is a declared, versioned binding between a marketplace
capability and the bounded tools/providers that execute it
(`ops/adapters.py`, `ops/providers/`). This contract governs the
*declaration and catalog lifecycle*. It grants nothing: authorization
stays with `Operator.execute_tool` (permission check → budget
reservation → callable → receipt) and `ops/approvals.py` (per-action
operator approval). A listed connector is a reviewed catalog entry,
not a permission.

## 1. Spec schema

```yaml
contract: connector-contract-v1
connector_id: smtp-mailer          # slug: [a-z0-9][a-z0-9._-]*
version: 1                         # int >= 1; immutable once registered
owner: operator                    # accountable principal, never "self"
capabilities:                      # typed action classes served
  - email.send
side_effect_class: external_mutation
#   read | draft | external_mutation | financial | regulated
data_scope: [contact_alias, message_body]   # data classes touched; may be []
cost_model:
  type: per_call                    # per_call | monthly_cap | free
  per_call: 0.001                   # required iff type=per_call, finite >= 0
  monthly_cap: 5.00                 # optional, finite >= 0
autonomy_ceiling: 2                 # int 0..3; max kernel permission level
                                   # this connector may ever request
approval: per_action                # none | scoped_grant | per_action
dry_run: true                       # must support a no-side-effect mode
credentials:                        # REFERENCES only — never secret material
  - env:AEAN_SMTP_PASSWORD           # schemes: env: | vault: | file: | operator:
tools: [send_email]                 # kernel tool names; permission class is
                                   # tool:{name} in the kernel table
receipts_required: true             # must be true — kernel receipts are free
```

## 2. Field rules

- `connector_id`/`version` form the identity. Re-registering an
  existing `(id, version)` is an error; changing a listed contract
  requires a new version (same rule as Outcome Packages, 21 §4.1).
- `capabilities` entries are dotted lowercase (`email.send`), not
  free text — the same discipline as typed action classes in the
  kernel permission table.
- `autonomy_ceiling` must be `>= MIN_PERMISSION[side_effect_class]`
  (a connector cannot declare a class above its own ceiling — that is
  a contradictory spec, rejected at validation).
- `approval` minimums by class: `read` → any mode; `draft` →
  `scoped_grant` or `per_action`; `external_mutation`, `financial`,
  `regulated` → `per_action` only. External actions require
  action-specific operator authorization even when a sandbox approves
  (owner brief, non-negotiable).
- `dry_run` must be `true` for every non-`read` class — draft and
  sandbox first is a precondition of listing, not a feature.
- `credentials` entries must match `^(env|vault|file|operator):…$`.
  Raw secrets, tokens, passwords or URLs with embedded credentials are
  invalid. The kernel/operator resolves the reference at execution;
  the catalog never stores secret material.
- `receipts_required` must be `true`. Every invocation flows through
  `execute_tool`, which writes a `tool_receipts` row including
  failures — a connector that cannot produce receipts cannot be
  listed.

## 3. Side-effect classes → minimum kernel permission

| side_effect_class | MIN_PERMISSION | Meaning |
|---|---|---|
| `read` | 1 | reads local/approved data, no mutation |
| `draft` | 1 | writes draft artifacts only (the file IS the draft) |
| `external_mutation` | 2 | changes state outside the local store |
| `financial` | 3 | moves or commits money |
| `regulated` | 3 | legal/tax/employment/privacy-regulated action |

`MIN_PERMISSION` is a *floor the venture's grant must meet* in
`preflight`. The kernel's own `execute_tool` gate (level ≥ 1 on
`tool:{name}`) still applies independently — connector floors can only
raise the bar, never lower it.

## 4. Lifecycle

```text
registered -> contract_valid -> sandbox_passed -> credentialed -> listed
                |                   |                |          |      |
                +-> rejected        +-> rejected     +-> rejected      |
listed -> suspended -> credentialed (reinstate) | retired
credentialed -> suspended | retired
listed -> retired ; suspended -> retired
rejected, retired : terminal
```

- `registered` — spec stored verbatim, not yet validated.
- `contract_valid` — `validate_connector` passes.
- `sandbox_passed` — operator attests dry-run/fixture execution
  succeeded (requires `dry_run: true`, enforced for non-read classes).
- `credentialed` — operator issued scoped credentials; record keeps
  `credentialed_at` and an optional `credential_ref` note. Secret
  material is never written to the catalog.
- `listed` — visible to package/work-order flows; the only state in
  which `preflight` may return `invocable: true`.
- `suspended` — reversible halt; returns to `credentialed` or `retired`.
- `rejected` / `retired` — terminal.

Every transition appends `{ts, by, from, to, note}` to the entry's
`history`. Only `by="operator"` may transition — same rule as kernel
`grant`/`revoke`.

## 5. Preflight and reputation

`preflight(connector, venture_id, op)` returns, per declared tool:
`{required_level, granted, allowed}` plus entry `state` and
`invocable`. Deny reasons are explicit: `not_listed`,
`permission_missing:tool:{name}`, `ceiling_below_floor`. Preflight is
a declaration-layer check — the kernel re-checks everything at
execution.

`reputation(op, connector)` is **derived, never stored**: it queries
`tool_receipts` for the connector's declared tool names and reports
counts by status, success rate, total actual cost, and integrity flags
(`completed_after_revocation`, `completed_after_cancellation`). Below
`min_receipts` (default 5) it reports `insufficient_data`. There is no
star rating, no self-reported score, no popularity input — consistent
with 21 §8 (reputation is contextual outcome history) and the
anti-gaming rule that revenue never substitutes for qualification.

## 6. Explicit non-goals (v1)

- No execution: the registry never calls a provider.
- No persistence into the kernel DB: the catalog is a versioned JSON
  document (`save`/`load`); kernel integration (events, permissions)
  is a later work package.
- No package/work-order/settlement objects — those are
  `ops/outcome_package.py` + future services per 21 §10.
- No third-party code execution: `tools` names existing kernel-gated
  callables only.
