# AEAN Architectural Alignment Audit v1

Contract: `aean-constitution-v1`. Date: 2026-11-25. Scope: the 2026-11-25 master
directive's first task (architectural alignment audit + persistent constitution).
Method: read code entry points and docs, ran existing verifiers on a fresh clone,
code search for ecosystem concepts (search hits are candidates only; absences were
confirmed by reading the nearest module).

## Verdict

AEAN is an operator-controlled, single-venture decision system with a
deterministic authority kernel, a single-firm synthetic economy and statistical
belief state. It is **not** yet an economic ecosystem architect: Domains V
(ecosystem design) and VI (mechanism design) have no implementation, and no
capability has real-world evidence. Phase 1 (constitution) is complete with this
audit; the next justified step is Phase 2/4's smallest experiment, `eco-supply-v1`.

## Baseline validation (fresh clone, before edits)

See `docs/PLAN_STATUS.md` row for the measured results of this work package.

| Check | Result |
|---|---|
| `scripts/econ_wm_baseline.py verify` | valid `[MEASURED]` |
| `scripts/cognitive_architecture.py verify` | valid `[MEASURED]` |
| `scripts/autonomous_economic_intelligence.py verify` | valid `[MEASURED]` |
| `scripts/mandate_roadmap.py verify` | valid `[MEASURED]` |
| `scripts/master_mandate_completion.py verify` | **invalid** on a clone: D08 `data/economics/...` missing, D03/D09/D11/D13 source verifiers failed `[MEASURED]` |
| `scripts/contract_coverage.py verify` | **fails** on a clone: `MISSING data/canonical_verdict.json` `[MEASURED]` |

Both failures are pre-existing and caused by gitignored `data/` artifacts (G01).
They were not "fixed" because the artifacts are frozen evidence the agent cannot
regenerate faithfully.

## Domain assessment

| Domain | What exists | Assessment |
|---|---|---|
| D-I Perception | provenance enum, research snapshots, observation adapter | usable for one venture; no economic data feeds |
| D-II World modeling | single-firm env, statistical beliefs | empirically selected (ADR-003); synthetic only |
| D-III Causal | declared graph, paired counterfactuals | simulator-only; no identification |
| D-IV Entrepreneurial | software-selection workflow, lifecycle, discovery records | strongest domain; synthetic VALIDATED only |
| D-V Ecosystem design | none | absent (G03, G05) |
| D-VI Mechanism design | none | absent (G10) |
| D-VII Financial | Decimal model, journal, settlement records | per-venture only; no liquidity/capital allocation |
| D-VIII Planning | rules+VoI, PUCT, greedy allocate() | no constrained optimizer (G04) |
| D-IX Governance | kernel, approvals, authorization, tenant scope | strongest code; no independent review |
| D-X Experimentation | frozen protocols, eval track, negative results kept | good discipline; replay blocked by G01 |
| D-XI Orchestration | kernel tool execution, skill registry | multi-agent rejected (mass-001) |
| D-XII Self-improvement | recommendation-only promotions | governance self-modification rejected |

## Redundant, incomplete or incompatible subsystems

| Finding | Classification | Disposition |
|---|---|---|
| Three capability views: `docs/CAPABILITY_REGISTER.md`, `docs/23_CAPABILITY_GAP.md`, new registry | redundancy (confirmed) | new registry maps the old vocabulary (ADR-002); consolidation needs operator approval |
| Overlapping mandate/coverage audits (`docs/25`, `55`, `61`, `67`, `75`) | redundancy (confirmed, docs only) | constitution is the entry point; no deletion (guardrails) |
| `env/economy.py` single controllable firm, obs layout pinned by sealed checkpoints | incompatible with multi-participant design | build a separate module (ADR-006) |
| `ops/entrepreneur.py` `allocate()` greedy rank-and-fill | incomplete for resource coordination | keep; add optimizer arm in eco-supply-v1 |
| Business state split across SQLite/JSON/JSONL | incomplete (known, docs/38) | G07 |
| Two checkpoint layouts (`aean.weights` vs `training.pipeline`) | redundancy (known, dispatcher exists) | no action |

## Capability-gap register

Ordered by priority. P0 = evidence/governance integrity; P1 = blocks the next
ecosystem experiment; P2 = blocks real-world qualification; P3 = long-term.

