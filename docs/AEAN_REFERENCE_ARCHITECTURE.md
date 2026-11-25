# AEAN Reference Architecture

Contract: `aean-constitution-v1`. Date: 2026-11-25. Grounded in the as-built
map `docs/38_COGNITIVE_ARCHITECTURE_AS_BUILT_V1.md` (`cognitive-architecture-v1`)
and the contract index `docs/24_CONTRACT_INDEX.md`. Every row is labelled
**EXISTS** (code + tests in the repo, `[REPO]`) or **PROPOSED** (`[NOT RUN]`).
Maturity per capability: `docs/AEAN_CAPABILITY_REGISTRY.md`.

## 1. Implemented components

AEAN today is a **modular monolith**: advisory cognitive responsibilities around
one deterministic, SQLite-backed authority kernel. No component is an autonomous
service.

| Layer | Modules | Status |
|---|---|---|
| Authority kernel | `ops/kernel.py` (tasks, budgets, permissions, evidence store, event log, `PROVENANCE`), `ops/approvals.py`, `ops/authorization.py`, `ops/controls.py`, `ops/invariants.py`, `ops/role_policy.py`, `ops/tenant_access.py` | EXISTS |
| Evidence & memory | `ops/memory.py`, `ops/jsonl_bridge.py`, `ops/claim_graph.py`, `ops/evidence_freshness.py` | EXISTS |
| Perception | `ops/perception.py`, `ops/observation_adapter.py`, `ops/web_research.py`, `ops/research_sources.py` | EXISTS (partial contract) |
| Belief / world state | `belief/summary.py`, `belief/forecaster.py`, `belief/shift.py`; `aean/worldstate.py`, `aean/worldsim.py`, `aean/worldsystem.py` | EXISTS |
| Synthetic economy | `env/economy.py` (one controllable firm, 19-field obs), `env/agents.py` (competitors, investors, `CustomerSegment`), `env/population.py` (parameter citizens, not LLM agents) | EXISTS, synthetic |
| Causal / counterfactual | `aean/causal.py` (declared graph, `do()`), `aean/causal_discover.py`, `ops/simulate.py` (paired worlds, `compare`, `robust_rank`, `check_leakage`) | EXISTS, simulator only |
| Planning & decision | `ops/founder_tick.py` rules + VoI, `aean/planner.py` PUCT, `aean/ranker.py`, `ops/entrepreneur.py` (`allocate()` greedy rank-and-fill) | EXISTS |
| Entrepreneurial workflow | `ops/software_selection.py` (first business), `ops/venture_lifecycle.py`, `ops/onboarding.py`, marketplace registries (`ops/package_registry.py`, `ops/work_orders.py`, `ops/quotes.py`) | EXISTS |
| Finance | `ops/economic_model.py` (Decimal scenarios), `ops/financial_journal.py`, `ops/settlement.py` (`payment_executed: False` constant) | EXISTS, no money movement |
| Evaluation | `eval/track.py`, `eval/stats.py` (`mean_se`, `ci95`, `holm_adjust`), `eval/baselines.py`, `eval/harness.py`, `eval/tier3.py`, `eval/rhi.py`, `eval/mass.py`, `evaluation/*` frozen protocols | EXISTS |
| Learning | `training/wm_pretrain.py`, `training/pipeline.py`, `ops/self_improve.py` (recommendation-only) | EXISTS |
| Operator surface | `cockpit/` (FastAPI, 127.0.0.1) | EXISTS |
| Review gates | `scripts/aean_constitution.py`, `scripts/contract_coverage.py`, per-contract verifiers | EXISTS |

## 2. Proposed long-term architecture

The north-star flow, mapped to what exists:

| Step | Existing machinery | Status |
|---|---|---|
| Economic observation | perception, research snapshots | EXISTS (no macro/supply feeds, C04) |
| Economic state representation | belief state; single-firm env | EXISTS single-firm; network PROPOSED (C08) |
| Structural problem discovery | `ops/market_opportunity.py`, pain gate | EXISTS for one venture |
| Causal hypothesis formation | hypothesis bridge, declared causal graph | EXISTS, simulator only |
| Opportunity identification | entrepreneur scan, marketplace candidates | EXISTS |
| Ecosystem design generation | — | PROPOSED (C14, eco-supply-v1) |
| Economic simulation | `ops/simulate.py`, `env/economy.py` | EXISTS single-firm |
| Multi-participant impact analysis | — | PROPOSED (G05) |
| Financial and resource feasibility | economic model, journal | EXISTS per venture |
| Risk and institutional validation | commercial readiness, review queue | EXISTS (no qualified review) |
| Strategic decision selection | rules + VoI + defer | EXISTS |
| Human governance and authorization | approvals, authorization receipts | EXISTS |
| Controlled implementation | kernel `execute_tool`, draft-only adapters | EXISTS (L0-L1) |
| Real-world outcome measurement | manual outcome, outcome orders | EXISTS, zero real outcomes |
| Failure analysis and learning | sleep cycle, reopen-on-outcome, eval track | EXISTS |
| Revised economic understanding | belief update | EXISTS, synthetic only |

