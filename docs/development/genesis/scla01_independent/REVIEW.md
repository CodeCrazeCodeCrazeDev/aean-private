# Independent SCLA-01 and PUCT review

**SCLA-01 qualification: NO_ADVANCE. DCA-01 confirmation: NOT_RUN.** The six-state result cannot support an attribution of the historical results to sampling noise. There are reproduced defects in the selector and the seed contract. There is no new evidence of economic value.

## Provenance and reproduction

Reviewed `20f49d525d5d1488db90fc4640c739a835cdf47a`; seed implementation `8342417be0d64017aec5ed374fb09788918bda71`; reported battery `a83da5b953381347fd05b4085f898aed7abf2843`; preliminary bottleneck verdict `8eb06bd4cb5864983082c12ade08a222e661c5cb`. CPU Linux, Python 3.12.14, Torch 2.14.1+cpu, one Torch thread. The review changes only research evidence. The optimizer probes use throwaway synthetic data and in-memory models.

From the pinned source checkout, using a Python environment with repository dependencies and setting REVIEW_DIR to the absolute directory containing this review:

```sh
git rev-parse HEAD
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONPATH=. python "$REVIEW_DIR/reproduce.py" > /tmp/scla-independent.json
cmp /tmp/scla-independent.json "$REVIEW_DIR/results.json"
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 PYTHONPATH=. python -m pytest -q tests/test_planner_boundaries.py tests/test_unified_core.py
```

Two independent processes produced byte-identical JSON, SHA-256 `417dc002d8549f6fdfda55f92935e08d8ca6f61e0c4f5d6bfde5e57b9058e8f0`. Existing focused suite, **36 passed**. [Raw observations](results.json) include ordered payloads, all scores, visits per arm, deferrals, oracle rows, and optimizer results.

**Original artifact blocker.** The pinned tree and accessible workspace lack `data/ens_core_6003.pt` and the original scan and stress JSON. The artifact is ignored and was absent from tracked history inspected. `audit/ens_checkpoint_manifest_v1.json:12` specifies 7,025,722 bytes and SHA-256 `4691373ac7a849cc92280bb0c1741345f7b81c58f4aec121e64a8d7a482c0457`. Recover the manifest-matching artifact and its embedded ranker/buffer from the originating run, with provenance, original raw measurements, and approved safe deserialization or a manifest-bound weights/buffer export. Verify the hash and ranker identity before replay. A different checkpoint cannot verify the reported rates or 45.5% to 0% saturation result.

## Numerical integrity

