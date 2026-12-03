# Weakness remediation register (independent review findings, 2026-12-03)

All seven findings reproduced by source inspection and ACCEPTED as valid.
Statuses below.

| # | finding | status | remediation |
|---|---|---|---|
| W1 | two business-state write mechanisms coexist | ACCEPTED — deliberate but unresolved | union was the correct conservative merge step (no silent loss); semantic separation required before ownership qualification: megaplan BusinessStateService owns NORMALIZED ECONOMIC ASSERTIONS; ucr materialize owns LIFECYCLE PROJECTION SNAPSHOTS. Resolution decision: assertions are authoritative economic truth; snapshots are versioned derived views with no independent economic authority. Requires contract-doc amendment + independent review — NOT YET QUALIFIED |
| W2 | snapshots called canonical in source, rejected as canonical economic truth by ownership contract | ACCEPTED — real semantic conflict | same resolution as W1: docstring language in the snapshot section must be amended from "canonical" to "versioned derived snapshot" once reviewed; blocked on the same governance decision. State ownership NOT qualifiable until resolved — recorded as blocker |
| W3 | weights_only=False checkpoint loading | ACCEPTED — security-relevant | checkpoints are whole-object pickles: trusted-only artifacts today (self-produced, sha256-manifested audit/ens_checkpoint_manifest_v1.json). Required migration: state_dict-based serialization format + weights_only=True loading; conversion script + format version needed. NOT YET DONE — scheduled as WP4-hygiene task; interim mitigation: manifest hash verification before any load in new code |
| W4 | rollback lacks 10-state decision probe | FIXED 2026-12-03 | probe implemented: pristine-checkpoint reference decisions on 10 fixed states, exact action match counted, recorded in rollback artifact (scripts/phase7_continual.py). Applies to HEADS/REPLAY runs after this commit; earlier FROZEN/STATISTICAL/MEMORY rollback hash-exactness remains valid (no param change possible in those arms) |
| W5 | heads-only freezing incomplete enumeration | FIXED 2026-12-03 | explicit named_parameters enumeration + requires_grad verification now logged per run (heads_trainable_params artifact field); review can audit exact parameter identities |
| W6 | memory veto reuses wrong action's params | FIXED 2026-12-03 | switched actions now receive conservative zero-params; action-specific parameter semantics documented in the fix comment. Note: makes the already-null MEMORY result strictly weaker — no impact on the negative verdict |
| W7 | runtime integration unfinished, requalification required | ACCEPTED — standing | qualification re-execution (20/20 lifecycle + regression) is gated on cognitive_runtime merge completion; running integration branch is explicitly UNQUALIFIED until then. No qualification claims made on integration-v1 |

Interim rule: no state-ownership, checkpoint-security or rollback
qualification claims until W1/W2 governance resolution and W3 migration
complete. Independent reviewer verification requested per item.
