# AEAN Independent Research Cycle 0001

Status: READY_FOR_BOUNDED_EXECUTION; not executed by this commit.
Parent checkpoint: 7777d80a638eb7f96baa5e883c679a8287d18dac
Branch: research/tool-independent-bootstrap-20261216
Budget: $0
Training: prohibited pending separate authorization.

## Objective

Recover the neural-backbone and economic-world-model research state without losing prior evidence, then establish a reproducible inference-only baseline.

## Work packages

### WP-A — K3/EFM dependency and adapter recovery
- Inspect the exact checkpoint tree, manifests, lockfiles, adapters, configs and handoffs.
- Identify what K3 and EFM refer to in this repository from source evidence; do not assume expansions or substitute dependencies.
- Record each required package/file, version, license, availability, import status and unresolved dependency.
- Do not download model weights or datasets.
- Deliverable: dependency inventory and recovery matrix with exact repository paths and blob hashes.

### WP-B — CPU-safe inference-only feasibility
- Only after WP-A identifies the actual adapter and dependencies, define a smoke test using an already-authorized small/public or synthetic fixture.
- Verify no optimizer, gradient, checkpoint-write or weight-update path is invoked.
- Record Python/runtime versions, CPU, peak RSS, wall time, exit code and output hash.
- If required dependencies/weights are absent, report BLOCKED; do not fabricate a successful inference test.

### WP-C — Competitive architecture contracts (two lanes)
- Lane A: specify a matched-budget comparison including persistence, EWMA/ridge/lag-feature regression, accounting/state-space constructors, compact GRU, compact SSM and compact attention model only where the task is identifiable.
- Lane B: define the economic state schema, observation model, transition model, uncertainty representation, causal assumptions and decision-value boundary. Separate prediction from causal and policy claims.
- For both lanes, require frozen train/validation/test partitions, entity/time separation, multiple seeds, compute parity, calibration and negative controls.
- Do not execute training or claim a winner. This is design work until authorization changes.

## Falsifiers and stop conditions
- Stop if no admissible dataset/endpoint exists.
- Stop if simple controls explain the target within measurement error.
- Stop if action/outcome labels leak into inputs or partitions.
- Stop if performance depends on simulator semantics not justified by external evidence.
- Stop if CPU/resource requirements exceed the bounded environment.
- No candidate is promoted from paper plausibility, synthetic-only performance or a single run.

## Required run record
For each work package record: status, operator/worker, start/end UTC, parent commit, exact commands, environment, inputs and hashes, outputs and hashes, tests, exit codes, resource use, limitations, independent review status, and next action.

## Initial status
WP-A: NOT_RUN in replacement workflow.
WP-B: BLOCKED_PENDING_WP-A.
WP-C: SPECIFICATION_PENDING.
No architecture qualification or training authorization is created by this task.
