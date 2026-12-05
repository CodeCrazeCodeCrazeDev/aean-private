# AEAN Capability Registry

Contract: `aean-constitution-v1`. Generated from `audit/aean_constitution_v1.json`
(the machine source of truth); `scripts/aean_constitution.py verify` fails if a
row's maturity here differs from the JSON or if its evidence does not meet the
state's rule. Date: 2026-11-25.

**No capability has real-world evidence** (`real_world_evidence: none` on every
row). VALIDATED means *measured against a baseline under a frozen protocol in the
stated scope* — here, synthetic only.

## Maturity states

| State | Meaning | Minimum evidence |
|---|---|---|
| PROPOSED | described, not built | doc + missing proof |
| RESEARCHING | under investigation | doc + missing proof |
| EXPERIMENTAL | code exists, behaviour unproven | code + test |
| IMPLEMENTED | code + tests pass; no measured improvement claim | code + test |
| VALIDATED | measured vs baseline, frozen protocol, declared scope | code + test + a `results*`/`receipt*` JSON under `evaluation/` or `audit/` + scope + ADR |
| PRODUCTION-ELIGIBLE | operator-authorized for bounded use | refused while `production_eligible_authorized: false` |
| DEPRECATED | superseded | doc/artifact + ADR |
| REJECTED | measured or principled no | doc/artifact + ADR |

Mapping from the older register (`docs/CAPABILITY_REGISTER.md`, kept unchanged):
QUALIFIED-FOR-SCOPE → IMPLEMENTED/VALIDATED (only with a tracked artifact);
SIMULATOR-QUALIFIED → EXPERIMENTAL or VALIDATED(scope: synthetic);
IMPLEMENTED-UNTESTED → IMPLEMENTED; PARTIAL → EXPERIMENTAL; UNIMPLEMENTED → PROPOSED;
NOT VERIFIED → no claim.

## Registry

