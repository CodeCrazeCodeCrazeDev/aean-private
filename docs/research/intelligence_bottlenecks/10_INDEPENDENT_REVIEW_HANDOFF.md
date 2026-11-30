# IBR-1 — independent review handoff

## What is claimed

1. The execution graph has been reconstructed with component-influence verdicts (`01_BASELINE_RUNTIME.md`) — structural, `[REPO]`-grade evidence.
2. The bottleneck ranking (`08`) rests on: canonical verdict v1, E1/E3/E4 experiments, forecast-isolation contract measurements, and the X6 data-scaling experiment run in this investigation — all `[MEASURED]`.
3. The selection of B1+B3 as the remediation target, and the frozen correction design (`09`).
4. Branch validation: the measurement infrastructure reproduces the historical qualitative pattern on this branch (oracle ceiling 1.00, rules far below, puct strong only under ToM).

## What is NOT claimed

- No claim that synthetic decision quality transfers to real economic judgment.
- No claim that any learned component is deployable — the canonical verdict is NO-ADVANCE and nothing here overturns it.
- No remediation implementation — only a frozen design. No UCR/AST/ECA gate is bypassed or weakened.
- No fresh multi-seed confirmation of X6 (single seed per scale — see limitations).

## How to review

| Artifact | Review focus |
|---|---|
| `01_BASELINE_RUNTIME.md` | verify the influence verdicts by re-tracing read paths in `ops/cognitive_runtime.py` and `ops/agent_loop.py` — every "No" verdict is falsifiable by naming one consumer |
| `02_HYPOTHESIS_REGISTRY.json` | check falsification conditions are genuinely capable of falsifying |
| `03_FROZEN_EXPERIMENT_PROTOCOL.json` | confirm freezing discipline: no post-hoc arm edits |
| `04_ORACLE_SUBSTITUTION_RESULTS.json` | recompute numbers from `data/e1_merged.json`, `data/e3_results.json`, `data/e4_merged.json` (megaplan worktree) |
| `05_EXPERIENCE_LEARNING_RESULTS.json` | structural findings only — verify the absence claims in code |
| `06_DATA_CAPACITY_SCALING.md` | reproduce: `PYTHONPATH=. python scripts/ibr_data_scaling.py --out data/ibr_x6_scaling.json` (~6 min, CPU) |
| `07_WORLD_MODEL_DIAGNOSIS.md` | cross-check against `docs/80_ECON_WM_BASELINE_V1.md` contract and `scripts/forecast_baselines.py` |
| `08_BOTTLENECK_RANKING.md` | check every ranking input traces to a measurement or a structural proof |
| `09_REMEDIATION_EXPERIMENT.md` | review the frozen design BEFORE any implementation — the pass conditions must not be edited afterward |
| `data/canonical_verdict.json` | the NO-ADVANCE verdict this investigation confirms rather than overturns |

## Reproduction commands

```bash
# X6 data scaling (this investigation's new measurement)
PYTHONPATH=. python scripts/ibr_data_scaling.py --scales 10,20,40 --out data/ibr_x6_scaling.json

# bakeoff validation (slow — puct evaluation ~9 min/table on 8GB CPU box)
PYTHONPATH=. python scripts/baseline_bakeoff.py --quick --tables in_distribution,shifted_tom,shifted_citizens --out data/ibr_validation_bakeoff.json

# forecast isolation references
PYTHONPATH=. python scripts/forecast_baselines.py --ckpt <wm-checkpoint>
```

## Resource measurements of the investigation itself

- X6 scaling experiment: ~6 CPU-minutes total (60.6+83.7+190.2 s across 3 scale points).
- Validation bakeoff: >40 CPU-minutes in quick mode, dominated by PUCT search evaluation (~530–565 s per table) — itself a finding: **search-based evaluation cost is the throughput bottleneck of this research program on commodity hardware**, even though it is not a decision-quality bottleneck.
- Machine: 8.48 GB RAM, no CUDA, torch single-threaded.

## Weakest links a reviewer should attack first

1. **X6 single-seed limitation** — the scaling curve should be re-run with 3 seeds before the representation verdict is treated as final.
2. **Quick-mode validation divergence** — quick settings (20 train episodes, horizon 18) are harsher than canonical; qualitative pattern reproduces, absolute numbers differ. A full-protocol validation is hours of CPU.
3. **The oracle-gap interpretation** — env_oracle uses true dynamics for evaluation; whether its 0.94–1.00 represents an achievable policy class or an information-theoretic upper bound unreachable by any causal policy deserves scrutiny (the oracle is not causally constructible; the real ceiling is lower, unknown).
4. **Integration-gap remediation economics** — the claim that wiring is "moderate cost" is an estimate `[EST]`, not measurement.
