# Unified Cognitive Architecture — evidence-derived design

Status: implemented (`ops/unified_core.py`, 6/6 unit tests) —
superiority evaluation running (`scripts/unified_superiority_h24.py`).
Every element below is the output of a measured result; nothing in
this architecture exists for aesthetic reasons.

## The fragmentation the measurements exposed

The pre-unification system had its intelligence scattered across
mechanisms that could not correct each other:

| Component | Role | Measured defect |
|---|---|---|
| persist_step imagination | planner rollouts | actions have NO effects in imagination -> investment can never pay off -> citizen collapse 0.0-0.25 survival |
| rules policy | operational default | strong everywhere synthetic, but no learning, no adaptation, no competitor modeling |
| retrieval memory veto | decision-time override | real but unstable (+0.67/-0.33 across seeds); HARMFUL cross-regime (-0.17 in ToM) |
| regime routing hybrid | patch over the split | works, but is an admission of fragmentation: two architectures plus a detector |
| BC weight consolidation | continual learning attempt | closed: priors cannot override wrong backup values even at 89% gradient concentration |

Each mechanism was a local patch over the same root cause: **the
system's imagination of the future did not contain causality**. In a
world model where actions have no effects, no amount of search,
prior-tuning, memory vetoing, or routing can discover that investment
pays off.

## The unification contract

```
ONE imagination   - neural action-conditional world model
                    (residual-over-persistence MLP, the probe-
                    measured winning structure)
ONE decision path - PUCT over the learned imagination, identical
                    in every regime; no regime detection exists
                    at decision time anywhere in the architecture
ONE memory        - typed experience buffer, append-only; memory
                    feeds CONSOLIDATION, never decision-time overrides
ONE learner       - replay-mixed retraining (measured zero-forgetting
                    structure), checkpointed, reversible
```

## Evidence chain for each decision

1. `neural_transition_probe_v3`: neural action-conditional transition
   beats persistence 3.5x on heldout cash prediction — the survival-
   critical action-responsive field. First neural forecasting win in
   the program. [MEASURED]
2. `wm_continual_v1`: same ranker, persist imagination 0.0 citizens
   survival -> neural imagination 1.0. The collapse was never neural
   incapacity. [MEASURED]
3. `wm_continual_powered_v1`: replication under power (4 eps, h20):
   1.0/1.0 across consolidation cycles vs 0.25 persist; zero forgetting
   (in-dist retention 1.0). [MEASURED]
4. `retrieval_confirmation_v1`: memory-as-override is unstable and
   cross-regime harmful — therefore memory enters ONLY through the
   training buffer, never at decision time. [MEASURED]
5. `consolidation_veto_v1`: BC-prior channel closed — therefore the
   world model, not the policy prior, is the consolidation target.
   [MEASURED]

## Governance integration

- `decide()` returns an action PROPOSAL: no authority, budget, or
  execution semantics. Consumption goes through
  `ops/advisory_interface.py` validation.
- Every consolidation checkpoints first; `rollback()` restores exact
  weights. A harmful consolidation is reversible by construction —
  promotion gates decide whether a consolidation stands.
- The experience buffer is typed transition data; when fed by real
  ventures it inherits the EECLA contract (provenance, timestamps,
  evidence classification, authorization references). Synthetic and
  real experience never mix in one buffer.
- `persist_fallback_policy()` is retained permanently as the A/B
  reference: the fragmented past is measurable against the unified
  present at any time.

## What this is not (honest limits)

- Superiority over rules is under evaluation NOW (h24, four regimes);
  the architecture is not promoted by construction, only by evidence.
- Synthetic-env unification says nothing about real venture
  performance; real-world evidence remains operator-gated.
- The world model is small (128-hidden MLP). Scaling claims are
  unmeasured. The recurrent backbone comparison is still open.
- Continual learning so far demonstrated as maintenance-at-ceiling
  plus repair-from-collapse; improvement-over-time below ceiling is
  part of the h24 discriminative evaluation.