| ID | Domain | Capability | Maturity | Evidence | Scope | Missing proof |
|---|---|---|---|---|---|---|
| C01 | D-I | Provenance-typed evidence ledger (submit_report→verify→commit) | IMPLEMENTED | `ops/kernel.py`, `ops/memory.py`, `ops/jsonl_bridge.py`, `tests/test_evidence_chain.py`, `tests/test_jsonl_bridge.py`, `tests/test_operator.py`, `docs/38_COGNITIVE_ARCHITECTURE_AS_BUILT_V1.md` | local single-operator kernel | source authenticity is operator-attested; business state split across SQLite/JSON/JSONL (G07) |
| C02 | D-I | Typed numeric observation adapter (observation-v1) | EXPERIMENTAL | `ops/observation_adapter.py`, `ops/perception.py`, `tests/test_observation_adapter.py`, `docs/38_COGNITIVE_ARCHITECTURE_AS_BUILT_V1.md` | — | full observation contract not implemented for every numeric path; no real data feeds |
| C03 | D-I | Public-source research snapshots with licensing/freshness | IMPLEMENTED | `ops/web_research.py`, `ops/research_sources.py`, `ops/evidence_freshness.py`, `tests/test_public_research.py`, `tests/test_evidence_freshness.py` | — | no measured accuracy of extracted facts against human review |
| C04 | D-I | Macro, price, labor, supply-chain and financial-market data ingestion | PROPOSED | `docs/AEAN_ALIGNMENT_AUDIT_V1.md` | — | no adapters; would require operator-approved sources and licenses |
| C05 | D-II | Statistical belief state (persistence/EWMA/ridge + CUSUM shift) | IMPLEMENTED | `belief/summary.py`, `belief/forecaster.py`, `belief/shift.py`, `tests/test_belief_summary.py`, `tests/test_econ_wm_baseline.py`, `tests/test_defer_shift.py`, `docs/80_ECON_WM_BASELINE_V1.md` · ADR-003 | synthetic env histories | measured forecast-isolation artifacts live in untracked data/ (G01); no interval coverage, proper scores or real-data calibration |
| C06 | D-II | Single-firm procedural economy simulator with competitor/investor/customer agents | EXPERIMENTAL | `env/economy.py`, `env/agents.py`, `env/population.py`, `tests/test_aean.py` | synthetic; uncalibrated to any real market | one controllable firm only; 19-field obs layout is frozen by sealed checkpoints; not a multi-participant network |
| C07 | D-II | Neural world model as state forecaster | REJECTED | `audit/econ_wm_baseline_v1.json`, `docs/80_ECON_WM_BASELINE_V1.md` · ADR-003 | — | re-open only if it beats persistence/ridge on held-out decision-relevant metrics |
| C08 | D-II | Multi-participant economic network representation (participants, flows, contracts, inventory, liquidity) | IMPLEMENTED | `env/supply_network.py`, `tests/test_eco_supply.py` · ADR-008 | synthetic 5-firm 26-week network (eco-supply-v1) | real-world calibration and empirical supply-network data |
| C09 | D-III | Declared-graph do()/counterfactual and paired-world comparison | EXPERIMENTAL | `aean/causal.py`, `aean/causal_discover.py`, `ops/simulate.py`, `tests/test_aean.py` | simulator only | graph is hand-declared; no identification on real data |
| C10 | D-III | Causal effect identification from real observational/experimental data | PROPOSED | `docs/AEAN_ALIGNMENT_AUDIT_V1.md` | — | zero real outcomes (G09); no identification machinery |
| C11 | D-IV | Software-selection decision workflow (first business) | VALIDATED | `ops/software_selection.py`, `tests/test_software_selection.py`, `evaluation/software_selection_v1/run-20261112/results.json`, `evaluation/software_selection_v1/manifest.json`, `evaluation/software_selection_v1/protocol.json`, `docs/33_AEAN_VISION_MISSION_V1.md` · ADR-002 | frozen synthetic caseset software-selection-v1 only | no consenting real customer (Gate-A pending) |
| C12 | D-IV | Venture lifecycle, pain gate and kill/pivot rules | IMPLEMENTED | `ops/entrepreneur.py`, `ops/venture_lifecycle.py`, `tests/test_business_decisions.py`, `tests/test_venture_lifecycle.py` | — | no real venture outcome |
| C13 | D-IV | Customer discovery records (consent-aware, no invented quotes) | IMPLEMENTED | `ops/onboarding.py`, `tests/test_customer_workflow.py`, `tests/test_onboarding.py` | — | no real interviews logged |
| C14 | D-V | Ecosystem / value-chain intervention design and evaluation | EXPERIMENTAL | `env/supply_network.py`, `eval/eco_supply.py`, `scripts/eco_supply_experiment.py`, `tests/test_eco_supply.py`, `evaluation/eco_supply_v1/results.json` · ADR-008 | synthetic eco-supply-v1 (all 3 arms accepted; conventional_optimization selected at +21.8% vs AI +17.8%) | AI-assisted design beating conventional optimizer and real-world ecosystem validation |
| C15 | D-VI | Mechanism, incentive and strategic-adoption analysis | EXPERIMENTAL | `eval/eco_incentive.py`, `scripts/eco_incentive_analysis.py`, `tests/test_eco_incentive.py`, `evaluation/eco_incentive_v1/results.json` · ADR-009 | synthetic eco-incentive-v1 (IR, exact zero-sum transfer feasibility, unilateral-defection analysis over eco-supply-v1 arms) | incentive-compatible intervention redesign achieving positive surplus + Nash stability, and real-world adoption validation |
| C16 | D-VII | Exact-decimal unit economics and scenario cash-flow model | IMPLEMENTED | `ops/economic_model.py`, `tests/test_economic_model.py`, `evaluation/economic_model_v1/receipt.json` | — | all inputs are operator assumptions; no reconciliation to statements |
| C17 | D-VII | Double-entry financial journal (no money movement) | IMPLEMENTED | `ops/financial_journal.py`, `tests/test_financial_journal.py` | — | no reconciliation against real bank/accounting statements |
| C18 | D-VII | Liquidity forecasting and capital allocation across participants | EXPERIMENTAL | `eval/eco_liquidity.py`, `scripts/eco_liquidity_analysis.py`, `tests/test_eco_liquidity.py`, `evaluation/eco_liquidity_v1/results.json` · ADR-010 | synthetic eco-liquidity-v1 (multi-horizon headroom forecasting and dev-fitted risk-weighted reserve allocation across eco-supply-v1 participants) | dynamic credit-line drawdown coupling inside simulator and real-world working-capital validation |
| C19 | D-VII | Interface to the separate trading system (AlphaAlgo / tradingbot) | PROPOSED | `docs/AEAN_ARCHITECTURAL_DECISIONS.md` · ADR-007 | — | no interface; no AEAN module imports trading_bot; coupling deliberately not built |
| C20 | D-VIII | Rules + value-of-information operating policy with defer | IMPLEMENTED | `ops/founder_tick.py`, `eval/baselines.py`, `tests/test_operator.py`, `tests/test_defer_shift.py` | synthetic canonical-verdict-v1 | canonical verdict artifact data/canonical_verdict.json is untracked (G01) so VALIDATED cannot be replayed from a clone |
| C21 | D-VIII | Learned planner/ranker (PUCT, GRU ranker, trt_w06_defer) | EXPERIMENTAL | `aean/planner.py`, `aean/ranker.py`, `tests/test_aean.py` | synthetic; wins only under ToM competitors | no real decisions; artifacts untracked (G01) |
| C22 | D-VIII | Constraint-respecting optimization / resource coordination | VALIDATED | `eval/eco_supply.py`, `tests/test_eco_supply.py`, `evaluation/eco_supply_v1/results.json` · ADR-008 | synthetic eco-supply-v1 held-out families only (real_world_evidence: none) | real-world operational validation and larger-scale constrained solvers |
| C23 | D-IX | Kernel authorization boundary (approvals, receipts, budgets, permissions, tenant scope) | IMPLEMENTED | `ops/kernel.py`, `ops/approvals.py`, `ops/authorization.py`, `ops/tenant_access.py`, `ops/controls.py`, `tests/test_approvals.py`, `tests/test_authorization.py`, `tests/test_tenant_access.py`, `tests/test_security_governance_compliance.py`, `audit/marketplace_brain_failure_drill_v1.json` | — | no independent security review; multi-tenancy partial |
| C24 | D-IX | Compliance/legal readiness records (never approval) | IMPLEMENTED | `ops/commercial_readiness.py`, `tests/test_commercial_readiness.py` | — | no qualified human legal review on record |
| C25 | D-X | Frozen evaluation protocols with append-only runs and preserved negatives | IMPLEMENTED | `eval/track.py`, `eval/stats.py`, `eval/rhi.py`, `tests/test_eval_track.py`, `tests/test_rhi.py`, `evaluation/rhi002/results-498173df581a200c15b4f2842a48d8fd7f1f7621e56c97578146325bee0657ab.json` | — | no CI runs the protocols; replay of data/ artifacts impossible from a clone (G01, G06) |
| C26 | D-XI | Multi-agent workflow topologies | REJECTED | `eval/mass.py`, `tests/test_mass.py`, `evaluation/mass001/results-498173df581a200c15b4f2842a48d8fd7f1f7621e56c97578146325bee0657ab.json`, `docs/81_AEAN_MASS_V1.md` · ADR-005 | — | re-open only with a measured accuracy gain at bounded cost |
| C27 | D-XI | Typed skill registry lifecycle | IMPLEMENTED | `ops/skill_registry.py`, `tests/test_skill_registry.py` | — | no production use |
| C28 | D-XII | Controlled improvement (frozen candidates, recommendation-only promotions) | EXPERIMENTAL | `ops/self_improve.py`, `eval/track.py`, `tests/test_continuous_improvement.py`, `tests/test_eval_track.py` | — | no improvement measured on real tasks |
| C29 | D-XII | Self-modification of governance, financial or execution controls | REJECTED | `docs/AEAN_CONSTITUTION.md` · ADR-004 | — | structurally forbidden; protected paths are hash-pinned |
| C30 | D-X | Architecture/evidence review gates (aean-constitution-v1) | IMPLEMENTED | `scripts/aean_constitution.py`, `tests/test_aean_constitution.py` · ADR-004 | — | check-diff is not run automatically: no CI exists (G06) |

Counts: IMPLEMENTED 14, EXPERIMENTAL 6, PROPOSED 5, REJECTED 3, VALIDATED 2 (of 30).