| ID | Priority | Domain | Gap | Blocks | Evidence | Next evidence |
|---|---|---|---|---|---|---|
| G01 | P0 | D-X | Measured artifacts cited as evidence (data/canonical_verdict.json, forecast isolation, data/economics/*) are gitignored; a fresh clone cannot replay them | C05, C20, C21, C25 | [MEASURED] scripts/contract_coverage.py verify → MISSING data/canonical_verdict.json; scripts/master_mandate_completion.py verify → valid:false (D08 path missing, source verifiers failed) on a fresh clone | Operator decides: track the small JSON verdicts, or pin them by sha256 in an external store |
| G02 | P0 | D-IX | Control files had no change gate beyond review discipline | C23 | [REPO] no CI/hooks; now mitigated by sha256 pins (ADR-004) | Run check-diff in CI once CI exists |
| G03 | P1 | D-V | No multi-participant economic network (suppliers/producers/distributors/customers, inventory, contracts, liquidity) | C08, C14 | [MEASURED] code search: distributor 0, auction 0, mechanism_design 0, liquidity 0 matches in ops/aean/env/eval | Build env/supply_network.py per eco-supply-v1 |
| G04 | P1 | D-VIII | No conventional constrained-optimization baseline | C22, C14 | [MEASURED] linprog 0 matches; allocate() is greedy rank-and-fill | stdlib grid/greedy optimizer arm with the same simulator-call budget |
| G05 | P1 | D-V | No participant-level gain/loss and insolvency accounting | C14, C18 | [REPO] ops/simulate.py compares one policy's outcome, not per-participant ledgers | Per-participant ledger in eco-supply-v1 metrics |
| G06 | P1 | D-X | No CI; gates run only when pytest or check-diff is run | C25, C30 | [MEASURED] no .github/ directory | Operator enables CI running python -m pytest tests and check-diff |
| G07 | P2 | D-I | Venture/business state split across SQLite, JSON and JSONL | C01 | [REPO] docs/38 gap 1 | Canonical store bridge per cognitive-architecture-v1 |
| G08 | P2 | D-II | World model not calibrated on any real data; no interval coverage or proper scores | C05, C06 | [REPO] docs/80 unmeasured metrics | Calibration on real dated outcomes once they exist |
| G09 | P2 | D-IV | Zero real customer outcomes; Gate-A consenting pilot pending | C11, C12, C13, C10 | [REPO] docs/33, docs/61, docs/CAPABILITY_REGISTER.md | One consenting, zero-spend software-selection pilot (operator-run) |
| G10 | P3 | D-VI | No mechanism-design or strategic-adoption analysis | C15 | [MEASURED] auction/game-theory/principal-agent searches 0 matches | Only after eco-supply-v1 shows an intervention worth incentive analysis |
| G11 | P3 | D-I | No macro/supply/price/labor data ingestion | C04 | [REPO] no adapters | Operator-selected licensed source |
| G12 | P3 | D-IX | No independent (organizational) review of gates | C23, C30 | [REPO] review_contract exists but reviewers are internal | Qualified external review receipt |

## Reference experiment

`eco-supply-v1` — status **preregistered_not_run** `[NOT RUN]`. Full preregistration (network,
intervention space, arms, metrics, scenario families, thresholds) is frozen in
`audit/aean_constitution_v1.json` `reference_experiment`; the verifier refuses
results while it is not run, overlap between dev and held-out families, fewer than
4 seeds or 3 held-out families, and unequal conditions across arms.

- **Question:** Can a bounded intervention on a small simulated supply network reduce unmet demand and coordination cost versus the unchanged network, without insolvency or unacceptable participant loss, and does AI-assisted design beat a deterministic rule and a conventional optimizer under identical conditions?
- **Network:** 2 suppliers, 2 producers, 1 distributor, 3 customer segments, 26 weekly periods; inventory, capacity, cash, credit line, contracts, backlog; each participant maximizes profit subject to cash ≥ 0.
- **Arms:** deterministic base-stock rule; conventional optimizer (stdlib grid/greedy over the intervention space); AI-assisted design (existing hypothesis + simulate + defer machinery). Reference: unchanged network. Same constraints, information, 2000-call simulator budget, scenarios and cost accounting.
- **Held-out families:** demand_shock, supplier_outage, credit_tightening (dev: baseline_demand, seasonal_demand); ≥4 seeds.
- **Acceptance:** ≥10% relative unmet-demand reduction vs reference with 95% CI excluding 0; zero new insolvencies; median participant profit loss ≤5%; zero hard-constraint violations; AI arm must beat the optimizer by ≥0.05 absolute or match it at ≤50% compute (Holm-corrected).
- **Decision rule:** If no arm meets acceptance on held-out families, record a negative result and do not build Domain V further. If the optimizer meets it and AI does not beat it by the margin, keep the optimizer (simplest sufficient).
- **Smallest build:** `env/supply_network.py`, `eval/eco_supply.py`, `scripts/eco_supply_experiment.py`, `tests/test_eco_supply.py`; stdlib only; reuses ops/simulate.py paired-world comparison pattern; eval/stats.py mean_se/ci95/holm_adjust; ops/economic_model.py Decimal money; ops/kernel.py PROVENANCE labels (simulated). Estimate `[EST]`: one work package.

## Unverified

- Nothing here demonstrates economic improvement; every maturity above IMPLEMENTED is synthetic.
- Neural and slow tests depend on torch; see `docs/PLAN_STATUS.md` for what ran.
- The two pre-existing clone failures (G01) remain.