- **Confirmed in scope.** The ordinary optimizer and the linked unrolled optimizer returned bitwise-identical weights at seed 7, different weights at seed 8, and preserved global RNG state in all six finite trials. Four updates each. Seed 7 final losses were 0.2071429938 and 0.3046239614 respectively. The ordinary route rejected an infinite target before weight mutation. [ops/unified_core.py:135](../../../../ops/unified_core.py#L135)
- **Rejected as a general seeded-training guarantee.** In the no-chain unrolled case, seed 7 was recorded as null twice, both calls changed global RNG state, and the two final state dictionaries differed. The fallback omits the seed. [ops/unified_core.py:324](../../../../ops/unified_core.py#L324)
- **Rejected as a whole-input fail-closed guarantee.** On the linked input, replacing the first next state with infinity made that record unlinkable. The unrolled route completed and mutated weights, while the ordinary route rejected the same input. The validation happens after chain filtering. Source also links using observation equality without a done check or episode ID and lacks ordinary-path positive-weight validation. Those are separate source risks whose frequency and historical impact are unmeasured. [ops/unified_core.py:315](../../../../ops/unified_core.py#L315)
- **Unresolved for the historical battery.** Its optimizer-state item returns an inference from finite weights without reading Adam moments. Its eight-seed item records fraction finite, but the enclosing pass criterion is completion. It cannot establish optimizer-state health, a population failure rate, or full training reproducibility. [scripts/scla01_stress_battery.py:42](../../../../scripts/scla01_stress_battery.py#L42)

## Configuration and decision behavior

The script selects seeds 600, 601, 610, 611, 620, and 621, and sweeps 8 and 32 simulations at depths 1, 2, and 4. It matches the token substrate, depth-2 and eight-simulation cell, memoization, default PUCT constants, and absence of an uncertainty penalty in the named CEA bundle. It calls the planner directly, bypassing the wrapper's history setup and setting of sampled imagination from the core flag. Whether the deserialized transition happened to carry either effective setting is unresolved. The CEA manifest declares distributional imagination. The historical continuous, uncertainty-penalized frozen-artifact arm is a separate configuration. [Scan](../../../../scripts/scla01_planner_sensitivity.py#L24) [Bundle](../../../../audit/decision_bundle_manifest_v1.json) [Dispatch](../../../../ops/unified_core.py#L620)

The restored shifted probes had default configuration population 0 versus source 64, but the 64-citizen population object was restored. Root token observations matched on all six and the one-step reward, gated action, terminal flag and oracle score matched on all 66 paired branches in the substitute run. Configuration mismatch confirmed. A material difference from this mismatch on these one-step probes was rejected within the measured scope. The snapshot does not carry general simulator configuration. [Probe construction](../../../../scripts/cea01_critical_state_diag.py#L69) [Snapshot](../../../../env/economy.py#L608)

### Distinct frozen-checkpoint control

Used the earlier manifest-bound `data/frozen_artifact_v1.pt` (SHA-256 `99abc6c29bda4df5b65fdee8b378cc468202763b27f55457ccc779a453ac5fae`, provenance `6f7ba428bd4f1d8a1b16b5eefdde47cfa5b78fb6`) with pinned planner code. Restricted weights-only load. Six later transition tensors were absent, all confined to disabled citizen routing or the variance output discarded by deterministic forward. Ranker loads strictly. History is zero/static, sampled imagination and hard routing disabled, uncertainty penalty off. This control isolates deterministic contrasts and does not recreate either the selected 6003 artifact or the older complete runtime.

| Search | Token divergence neural vs persistence | Continuous divergence neural vs persistence |
| --- | ---: | ---: |
| 8 × depth 1 | 1/6 | 0/6 |
| 8 × depth 2 | 5/6 | 0/6 |
| 8 × depth 4 | 2/6 | 0/6 |
| 32 × depth 1 | 3/6 | 3/6 |
| 32 × depth 2 | 5/6 | 4/6 |
| 32 × depth 4 | 5/6 | 6/6 |

Action-ID and full-payload divergence numerators coincide in this table. They need not coincide. In the continuous eight-simulation depth-2 neural cell, seeds 610 and 611 both selected action 1 with parameters 0.25 and 0.10 respectively. Token versus continuous neural payloads differed on all six in that cell. The original script retained only IDs, so neither the identity of the historical payloads nor their coverage can be recovered from the published summary.

The selected transition and ranker produced deterministic state-dependent outputs and deterministic neural-vs-persistence differences. This rejects sampling noise as a sufficient general explanation. It does not assign a quantitative share of historical differences to any cause or verify that 6003 would show the same behavior.

## Planner defects and scope

| Finding | Disposition and raw evidence |
| --- | --- |
| Root coverage | **Confirmed.** The grid has 11 payloads across 9 action types, excluding BUY and KILL. Eight simulations cannot complete 11 root visits. In the token eight-simulation depth-2 control, distinct successful neural root visits were 3, 3, 3, 3, 6, 3 in seed order. At 32, token neural coverage was still incomplete in every measured cell. Continuous 32 covered all 11 here. Coverage counts successful backups, so failed proposals can also have zero visits. [Grid](../../../../env/trace.py#L90) [Search and backup](../../../../aean/planner.py#L777) |
| Unvisited zero-score winner | **Reproduced.** Visits [1,0,0,0], scores [-1.95,0,0,0], winner has zero visits. In the substitute continuous control both arms chose unvisited payloads on 6/6 probes at every depth with eight simulations. The result object marked all those cases deferred. [Final ranking](../../../../aean/planner.py#L827) |
| Candidate order | **Reproduced.** Reversing a four-entry equal-prior menu changed the returned action from 1 to 10 with identical visit and score arrays in positional order. Reversing two tied action-1 candidates changed 0.10 to 0.25 with both visited and both scores 0. [Traversal](../../../../aean/planner.py#L786) [Final ranking](../../../../aean/planner.py#L829) |
| Escalation | **Reproduced at selector wrappers.** Missing reward produced zero completed root backups and a deferred plan. Both continuous baseline wrappers returned the same actionable payload, action 0 with parameter 1.0. Source shows the token wrapper and UnifiedCognitiveCore return a tuple too. The separate `act_planned` helper checks escalation on another planner path. This is a simulation/advisory contract defect. No external authority-kernel bypass was tested or demonstrated. [Wrappers](../../../../eval/baselines.py#L138) [Separate path](../../../../aean/planner.py#L255) |
| Stochastic memoization | **Reproduced.** With four root visits and an explicit draw stream, no memo gives rewards 0.534923, 0.198803, 0.659212, 0.656890 and score 0.512457. Memo draws once and returns 0.534923. K3Loop can sample via `randn_like`; wrappers enable memoization; `decide` sets the sampling flag and captures its previous value without restoring it. The exact historical draw sequence remains unknown. Per-edge fixed draws could be a protocol choice if explicitly defined and labelled. They are not independent trajectory samples. [Memo key](../../../../aean/planner.py#L717) [Sampling](../../../../ops/unified_core.py#L541) |
| Oracle interpretation | **Rejected as economic ground truth for the reported search.** It gives exact one-step environment transitions under common snapshot RNG, plus the ranker's biased one-step continuation, selects the first maximum, retains only the action ID, and applies -0.95 at every `done`. The reward already includes terminal economics. A controlled time-limit case ended with cash 1.843773 and reward -0.432516, but the scan formula gave -1.382516. That formula may intentionally match the planner's synthetic dead-leaf prior; it does not measure realized return. The substitute six states had no terminal oracle branches, so the terminal penalty did not affect that control. Eight of its 66 proposed branches were gated, and raw rows preserve the realized action. Exhaustive one-step comparison ignores PUCT's budget and differs from depth 2/4. [Oracle](../../../../scripts/scla01_planner_sensitivity.py#L55) [Simulator termination](../../../../env/economy.py#L253) |

## DCA-01 pre-confirmation review

No versioned DCA-01 contract was found in the pinned tree or fetched refs (including `origin/devin/aean-genesis-rhi-skills` at `2b5eabe4ff1881484706e9169a58d7314a20c46f`). The proposal in SCLA-01's verdict is insufficient to freeze confirmation. There is no contract hash to approve. Supply the exact contract ref or artifact for review.

1. Freeze source and state-dict hashes, effective substrate/history/uncertainty flags, exact action grid and parameter representation, candidate-order rule, visit accounting, and the escalation fallback. Gate on no committed unvisited payloads and no committed deferred action. Require permutation invariance of resolved decisions or require deliberate abstention on unresolved ties. Include invalid-edge cases.
2. Separate edge-draw replay from Monte Carlo estimates. Pin RNG per paired world and independent draw per traversal when estimating a distribution. Report unique sampled edges, distinct root actions and payloads, failed edges, successful visits, and effective budgets. Give neural and persistence identical heads and search budgets, and report compute-matched comparisons as a separate view.
3. Use simulator oracle probes to localize errors, with exact payloads, requested versus executed actions, and distinct reward and continuation substitutions. Declare terminal conventions and use matched horizon and action constraints. Measure decision regret over realized branches independently of the bootstrap head.
4. Test real decision value on frozen fresh simulator worlds before any learning. Predeclare economic effect size, paired-world sample size and uncertainty method, protected-regime non-inferiority margins, survival/downside constraints, resource limits, and failure criteria. Compare with rules, persistence and ridge-MPC, and report median/P95 CPU time and peak RAM. Report all exclusions and preserve negative results.
5. Treat action divergence as a diagnostic. Neither six diagnostic states nor matching an oracle's action ID establishes a statistical or economic gain. Require controlled prospective evidence before making a real-world claim.

Keep deterministic and statistical baselines in operation. Further continual neural training requires a corrected planner and held-out evidence that changing the world model improves decisions and realized economic outcomes at an acceptable cost.
