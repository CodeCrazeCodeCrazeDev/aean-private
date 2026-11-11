# 03 — Competing architecture specifications (AWI)

Status: specification, Phase-0/1 scope. 2026-11-08.

The mandate (§3) requires comparing three architectures under matched
data, capacity, training and inference compute. This document pins the
minimum implementable form of each for the Phase-1 hidden-mechanism
experiment; fuller instantiations scale up only if evidence gates clear.

## Architecture A — Universal World Model

One shared transition function `T(s_t, a_t) -> s_{t+1}` across all
environments; environment identity enters only through observations.

- Phase-1 instance: `RidgeTransition` fit on pooled D=0 transitions
  (`belief.forecaster`). ~ (F·B+16)×F·B weights ≈ 330k, closed-form fit,
  O(D²) fit cost, O(F·B) inference. `[REPO]`
- Neural variant for later phases: `AEANModel` wm head (`aean_tiny`),
  but note it currently loses to ridge on 18/19 fields `[MEASURED]`.
- Strengths: simplest, cheapest inference, already the reigning baseline.
- Weakness under test: no mechanism to revise itself when env dynamics
  add a variable its input schema lacks.

## Architecture B — Independent specialized world models

K separate transition models `{T_k}`, external controller picks one by
environment id or a selector.

- Phase-1 instance: two ridges — `T_0` fit on settle_delay=0 data,
  `T_3` fit on settle_delay=3 data — selected by an oracle or by the
  detector's lag estimate. This arm collapses into "retrain_plain"
  (a specialist refit on shifted data without new structure).
- Cost: same per-model as A; K× storage/fit; selection adds the same
  detection problem C solves anyway.
- Hypothesis: B ≈ retrain_plain. If retrain_plain ≈ constructed, B is
  sufficient and C is unjustified complexity (mandate §20.15).

## Architecture C — Adaptive World Intelligence (candidate)

Shared core (belief state + mechanism library) + constructor lifecycle:
RETRIEVE (load ridge + mechanism candidates) → COMPOSE (augment
transition with candidate mechanism) → SPECIALIZE (refit on shifted
evidence) → PROPOSE → TEST (held-out paired eval) → PROMOTE/REJECT.

- Phase-1 instance: `awi.constructor.ModelConstructor` over a finite
  mechanism library `{SettlementDelay(d): d ∈ 0..6}` — a typed grammar,
  not code generation (mandate §5).
- Shared state: flat 19-field obs + history window (lagged revenue);
  not slot-structured this phase — slot hypothesis H-STRUCT-E1 deferred.
- Overhead: mechanism scan is O(episodes × candidates) — trivially cheap;
  honest accounting reported in results.

## Arm mapping to mandate baselines (§14)

| Mandate | This experiment |
|---|---|
| B0 statistical + deterministic controller | `PersistTransition` (reported) + rules_policy |
| B1 conventional GRU WM | deferred — repo prior says ridge ≥ GRU-class here; a small GRU arm can be added if ridge wins |
| B4 fixed ensemble/model-selection | `retrain_plain` specialist (Architecture B) |
| B5 AWI with model construction | `constructed` arm (Architecture C) |
| B6/B7 discovery + resource allocation | later phases, gated on this result |

## Matched-conditions guarantees

- Same training transitions for all learner arms (same collector, same
  seeds); shifted-eval episodes drawn once per eval seed and reused
  paired across arms (same axes, same noise via restore).
- Capacity reported per arm; ridge arms deliberately share the base
  featurizer so differences are attributable to the mechanism, not
  features.
- Inference cost per decision reported; constructor's own overhead
  reported separately (mandate §8: allocator/constructor that costs more
  than it saves fails).
