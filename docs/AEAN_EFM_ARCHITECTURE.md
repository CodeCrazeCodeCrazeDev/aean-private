# AEAN-EFM Hybrid v1 Architecture

Status: **active reference** (`efm-econ-bench-v1`, 2026-11-25). Companion to
the ecosystem-architect constitution (`docs/AEAN_CONSTITUTION.md`,
`docs/AEAN_CAPABILITY_REGISTRY.md`, `docs/AEAN_ARCHITECTURAL_DECISIONS.md`
on PR #2) and the as-built cognitive map
(`docs/38_COGNITIVE_ARCHITECTURE_AS_BUILT_V1.md`).

## 1. Core Architectural Principle

**Pretrained intelligence + economic specialization + external world
modeling + modular experts + controlled learning + independent governance.**

- Initial foundation backbone: **Qwen/Qwen3.5-2B** (`aean/qwen.py`), frozen
  weights, no premature surgery on attention/FFN/residual layers.
- Do not instantiate separate neural models or microservices per logical
  box; use the smallest justified stdlib/Python implementation.
- Separate language generation from economic arithmetic, world-state
  storage, policy authorization, and external execution.

## 2. Logical Architecture Mapped to Repository Modules `[REPO]`

| Logical Layer | Implementation | Status |
|---|---|---|
| Foundation backbone (Qwen3.5-2B) | `aean/qwen.py`, `aean/hf_route.py`, `scripts/qwen_snapshot.py` | Implemented; weights `missing` on fresh clone (never auto-downloaded); real-weight `rhi-002`/`rhi-003` receipts committed |
| Model-independent provider interface | `aean/efm_provider.py` (`ModelProvider`, `DeterministicFakeProvider`, `OpenAICompatibleProvider`, `LocalQwenProvider`) | Implemented & tested (`tests/test_efm_provider.py`) |
| Legacy brain / escalation adapters | `ops/brain.py`, `aean/escalation.py`, `eval/qwen_provider.py` | Preserved unchanged |
| Persistent economic world model | `ops/efm_vertical_slice.py` (`EconomicWorldStore`, SQLite + hash-chained `state_transitions`) + `belief/` statistical forecasters | Implemented & tested (`tests/test_efm_vertical_slice.py`); multi-participant network simulator remains `PROPOSED` |
| Verified numerical & economic tools | `ops/efm_vertical_slice.py` (`VerifiedEconomicTools`, exact `Decimal`) + `ops/economic_model.py`, `ops/financial_journal.py` | Implemented & tested |
| Economic simulation | `env/economy.py`, `env/population.py`, `aean/sandbox.py`, `aean/worldsim.py` | Experimental (single-firm synthetic) |
| Independent policy & governance | `ops/efm_vertical_slice.py` (`PolicyAuthorizationGate`) + `ops/kernel.py`, `ops/approvals.py`, `ops/authorization.py`, `ops/controls.py`, `ops/settlement.py` | Implemented; `execution_authorized: false`, `payment_executed: false` structural |
| Evaluation & controlled learning | `scripts/efm_econ_bench.py`, `eval/track.py`, `eval/rhi.py`, `ops/self_improve.py` | Implemented; real-world evidence `none` |
| Bounded iterative reasoning controller | `ops/efm_reasoning_controller.py` (`run_iterative_economic_decision`) | Implemented & tested (`tests/test_efm_reasoning_controller.py`); software orchestration only, not a neural Loop Transformer |

## 3. Exact System Interfaces

### 3.1 `ModelProvider` (`aean/efm_provider.py`)

- Input: `ModelRequest(task_id, prompt, system_prompt, schema_name, budget_mode, max_tokens, timeout_s, temperature, allowed_tools, metadata)`.
- Budget modes (orchestration policies, not native Qwen features): `FAST`
  (128 tok / 1 tool / 10s), `STANDARD` (256 / 3 / 30s), `DEEP` (512 / 6 /
  60s), `RESEARCH` (1024 / 10 / 120s).
- Output: `ModelResponse(status, provider_name, model_id, model_revision, raw_text, parsed_json, tool_proposals, rejected_tool_proposals, demoted_epistemic_claims, prompt_tokens, completion_tokens, latency_ms, error)`.
- Invariants:
  - Models cannot self-declare `observed`, `grounded`, `verified`, or
    `confirmed`; `validate_structured_response` demotes them to
    `model_prediction`.
  - Tool proposals outside `allowed_tools` or exceeding `max_tool_calls`
    are rejected and never executed.

### 3.2 `EconomicWorldStore` (`ops/efm_vertical_slice.py`)

- SQLite tables: `participants`, `resources`, `relationships`, `events`,
  `constraints`, `outcomes`, `state_transitions`.
- Every row records `epistemic_type` in `{observed, extracted,
  statistical_estimate, model_prediction, causal_hypothesis,
  simulation_assumption, unverified_conjecture}`, `source_id`, and
  `recorded_at`.
- `ProvenanceViolationError` blocks any non-`observed` write from
  overwriting an `observed` row.
- `state_transitions` is sha256 hash-chained (`verify_transition_chain`).

### 3.3 `VerifiedEconomicTools` (`ops/efm_vertical_slice.py`)

- `compute_unit_economics(unit_price, unit_cost, fixed_costs, monthly_units)`
- `check_liquidity_and_capacity(cash_available, order_cost, min_cash_reserve, capacity_units, requested_units)`
- `evaluate_participant_outcomes(participant_net_flows)` — flags any
  participant with negative net surplus (`any_participant_harmed`).

### 3.4 Five-Stage Governance Separation (`run_economic_decision_slice`)

1. **Model proposal** (`ModelProvider.complete`)
2. **Mathematical evaluation** (`VerifiedEconomicTools` against SQLite
   observed state)
3. **Policy authorization** (`PolicyAuthorizationGate.evaluate` — checks
   missing facts, arithmetic match, liquidity reserve, capacity, budget
   cap, participant harm, and forbidden autonomous payment)
4. **External execution** — structurally disabled (`executed: False`)
5. **Outcome / audit recording** — appends to `state_transitions` without
   mutating `observed` facts.

### 3.5 Bounded Iterative Reasoning Controller (`ops/efm_reasoning_controller.py`)

`run_iterative_economic_decision(store, provider, scenario, ...)` wraps the
same provider/store/tools/gate in an explicit software-level loop:

`INITIAL_ANALYSIS -> HYPOTHESIS_GENERATION -> EVIDENCE_COLLECTION ->
ECONOMIC_SIMULATION -> CRITICAL_EVALUATION -> REVISION ->
INDEPENDENT_VERIFICATION -> FINAL_DECISION` or
`ABSTENTION_OR_ESCALATION`.

- Reasoning modes are orchestration budgets, not neural features: `FAST`
  (1 iteration), `STANDARD` (2), `DEEP` (4), `RESEARCH` (6), each with token,
  time, and cumulative tool-call limits.
- Revision happens only for repairable outcomes (malformed provider output,
  arithmetic mismatch, missing/unsupported action) with an explicit
  `continuation_reason`; verified economic rejections, abstentions, provider
  unavailability, repeated output, no progress, and budget exhaustion
  terminate fail-closed.
- Every iteration and the final decision are appended to the SQLite
  `state_transitions` audit chain as `model_prediction`; execution and
  payment remain structurally disabled.
