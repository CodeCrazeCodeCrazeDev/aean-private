# World representation selection v1

Date: 2026-11-14. Contract: `world-rep-v1`.
Machine record: `audit/world_rep_v1.json` + `data/world_rep_v1_result_{pivot,price}.json`.
Runner: `scripts/world_rep_task.py`. Adapters: `ops/world_representation.py`.
Executable checks: `tests/test_world_representation.py` (7).

## Outcome

Directive-2's required experiment: compare candidate economic-world
representations on a small controlled decision task and select
complexity on **evidence**, not architecture preference. One fixed
policy consumes each representation on paired seeded EconomyEnv
episodes; only the state encoding varies, so utility differences are
attributable to the representation.

## Arms

- `relational_snapshot` — current row only; shift unobservable by
  construction (the honest null).
- `event_log` — last-12 sanitized records; recent-vs-prior mean detector.
- `temporal_graph` — entity-relation edges; max edge-delta detector.
- `statistical_state` — EWMA features; one-step-ahead residual-z detector.
- `latent_wm` — **deferred/not run**; never fakes a score.
- References: `oracle` (true regime, fastest honest response),
  `always_wait`, `random` (seeded).

Sanitization is enforced: adapters see only public state scalars +
`{cash, revenue, burn, customers, share, reward, action}` — true regime,
spec axes and hidden params are oracle/scoring-only.

## Measured result `[MEASURED]`

8 seeds × 3 episodes × 24 months per arm. Markov regime produces
~4.5 shifts/episode.

| arm | pivot-response utility | price-response utility | detection latency (mo) | false positives (pivot/price) |
|---|---|---|---|---|
| relational_snapshot | 1.977 | 1.977 | never (by construction) | 0 / 0 |
| statistical_state | 1.760 | 1.760 | 1.40 | 17 / 17 |
| event_log | -0.527 | 1.541 | 1.68 / 2.20 | 64 / 32 |
| temporal_graph | -0.810 | 0.042 | 1.34 / 1.23 | 124 / 114 |
| oracle (reference) | -0.443 | 1.200 | 1.05 / 0.98 | 0 / 0 |
| always_wait | 1.933 | 1.933 | n/a | 0 / 0 |
| random | -0.793 | 0.172 | n/a | 152 / 117 |

(statistical_state's identical utility under both variants is real: its
z-detector rarely crosses the strong threshold, so it almost always took
the PRICE path — an emergent, unplanned property worth noting.)

**Selection (preregistered rule — simplest within 5% of best):**
`relational_snapshot`, in both policy variants.

## What the experiment actually found

1. **Detection is real and differs by representation** — statistical
   state detects at 1.4 mo with 17 false positives; temporal graph is
   fastest but fires constantly (114 FPs). Representations differ on the
   information axis exactly as predicted.
2. **Detection did not pay under either reactive policy.** The oracle —
   *perfect* detection — scored below always_wait in both variants
   (-0.44 and 1.20 vs 1.93). The regime signal here is jitter, and
   reacting to jitter loses value whether the response is expensive
   (PIVOT) or cheap (PRICE cut).
3. **The binding constraint is the policy/value side, not the
   representation.** This validates the repo's evidence-first posture:
   richer temporal structure becomes justified only when a *beneficial*
   reactive policy exists, and that policy must be designed and measured
   before representation complexity is added.

## Preserved negative result

Per Directive 4: the pivot-response variant is kept as a failed
experiment — it shows concretely how a plausible "react to shifts"
policy destroys ~2.4 units of utility vs doing nothing, even with
oracle-grade detection.

## Commands

```powershell
$env:PYTHONPATH='.'
python scripts/world_rep_task.py run --response pivot
python scripts/world_rep_task.py run --response price
python scripts/world_rep_task.py verify
python -m pytest tests/test_world_representation.py -q
```

## Safety boundary

Synthetic-simulated only: `simulation_counts_as_real_outcome`,
`external_actions_authorized`, `scale_authorized`,
`architecture_claim_from_sim_alone` all false. This selects
representation complexity for AEAN's economic state model — it claims
nothing about real-world decision quality.
