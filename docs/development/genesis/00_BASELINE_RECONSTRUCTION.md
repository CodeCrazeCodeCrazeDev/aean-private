# GENESIS baseline reconstruction

AEAN-GENESIS-001 is a work package in AEAN-MDP-001. The immutable source baseline is `7301798659dd733d0c7770eaa826aebdaca25102` on `codex/kl-efm-research`. The new worktree started clean. Reference tips were master `d59412b`, UCR reconciliation `943e8eb`, and Devin `763a69f`. The UCR reconciliation and KL-EFM evidence are inherited. Nothing from Devin was merged.

Linux x86-64, Python 3.12.14, PyTorch 2.14.1+cpu, SQLite 3.53.1, pytest 9.1.0. The observed cgroup ceiling is 32 GiB, with four CPU equivalents, and the workspace filesystem had approximately 55 GiB free. Measurements in this environment do not establish feasibility on the 8 GB Windows target.

## Implemented paths

| Responsibility | Source and current evidence | Status |
| --- | --- | --- |
| Baseline deliberation | `scripts/decision_spine.py` calls `ops/decision_spine.py:build_context/run`. The advisory arms use Founder Tick, statistical beliefs and the dated outcome reader. Opt-in objective handoff uses `ExecutiveCore.tick` with a persistence prediction. | PARTIALLY_IMPLEMENTED |
| Research and lifecycle | `ops/research.py:ResearchEngine`, `ops/hypotheses.py:HypothesisEngine` and `ops/agent_loop.py:AgentLoop` retain separate entry points. The original lifecycle confirmation remains 0/20. | PARTIALLY_IMPLEMENTED |
| Observations and memory | `ops/perception.py:PerceptionFabric.observe` writes SQLite observations. `ops/observation_adapter.py:project_observations` reads them. `aean/memory.py:VentureWorkspace` owns venture JSONL events. A single cross-store commit is unavailable. | PARTIALLY_IMPLEMENTED |
| Authority and recovery | `ops/approvals.py` and `ops/kernel.py` retain independent execution authority. `ops/decision_trace.py:resume_checkpoint` reads venture events and scoped approval and receipt records. The original protected expansion review remains open. | PARTIALLY_IMPLEMENTED |
| Simulation | `aean/worldsystem.py:WorldSystem.step` calls `env.step` when execution is explicitly enabled. It records environment-realized results and updates summary beliefs. Its step method has no optimizer or commercial outcome verification. | EXPERIMENTAL |
| Neural substrate | `aean/model.py:build_model` routes compact Kimi or registered local HF adapters. KDA, Gated MLA, latent experts, residual mixing and economic heads are inspectable there. `aean/loop_transformer.py` remains separate. JEPA and PUCT are experimental. | EXPERIMENTAL |
| Qwen and Nanbeige | Qwen was retired per `AGENTS.md`. The current provider registry has no Qwen route. Nanbeige source remains. No approved snapshot was exercised. | LEGACY / UNVERIFIED |
| Learning | `scripts/outcome_loop.py` and `scripts/sleep_cycle.py` support attribution and consolidation. `ops/self_improve.py:SelfImproveLoop` tracks capability experiments. `training/pipeline.py` has separate offline optimization stages. No automatic weight update follows an observed commercial outcome in the baseline path. | PARTIALLY_IMPLEMENTED |
| Later-branch experience work | Devin adds `ops/economic_experience.py`, `ops/experience_dataset.py`, `ops/outcome_attribution.py` and `ops/provider_registry.py`. These implementations live on a separate branch. Its synthetic training reports do not qualify prospective adaptation or promotion. | EXPERIMENTAL |

## Baseline evidence

The verified baseline offline suite has 2,369 passes, 22 failures, 8 skips, and 4 setup errors. The KL-EFM expanded focused suite passed 160 tests. Measured tiny Kimi and Loop counts are 2,237,393 and 1,479,542, respectively. Both profiles used random weights. The tracked ranker artifacts are a different architecture.

| Checkpoint | SHA-256 |
| --- | --- |
| `data/ranker_v2.pt` | `eea9c151481fe468d82efac59af5eb12da88abfcac9fb62bfb10efeae305f895` |
| `data/ranker_v3.pt` | `ad6d7dee50b22eedea29b51c3277a10370cb9aadc0b57d1b143a5151546a022c` |

The original [program certificates](../QUALIFICATION_CERTIFICATES.json), [regression recovery inventory](../UCR_REGRESSION_INPUTS.md), [KL-EFM baseline measurements](../../research/kl_efm/EXPERIMENT_RESULTS.json), and [protected review packet](../UCR_EXPANSION_AUTHORITY_REVIEW.md) are authoritative.

## Frozen first experiment

The eligible unfinished program is UCR-1. Scope the first experiment to the existing Decision Spine model advisory arm. A scorer that yields a card and then raises must publish zero cards. An independently completed scorer should retain its cards. An unavailable scorer must leave deterministic advice available, report an error without its raw exception message, and grant zero authority. Run focused tests on the unmodified implementation, then against the smallest correction. Run the same offline regression selection and compare failed or errored test IDs against `7301798`. No result in this slice substitutes for the frozen full lifecycle.
