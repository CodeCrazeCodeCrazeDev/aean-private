# Self-development v1 — the machine's own development agenda

`self-development-v1` answers one question with measured receipts
only: **what should the system build next to develop itself toward
self-sustaining economic intelligence?** It is a read-only composer
over existing surfaces — it measures nothing new and authorizes
nothing.

## Inputs (all existing, all read-only)

| Signal | Source | What it contributes |
|---|---|---|
| Venture viability ladder + stage history | `ops/venture_viability.py` (`evaluate`, `trend`, `as_of`) | per-venture stage, blocking gap, `stage@date` transitions |
| Decision corpus | `ops/decision_corpus.py` | progress vs the S6 gate (500 outcomes / 20 ventures) |
| Self-improvement debt | `SelfImproveLoop` kernel tables | open gaps + pending candidates vs `MAX_PENDING` |
| Capability coverage | `ops/entrepreneur_capabilities.py` | 20-domain implemented/partial/human-dependent histogram |
| Marketplace review queue | `ops/review_queue.py` over present catalogs | ecosystem hygiene items (disputes, stale evidence, stuck WOs) |
| Self-funding telemetry | `ops/autonomy.self_funding_snapshot` | recorded revenue vs cost per venture |

## Agenda derivation (mechanical, declared — not learned)

- **p0** `improvement_debt` — pending candidates at the
  `SelfImproveLoop.MAX_PENDING` cap block all new proposals.
- **p1** `venture:<name>:<next_stage>` — each non-demo venture's next
  rung, nearest-to-self-funding first.
- **p1/p2** `marketplace_health` — non-empty review queue; p1 when it
  holds dispute/disputed-WO/reopen items.
- **p2** `improvement_uninitialized` — `self_improve` schema absent
  on the kernel: the improvement pipeline has never been initialized,
  so capability sensing has not run.
- **p2** `corpus_gate`, `capability_coverage` — long-horizon gauges.

Every item carries `evidence` (the measured numbers),
`what_would_change_it` (the honest exit condition) and
`authority: False`. Demo/synthetic ledgers are excluded; absent
stores report `available:false`/`skipped`, never invented numbers.

## Emission tracking

`agenda_trend(docs)` compares agenda items across scan or
sleep-report snapshots (`stages.self_development`): `still_emitted`,
`no_longer_emitted`, `new_in_latest`. `no_longer_emitted` is NOT
proof the gap closed — only recorded receipts decide that.

## Surfaces

- `scripts/sleep_cycle.py` — `self_development` stage; p0 items
  become report reasons.
- `ops/founder_tick.py` — `self_development` card (p0 band →
  priority 1) → `weekly_report` recommendations + dedicated
  `## Self-development` section.
- `scripts/program_status.py` + cockpit `/program` — doc key,
  render line, agenda table.
- `scripts/self_development.py` — CLI `[--render] [--trend DIR]`.

## Boundaries

`mutates`, `authorizes`, `self_promotion` are structurally `False`.
Kernel is opened `mode=ro` (byte-identical proof test). The agenda
recommends work; it cannot do work, grant authority, or promote
itself. Acting on items still goes through the existing approval
gates — that is the designed boundary, not a missing feature.
