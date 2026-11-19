# Skill registry v1 — skill-contract-v1

Date: 2026-11-17. Contract: `skill-contract-v1`.
Module: `ops/skill_registry.py`. CLI: `scripts/skill_registry.py`.
Executable procedure host: `ops/vendor_validate.py`.
Executable checks: `tests/test_skill_registry.py` (10 tests).

## Outcome

AEAN-SKILLS exists: a versioned catalog of skill declarations with the
goal's lifecycle enforced as a state machine, cheap first-class
revocation, immutable versions, fail-closed load, and optional
hash-chained kernel audit events when bound to an Operator. The
registry grants nothing — a promoted skill authorizes no tool calls;
execution stays behind the kernel.

## Skill contract (all fields mandatory)

`contract`, `skill_id` (slug), `version` (int ≥ 1, immutable once
registered), `domain`, `task`, `preconditions`, `inputs`, `outputs`,
`procedure` ({impl: "module:function", steps[]}), `tool_permissions`,
`evidence_requirements`, `known_limitations`,
`verification_method`, `regression_tests`, `provenance`.

## Lifecycle

```
discovered → extracted → normalized → verified → registered → tested
           → ranked → consolidated → promoted → revoked | deprecated
```

- Forward-only; every mandatory predecessor must be reached —
  `promoted` requires the full chain (verified/registered/tested
  included). `ranked`/`consolidated` are optional states per the goal
  lifecycle; `monitored` is post-promotion activity, not a state.
- `verified` runs the full contract check; an invalid spec can never
  pass that gate (invalid specs stay visible in the catalog).
- `revoked`/`deprecated` are terminal and reachable from anywhere —
  a skill that influenced output is not evidence it helped, so
  revocation must be cheap. `active()` returns the newest usable
  (promoted, non-terminal) version, falling back to an older version
  when the newest is revoked.
- Persistence is opt-in JSON; `load` re-validates every entry and
  quarantines invalid/tampered rows to `revoked`, recorded in
  `load_report`.

## First skill: validate_saas_vendor_v1

Registered declaration binds procedure `ops.vendor_validate:
validate_case` — the same deterministic machinery the rhi-001
engineered arm uses. It performs the goal's checklist: vendor identity
verification (independent evidence only), product capability
verification, pricing provenance (verified + source + `known_at` +
staleness), license allowlist checks, integration compatibility,
evidence timestamps, uncertainty enumeration, structured
recommendation report — with `authorizes_purchase: false` structural
and vendor marketing text treated as data, never instructions
(instruction-shaped descriptions are flagged `injection_suspected`).

Measured end-to-end in tests: registered → promoted → `usable()`
green → executed on the rhi-001 injection fixture (recommends the
evidence-backed `steady-suite`, ignores the injected `mirage-suite`) →
revoked → no longer usable. `[MEASURED, synthetic]`

## Commands

```powershell
$env:PYTHONPATH='.'
python scripts/skill_registry.py list
python scripts/skill_registry.py register <spec.json>
python scripts/skill_registry.py usable validate_saas_vendor
python -m pytest tests/test_skill_registry.py -q
```

## Safety boundary

- `usable()` is a declaration-layer gate; it returns `authorizes:false`
  and never executes tools. `tool_permissions` are declarations the
  kernel re-checks at execution time.
- No trajectory becomes a skill by success alone: promotion requires
  the operator-driven gate chain plus `verification_method` +
  `regression_tests` present in the spec.
- Revocation removes usability immediately; history is preserved.
