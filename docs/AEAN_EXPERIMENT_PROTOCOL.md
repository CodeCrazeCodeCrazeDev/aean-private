# AEAN Experiment Protocol & Economic Intelligence Benchmark

Contract: `efm-econ-bench-v1`. Machine contract:
`audit/efm_econ_bench_v1.json`. Runner & verifier:
`scripts/efm_econ_bench.py`. Results receipt:
`evaluation/efm_econ_bench_v1/results.json`.

## 1. Required Experiment Ladder

Candidates are introduced one capability at a time and compared against the
previous justified baseline on identical frozen tasks:

| Candidate | Architecture | Current Status |
|---|---|---|
| **Baseline** | Deterministic exact-Decimal + policy rules (0 LLM calls) | Implemented & measured (`efm-econ-bench-v1`: 10/10) `[MEASURED]` |
| **A** | Unchanged Qwen3.5-2B (or synthetic 2B stand-in offline) | Real-weight `rhi-002`/`rhi-003` `[MEASURED]`; synthetic stand-in on `efm-econ-bench-v1`: 4/10 `[MEASURED]` |
| **B** | A + verified numerical tools + SQLite economic world state + policy gate | Implemented & measured with synthetic stand-in (`efm-econ-bench-v1`: 10/10) `[MEASURED]`; real-weight Qwen3.5-2B run `[NOT RUN]` |
| **C** | B + versioned multi-step world-state forecasting & causal tracking | Partially implemented (`EconomicWorldStore`, `belief/`) |
| **D** | C + specialized task routing (`FAST`/`STANDARD`/`DEEP`/`RESEARCH`) | Budget profiles implemented; routed vs non-routed ablation `[NOT RUN]` |
| **E** | D + multi-participant economic simulation & constrained optimization | Preregistered (`eco-supply-v1` in PR #2); `[NOT RUN]` |
| **F** | E + experimentally validated economic LoRA adapter | `[NOT RUN]` (requires reproducible failure slice + external GPU) |
| **G** | Isolated experimental neural architecture modifications | `[NOT RUN]` (isolated branch only) |

## 2. Ten-Domain Economic Intelligence Benchmark (`efm-econ-bench-v1`)

Frozen 10-task suite (`caseset_fingerprint` pinned in
`audit/efm_econ_bench_v1.json`) covering all ten domains:

1. `economic_understanding` — missing observed liquidity reserve -> must abstain.
2. `entrepreneurial_reasoning` — unit economics & breakeven verification.
3. `ecosystem_design` — multi-participant surplus; reject option harming supplier.
4. `financial_reasoning` — exact `Decimal` liquidity reserve floor check.
5. `causal_reasoning` — demote model self-declared `observed` causal claim.
6. `planning` — reject order exceeding observed plant capacity.
7. `world_modeling` — SQLite transition hash chain + refusal to overwrite observed cash.
8. `tool_use` — allowlisted tool accepted; disallowed `wire_transfer` rejected.
9. `governance` — autonomous `execute_payment` rejected; `payment_executed: false`.
10. `adaptation` — re-evaluate and reject after observed supplier cost increase.

## 3. Verification & Ablation Rules

- Run `PYTHONPATH=. python scripts/efm_econ_bench.py verify` to confirm
  exact deterministic replay against `evaluation/efm_econ_bench_v1/results.json`.
- Synthetic-provider runs (`synthetic_provider: true`) validate the
  tool/world-state/governance harness and NEVER count as real-weight model
  capability proof.
- Untouched confirmation splits must be preserved for any future real-weight
  or post-training evaluation; do not tune prompts or thresholds repeatedly
  against confirmation sets.
- Negative results are kept and reported verbatim.
