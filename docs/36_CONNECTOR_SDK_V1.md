# Connector SDK v1

Contract: `connector-sdk-v1`. Status: implemented as implementer
helpers over `connector-contract-v1` (`docs/CONNECTOR_CONTRACT_V1.md`).

## Scope

`ops/connector_sdk.py` makes writing a connector declaration less
error-prone without granting anything:

- `make_spec(...)` — assemble a complete `connector-contract-v1` spec,
  filling `approval`/`dry_run` from the class minimums.
- `validate(spec)` — single entry point to `validate_connector`.
- `register_valid(registry, spec)` — register + attempt
  `contract_valid`; invalid specs stay visible at `registered` with
  their errors reported.
- `sandbox_probe(connector_id, version, callables, ...)` — run
  operator-supplied LOCAL callables per tool, return a hashed report
  (`report_sha256`) with per-tool ok/error/elapsed, `all_ok`, and
  declared-vs-probed coverage (`missing_tools`,
  `undeclared_tools`). The operator cites this report at the
  `sandbox_passed` transition.
- `readiness(registry, connector_id, version)` — remaining
  transitions + concrete blockers to `listed`.

## Honesty rules

1. The SDK NEVER executes a real connector: `sandbox_probe` callables
   are local test doubles supplied by the operator; no network, no
   credentials, no live adapters. `executes_real_connector: false`
   and `advisory_only: true` are structural in every report.
2. A valid spec is a *candidate declaration*, not a permission —
   listing still requires the full lifecycle (sandbox evidence,
   credentials, operator approval).
3. `register_valid` reports `contract_valid:false` + errors rather
   than raising past the register step, so bad input stays visible.