Proposed additions stay inside the monolith, in the existing directories, and only
after their experiment justifies them: `env/supply_network.py` (network state),
`eval/eco_supply.py` (three-arm evaluation). No new services, agents or
dependencies are proposed.

## 3. Data and control flows

```
observation (perception/research) --> evidence report --> kernel verify --> commit (provenance-typed)
          |                                                                   |
          v                                                                   v
belief state / env simulation --> options + counterfactuals --> decision envelope (advisory)
                                                                              |
                                          approvals.request  <----------------+
                                                |  operator approves (human)
                                                v
                                kernel.execute_tool (permission + budget check, receipt)
                                                |
                                   outcome record (observed, operator-attested) --> belief update
```

Control never flows from a model to execution without the approval and
authorization-receipt path. Simulated values carry `simulated`/`counterfactual`
provenance and are never committed as `observed`.

## 4. Core interfaces

- **Evidence:** `submit_report → verify → commit` (`ops/kernel.py`); provenance enum `PROVENANCE`.
- **Authority:** `approvals.request/approve/execute`; `authorization-v1` scoped, expiring, revocable receipts.
- **Simulation:** `EconomyEnv.snapshot/restore`; `Simulator.compare(policies, axes, seed)`, `robust_rank`, `check_leakage`.
- **Finance:** `ops/economic_model.py` scenario evaluation (Decimal); journal postings.
- **Evaluation:** frozen protocol JSON + append-only run records; `eval/stats.py` statistics.
- **Contracts:** `audit/*.json` + `scripts/<contract>.py verify` + `tests/test_<contract>.py`, indexed in `docs/24_CONTRACT_INDEX.md`.

## 5. Economic world-model boundaries

- Selected representation: structured state + persistence/EWMA/ridge (ADR-003). The
  neural world model is rejected as a forecaster (1/19 fields won).
- `env/economy.py` models one controllable firm against heuristic agents; it is a
  hypothesis generator, not a calibrated model of any market. Its 19-field layout is
  frozen by sealed checkpoints, so multi-participant work goes in a new module.
- Declared causal edges and `do()` on the simulator are not causal proof.
- Nothing is calibrated on real economic data (G08).

## 6. Agent responsibilities

"Agents" are responsibilities inside one process, not autonomous actors
(`cognitive-architecture-v1`): perception, memory, reasoning, world model,
forecasting, self model, planning, experimentation, metacognition — all advisory.
`env/agents.py` agents are simulated market participants. Multi-agent workflow
topologies are REJECTED for now (ADR-005, mass-001).

## 7. Simulation and evaluation layers

1. Unit/contract tests (`python -m pytest tests`).
2. Contract verifiers (`scripts/*.py verify`), coverage (`scripts/contract_coverage.py`).
3. Frozen evaluation protocols (`evaluation/*`, `canonical-verdict-v1`, `eval-track-v1`) with seeds, held-out cells, Holm correction.
4. Paired counterfactual simulation (`ops/simulate.py`).
5. Real outcome measurement (operator-attested; currently none).

## 8. Security boundaries

- Kernel is the only path to side effects; permission and budget are checked before any tool call.
- Live adapters are `live`-marked and operator-run only; the agent prepares approval items.
- PII only under `data/private/` (gitignored).
- Control files are sha256-pinned by `aean-constitution-v1` (constitution §8).
- No trading coupling (ADR-007); `settlement-v1` never moves money.

## 9. Gaps and technical debt

See the prioritized register in `docs/AEAN_ALIGNMENT_AUDIT_V1.md`. Most material:
untracked measured artifacts break replay from a clone (G01); no multi-participant
network, optimizer or participant ledger (G03-G05); no CI (G06); fragmented
business state (G07); zero real outcomes (G09).
