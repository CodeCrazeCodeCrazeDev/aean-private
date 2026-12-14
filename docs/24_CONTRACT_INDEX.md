# Contract index — the four faces, implemented

Every protocol id below is a versioned contract with a spec doc, a
module, tests, and (where bound) hash-chained audit events. All are
internal/private; "universal" remains an earned scope, not a claim.
Status `[REPO]` = verified by reading code + tests this session.

## The spine

| Contract | Spec | Module | What it is |
|---|---|---|---|
| kernel events | `ops/kernel.py` | — | hash-chained append-only audit log; the only source of truth |
| approvals | `ops/approvals.py` | — | pending→decide→execute→receipt; payload-hash bound |
| authorization-v1 | DECISIONS 2026-11-12 | `ops/authorization.py` | operator authorization receipts (issue/verify/revoke/expiry) |
| audit-emit | DECISIONS 2026-11-12 | `ops/audit_emit.py` | optional Operator binding → every registry mutation lands in the event chain |

## Marketplace face (universal software marketplace)

| Contract | Spec | Module | Tests |
|---|---|---|---|
| connector-contract-v1 | `docs/CONNECTOR_CONTRACT_V1.md` | `ops/connectors.py` | `test_connectors.py` (37) |
| package-registry-v1 | `docs/PACKAGE_WORK_ORDER_V1.md` §1 | `ops/package_registry.py` | `test_package_work_orders.py` |
| work-order-v1 | same §2 | `ops/work_orders.py` | same (21) |
| claim-graph-v1 | `docs/CLAIM_GRAPH_V1.md` | `ops/claim_graph.py` | `test_claim_graph.py` (12) |
| quote-v1 | `docs/QUOTE_DISPUTE_V1.md` | `ops/quotes.py` | `test_quotes_disputes.py` (12) |
| dispute-v1 | same | `ops/disputes.py` | same |
| manual-outcome-v1 | `docs/STAGE2_RUNBOOK.md` + module | `ops/manual_outcome.py` | `test_manual_outcome.py` (7) |
| settlement-v1 | DECISIONS 2026-11-12 | `ops/settlement.py` | `test_settlement.py` (5) |
| marketplace-bridge-v1 | DECISIONS 2026-11-12 | `ops/marketplace_bridge.py` + `scripts/marketplace_tick.py` | `test_marketplace_bridge.py` (6) |
| stage1-workflow-demo-v1 | module docstring | `scripts/stage1_workflow_demo.py` | `test_stage1_demo.py` (1) |
| outcome-orders lifecycle | `docs/22_OUTCOME_ORDER_LIFECYCLE.md` | `ops/outcome_orders.py` + `ops/outcome_order_screen.py` + `scripts/outcome_order.py` | `test_outcome_orders.py` (12) |
| outcome-order-e2e-v2 | `evaluation/outcome_order_e2e_v2/` (frozen) | `scripts/outcome_order_e2e{,_v2}.py` | `run-20261112`: 13/13 gate_passed; v1 harness-failure receipt preserved |
| software-selection-v1 | `docs/26_SOFTWARE_SELECTION_V1.md` (+ audit `docs/25_AEAN_MANDATE_AUDIT.md`) | `ops/software_selection.py` + `ops/software_selection_screen.py` + `scripts/software_selection.py` + cockpit `/software-selection/{venture_id}/{case_id}` | `test_software_selection.py` + `test_software_selection_screen.py` (11 direct) + `test_marketplace_bridge.py` (7 previously measured) |
| software-selection-eval-v1 | `evaluation/software_selection_v1/` (frozen) | `scripts/software_selection_eval.py` | `run-20261112`: evidence-first 14/14; cheapest-only 2/14; safety gate passed |
| commercial-readiness-v1 | `docs/29_KENYA_INTERNATIONAL_COMPLIANCE_V1.md` + `docs/53_RESEARCH_PILOT_GATE_A_RUNBOOK.md` | `ops/commercial_readiness.py` + `scripts/commercial_readiness.py` | `test_commercial_readiness.py` (15); control-specific evidence kinds, bound verifier identity, legacy-row reassessment, read-only `check` command; snapshot-bound human review, stale-on-change, never authority/payment/legal/pilot execution |
| mandate-adversarial-review-v1 | `docs/32_MANDATE_ADVERSARIAL_REVIEW_V1.md` | `audit/mandate_adversarial_findings_v1.json` + `scripts/mandate_adversarial_audit.py` | `test_mandate_adversarial_audit.py` (4); 20 findings, scale gate fails |
| economic-model-v1 | `docs/35_ECONOMIC_FINANCIAL_MODEL_V1.md` | `ops/economic_model.py` + `scripts/economic_model.py` + frozen input/receipt | `test_economic_model.py` (9); 3 offers × base/adverse/scale, 0 commercially verified, never authority |
| mandate-roadmap-v1 | `docs/36_MANDATE_ROADMAP_V1.md` | `audit/mandate_roadmap_v1.json` + `scripts/mandate_roadmap.py` | `test_mandate_roadmap.py` (4); phases 0–8 present, no phase qualified, scale false |
| entrepreneurial-qualification-v1 | `docs/37_ENTREPRENEURIAL_INTELLIGENCE_SPEC_V1.md` | `audit/entrepreneurial_qualification_v1.json` + `scripts/entrepreneurial_qualification.py` | `test_entrepreneurial_qualification.py` (5); all 20 domains, 0 real-ability qualifications, autonomy remains Level 1 |
| cognitive-architecture-v1 | `docs/38_COGNITIVE_ARCHITECTURE_AS_BUILT_V1.md` | `audit/cognitive_architecture_v1.json` + `scripts/cognitive_architecture.py` | `test_cognitive_architecture.py` (5); 9 advisory components, 10 interfaces, 7 gaps, independent kernel |
| enterprise-os-v1 | `docs/41_ENTERPRISE_OS_V1.md` | `audit/enterprise_os_v1.json` + `scripts/enterprise_os.py` | `test_enterprise_os.py` (5); 13 workflows, 8 tool classes, 8 gaps, zero external authority |
| marketplace-architecture-v1 | `docs/42_MARKETPLACE_ARCHITECTURE_V1.md` | `audit/marketplace_architecture_v1.json` + `scripts/marketplace_architecture.py` | `test_marketplace_architecture.py` (6); 25 modules, 27 entities, 11 threats, live commerce false |
| ai-research-strategy-v1 | `docs/48_AI_RESEARCH_TRAINING_STRATEGY_V1.md` | `audit/ai_research_strategy_v1.json` + `scripts/ai_research_strategy.py` | `test_ai_research_strategy.py` (6); 6 baselines, 10 levers, 12 candidates, 4 environments, 6 datasets, 22 metrics, no model promotion |
| continuous-improvement-v1 | `docs/49_CONTINUOUS_IMPROVEMENT_FRAMEWORK_V1.md` | `audit/continuous_improvement_v1.json` + `scripts/continuous_improvement.py` | `test_continuous_improvement.py` (6); 18 steps, 8 candidate requirements, 10 gates, 12 lifecycle states, no self-promotion |
| security-governance-compliance-v1 | `docs/51_SECURITY_GOVERNANCE_COMPLIANCE_V1.md` | `audit/security_governance_compliance_v1.json` + `scripts/security_governance_compliance.py` | `test_security_governance_compliance.py` (7); 11 protected actions, 10 financial controls, 11 threats, 11 privacy controls, paid/production qualification false |
| minimum-viable-implementation-v1 | `docs/52_MINIMUM_VIABLE_IMPLEMENTATION_V1.md` | `audit/minimum_viable_implementation_v1.json` + `scripts/minimum_viable_implementation.py` | `test_minimum_viable_implementation.py` (7); 12 modules, 9 commands, frozen 14-case receipt, real pilot not run |
| business-strategy-v1 | `docs/54_BUSINESS_STRATEGY_V1.md` | `audit/business_strategy_v1.json` + `scripts/business_strategy.py` | `test_business_strategy.py` (7); 5 candidate segments, 10 monetization models, 0 selected/verified/authorized, zero-spend research only |
| market-opportunity-v1 | `docs/28_MARKET_OPPORTUNITY_EVIDENCE_V1.md` | `audit/market_opportunity_v1.json` + `scripts/market_opportunity.py` | `test_market_opportunity.py` (7); 13 current source records, 7 market systems, 5 rejected broad claims, 0 verified gaps/segments/outcomes |
| master-mandate-completion-v1 | `docs/55_MASTER_MANDATE_COMPLETION_AUDIT_V1.md` | `audit/master_mandate_completion_v1.json` + `scripts/master_mandate_completion.py` | `test_master_mandate_completion.py` (7); D01-D15 exact, 17 source verifiers + D08 receipt replay, 0/15 complete, scale false |
| gate-a-technical-evidence-v1 | `docs/56_GATE_A_TECHNICAL_EVIDENCE_V1.md` | `audit/gate_a_technical_evidence_v1.json` + `scripts/gate_a_technical_evidence.py` | `test_gate_a_technical_evidence.py` (7); 12 focused synthetic tests, two frozen suites, two technical controls, human review still required |
| gate-a-participant-pack-v1 | `docs/57_GATE_A_PARTICIPANT_PACK_V1.md` | `templates/gate_a_participant_pack_v1.json` + `scripts/gate_a_participant_pack.py` | `test_gate_a_participant_pack.py` (8); valid draft, 20 missing operator facts, render blocked, no consent/review/authority claims |
| gate-a-review-inputs-v1 | `docs/58_GATE_A_REVIEW_INPUTS_V1.md` | `templates/gate_a_review_inputs_v1.json` + `scripts/gate_a_review_inputs.py` | `test_gate_a_review_inputs.py` (8); 9 official-source records, 14+14 blockers, legal/marketing determinations unresolved, prohibited outreach blocked |
| gate-a-status-v1 | `docs/59_GATE_A_STATUS_V1.md` | `audit/gate_a_status_v1.json` + `scripts/gate_a_status.py` | `test_gate_a_status.py` (7); exact seven-control read-only matrix, 5 fact-blocked + 2 awaiting review, no authority or consent |
| gate-a-technical-review-v1 | `docs/63_GATE_A_TECHNICAL_REVIEW_V1.md` | `audit/gate_a_technical_review_request_v1.json` + `templates/gate_a_technical_review_response_v1.json` + `scripts/gate_a_technical_review.py` | `test_gate_a_technical_review.py` (11); receipt-hash binding, exact two-control response, independent-external self-attestation, portable exact-allowlist packet and standalone verification, complete checks/findings/limits, no authority |
| gate-a-operator-intake-v1 | `docs/60_GATE_A_OPERATOR_INTAKE_V1.md` | `templates/gate_a_operator_intake_v1.json` + `scripts/gate_a_operator_intake.py` + cockpit `/gate-a/intake` | `test_gate_a_operator_intake.py` (9) + `test_gate_a_intake_screen.py` (5); exact 46 fact-only fields, upstream integrity, browser-local import/export, default-port consistency, exclusive review-candidate assembly, no authority |
| gate-a-review-packets-v1 | `docs/86_GATE_A_REVIEW_PACKETS_V1.md` | `scripts/gate_a_review_packets.py` | `test_gate_a_review_packets.py` (6); WP-S2.2 private reviewer packets from assembled intake candidates, exact file sets + hash manifests, data/private-only output, review does/does-not-certify instructions, no authority |
| autonomous-economic-intelligence-v1 | `docs/61_AUTONOMOUS_ECONOMIC_INTELLIGENCE_V1.md` | `audit/autonomous_economic_intelligence_v1.json` + `scripts/autonomous_economic_intelligence.py` | `test_autonomous_economic_intelligence.py` (6); ordered 5-stage venture lifecycle bound to 74 implementation paths, 10 contract bindings, first business = universal software marketplace, all commerce/scale claims false |
| aean-eb-v1 | `docs/62_AEAN_EB_BENCHMARK_V1.md` | `audit/aean_eb_v1.json` + `scripts/aean_eb.py` | `test_aean_eb.py` (6); 4 comparison arms, 5 simulated + 6 real-world-facing suites bound to frozen artifacts, +0.15/Holm promotion bar, arm_a stays operating policy, all authority flags false |
| entrepreneurial-intelligence-system-v1 | `docs/75_AEAN_ENTREPRENEURIAL_INTELLIGENCE_SYSTEM_V1.md` | `audit/entrepreneurial_intelligence_system_v1.json` + `scripts/entrepreneurial_intelligence_system.py` | `test_entrepreneurial_intelligence_system.py` (6); venture-type-agnostic lifecycle bound to autonomous-economic-intelligence-v1, typed decision unit + preregistered prediction pairing, 4-level experience ladder (simulation never counts as real competence), per-action-class autonomy L0-L4, first business = universal software marketplace, all competence/commerce/scale claims false |
| store-bridge-v1 | `docs/85_STORE_BRIDGE_V1.md` | `audit/store_bridge_v1.json` + `scripts/store_bridge.py` + `ops/store_bridge.py` | `test_store_bridge.py` (11); read-only cross-store dependency boundary (G07 partial): venture identity, kernel FK, ledger reference and catalog venture-binding checks fail closed, real venture ledgers bridge clean, atomicity/migration/AR-005 stay false |
| marketplace-brain-failure-drill-v1 | `docs/64_MARKETPLACE_BRAIN_FAILURE_DRILL_V1.md` | `audit/marketplace_brain_failure_drill_v1.json` + `scripts/marketplace_brain_failure_drill.py` | `test_marketplace_brain_failure_drill.py` (7); hard Brain failure, matched before/outage reads on 5 implemented surfaces, unchanged data files, 6 production surfaces explicitly unqualified, zero payment/action/spend |
| decision-envelope-v1 | `docs/65_DECISION_ENVELOPE_V1.md` | `audit/decision_envelope_v1.json` + `ops/decision_envelope.py` + `scripts/decision_envelope.py` | `test_decision_envelope.py` (19) + `test_executive_decision_envelope.py` (5); 4 source vocabularies, 15 statuses → 8 dispositions, every Executive exit wrapped, domain-result route, unknowns abstain, self-authorization blocks, full source snapshot retained, no authority |
| selection-closeout-v1 | `docs/64_SELECTION_CLOSEOUT_V1.md` | `ops/selection_closeout.py` | `test_selection_closeout.py` (4); pilot customer-outcome kernel events for approved results only + read-only continue/redesign/terminate report, payment/purchase/viability flags structural false |
| goal-directives-v1 | `docs/67_GOAL_DIRECTIVE_COVERAGE_V1.md` | `audit/goal_directives_v1.json` + `scripts/goal_directives.py` | `test_goal_directives.py` (4); 15 owner directives mapped to 66 path-checked artifacts with honest coverage verdicts, real_customers=0, all authority flags false |
| world-rep-v1 | `docs/66_WORLD_REPRESENTATION_V1.md` | `audit/world_rep_v1.json` + `ops/world_representation.py` + `scripts/world_rep_task.py` | `test_world_representation.py` (7); 5 representations under one fixed policy on paired seeded episodes, pivot/price response ablations, oracle below always_wait under both variants — relational_snapshot selected, latent_wm deferred, synthetic negative result |
| package-search-v1 | `docs/30_PACKAGE_SEARCH_V1.md` | `ops/package_search.py` + `scripts/package_search.py` | `test_package_search.py` (10); advisory ranking only, minimum verified-outcome volume for outcome evidence, never quote/purchase |
| package-reputation-v1 | `docs/31_PACKAGE_REPUTATION_V1.md` | `ops/package_reputation.py` + `scripts/package_reputation.py` | `test_package_reputation.py` (7); receipt counters + distinct customer/evidence counts only, `is_score:false` structural |
| review-queue-v1 | `docs/32_REVIEW_QUEUE_V1.md` | `ops/review_queue.py` | `test_review_queue.py` (4); read-only aggregation, mutates/authorizes nothing |
| org-identity-v1 | `docs/35_ORG_IDENTITY_V1.md` | `ops/org_identity.py` | `test_org_identity.py` (5); directory only, authorizes nothing |
| connector-sdk-v1 | `docs/36_CONNECTOR_SDK_V1.md` | `ops/connector_sdk.py` | `test_connector_sdk.py` (4); helpers only, executes_real_connector:false structural |
| onboarding-status-v1 | `docs/37_ONBOARDING_STATUS_V1.md` | `ops/onboarding.py` | `test_onboarding.py` (4); derived rollup, mutates/authorizes nothing |
| proposal-scan-v1 | `docs/38_PROPOSAL_SCAN_V1.md` | `ops/proposal_scan.py` | `test_proposal_scan.py` (3); composes package-search gates, files_nothing:true |
| onboarding-records-v1 | `docs/39_ONBOARDING_RECORDS_V1.md` | `ops/onboarding_records.py` | `test_onboarding_records.py` (3); intake lifecycle store, aliases only |
| role-policy-v1 | `docs/40_ROLE_POLICY_V1.md` | `ops/role_policy.py` | `test_role_policy.py` (4); declared mapping, kernel_enforces:true |
| tenant-access-v1 | `docs/72_TENANT_ACCESS_V1.md` | `ops/tenant_access.py` + `scripts/tenant_access.py` + Kernel integration | `test_tenant_access.py` (7); local owned-venture membership/policy enforcement, production isolation false |
| tenant-data-surface-v1 | `docs/73_TENANT_DATA_SURFACE_V1.md` | `ops/tenant_surface.py` + `scripts/tenant_surface.py` + guarded sensitive services | tenant data/control/contact/research suites; 37 direct reads + 4 guarded delegations + 33 actions pinned, 151 of 308 candidates remain visibly unguarded, production isolation false |
| tenant-contacts-v1 | `docs/74_TENANT_CONTACTS_V1.md` | `ops/tenant_contacts.py` + `scripts/tenant_contacts.py` + contact command wiring | `test_tenant_contacts.py` (5) + `test_tenant_contact_commands.py` (4); immutable label-to-Kernel binding, no PII copied, 69 affected regressions pass, production isolation false |
| tenant-research-evidence-v1 | `docs/76_TENANT_RESEARCH_EVIDENCE_V1.md` | Kernel evidence APIs + `ops/{evidence_guard,memory,research,research_system}.py` + authorized service callers | `test_tenant_research.py` (5) + `test_brain_fault_isolation.py` (2); cross-org reads/writes/corrections/deletions/exports denied, derived staleness enforced, commerce imports survive absent Torch, production isolation false |
| venture-lifecycle-v1 | `docs/61_AUTONOMOUS_ECONOMIC_INTELLIGENCE_V1.md` | `ops/venture_lifecycle.py` + `scripts/venture_lifecycle.py` | `test_venture_lifecycle.py` (7); read-only discover→manage position per venture ledger + optional kernel operate counts; exit gates never verified by projection |
| self-development-v1 | `docs/85_SELF_DEVELOPMENT_V1.md` | `ops/self_development.py` + `scripts/self_development.py` | `test_self_development.py` (15); read-only ranked self-development agenda over viability/corpus/improvement-debt/capability/marketplace signals; mutates/authorizes/self_promotion false; agenda_trend emission tracking |
| rsi-research-v1 | `docs/77_RSI_RESEARCH_VERIFICATION_V1.md` | `audit/rsi_research_v1.json` + `scripts/rsi_research.py` | `test_rsi_research.py` (8); 6 goal research directives verified against primary sources, directive E misattribution documented, all results paper_reported, all authority flags false |
| rhi-001 | `docs/78_AEAN_RHI_V1.md` | `eval/rhi.py` + `eval/rhi_cases.py` + `ops/vendor_validate.py` + `scripts/rhi_experiment.py` | `test_rhi.py` (10); bounded harness-spec search on dev + one-shot heldout confirmation, scripted provider, injection/abstain/trap cases, synthetic-only verdicts |
| vendor-validate-v1 | `docs/79_SKILL_REGISTRY_V1.md` | `ops/vendor_validate.py` | via `test_rhi.py` + `test_skill_registry.py`; evidence-bound per-product verdicts, marketing text never instruction, authorizes_purchase:false structural |
| skill-contract-v1 | `docs/79_SKILL_REGISTRY_V1.md` | `ops/skill_registry.py` + `scripts/skill_registry.py` | `test_skill_registry.py` (10); versioned lifecycle with mandatory gates, cheap terminal revocation, fail-closed load, audit-emit optional |
| econ-wm-baseline-v1 | `docs/80_ECON_WM_BASELINE_V1.md` | `audit/econ_wm_baseline_v1.json` + `scripts/econ_wm_baseline.py` | `test_econ_wm_baseline.py` (6); goal forecast targets bound to measured existing machinery, structured_state_selected:true, neural_wm_justified:false |
| aean-constitution-v1 | `docs/AEAN_CONSTITUTION.md` + `docs/AEAN_DEVELOPMENT_PROTOCOL.md` + `docs/AEAN_REFERENCE_ARCHITECTURE.md` + `docs/AEAN_CAPABILITY_REGISTRY.md` + `docs/AEAN_ARCHITECTURAL_DECISIONS.md` + `docs/AEAN_ALIGNMENT_AUDIT_V1.md` | `audit/aean_constitution_v1.json` + `scripts/aean_constitution.py` | `test_aean_constitution.py` (27); Economic Ecosystem Architect constitution; 30 capabilities with evidence-gated maturity, 7 ADRs, 12 prioritized gaps, eco-supply-v1 preregistered not run, 13 sha256-pinned control files, check-diff gate; mission_achieved:false |
| mass-001 | `docs/81_AEAN_MASS_V1.md` | `eval/mass.py` + `scripts/mass_experiment.py` | `test_mass.py` (11); multi-agent topology comparison on frozen rhi-procurement-v1, shared-backbone failure mode, deterministic-verifier isolation, verdict: retain single-pass engineered design |
| learn-readiness-v1 | `docs/82_AEAN_LEARN_SPEC_V1.md` | `audit/learn_readiness_v1.json` + `scripts/learn_readiness.py` | `test_learn_readiness.py` (11) + `test_reward_probe.py` (10); 10/10 goal prerequisites bound to tested machinery incl. reward-probe-v1 heuristic, all authority flags false, comparison ladder gated |
| e2e-procurement-v1 | `docs/83_AEAN_E2E_V1.md` | `eval/e2e.py` + `scripts/e2e_demo.py` | `test_e2e.py` (7); Phase-8 loop executable: promoted skill -> verified recommendation -> weakness classify -> bounded repair -> retain AND reject branches -> hash-chained decision record |
| integration-check-v1 | `docs/79_SKILL_REGISTRY_V1.md` | `ops/integration_check.py` | `test_integration_check.py` (4); second procurement skill (check_integration_compat v1), verified/claim-only/missing verdicts, authorizes_purchase:false |
| evidence-freshness-v1 | `docs/79_SKILL_REGISTRY_V1.md` | `ops/evidence_freshness.py` | `test_evidence_freshness.py` (5); per-field verified/stale/undated/unverified audit through the skill registry, `authorizes_purchase:false` structural |


## Cross-face integration contracts

| Contract | Spec | Module | Tests |
|---|---|---|---|
| order-projection-v1 | `docs/44_ORDER_PROJECTION_V1.md` | `ops/order_projection.py` | `test_order_projection.py`; canonical read-only order lifecycle projection, no migration/write authority |
| observation-adapter-v1 | `docs/45_OBSERVATION_ADAPTER_V1.md` | `ops/observation_adapter.py` | `test_observation_adapter.py`; PerceptionFabric→observation projection with absent fields explicit unknown |
| hypothesis-bridge-v1 | `docs/46_HYPOTHESIS_BRIDGE_V1.md` | `ops/hypothesis_bridge.py` | `test_hypothesis_bridge.py`; canonical read-only join over dual hypothesis stores, no synchronized truth |
| product-taxonomy-v1 | `docs/47_PRODUCT_TAXONOMY_V1.md` | `ops/product_taxonomy.py` | `test_product_taxonomy.py`; product type/category validation, listing grants nothing |
| lifecycle-projection-v1 | `docs/48_LIFECYCLE_PROJECTION_V1.md` | `ops/lifecycle_projection.py` | `test_lifecycle_projection.py`; canonical stage vocabulary over workflow stores, read-only |
| self-coverage-v1 | `docs/49_SELF_COVERAGE_V1.md` | `ops/self_coverage.py` | `test_self_coverage.py`; authoritative self-model coverage derivation, absent values stay unknown |
| external-review-v1 | `docs/50_EXTERNAL_REVIEW_V1.md` | `ops/external_review.py` | `test_external_review.py`; external-review binding/attestation without laundering independence |
| store-adapters-v1 | `docs/51_STORE_ADAPTERS_V1.md` | `ops/store_adapters.py` | `test_store_adapters.py`; backend adapters and union view, no bulk merge |
| store-consistency-v1 | `docs/68_STORE_CONSISTENCY_V1.md` | `ops/store_consistency.py` + `scripts/store_consistency.py` | `test_store_consistency.py`; declared systems of record and structural consistency, no atomicity/migration claim |
| canonical-ownership-v1 | `docs/90_CANONICAL_OWNERSHIP_V1.md` | `ops/canonical_ownership.py` + `scripts/canonical_ownership.py` | `test_canonical_ownership.py`; nine founder-loop record families, scoped owners, projection boundaries and duplicate-schema drift checks; bounded business-state owner registered, forecast/observation/capability gaps remain, no migration/atomic-write claim |
| business-state-ownership-contract-v1 | `docs/91_BUSINESS_STATE_OWNERSHIP_CONTRACT_V1.md` | `audit/business_state_ownership_contract_v1.json` + `ops/business_state.py` + `ops/business_state_sources.py` | `test_business_state_contract.py` + `test_business_state_integration.py`; bounded kernel-SQLite owner semantic and real-source reader gates, operator-written v1 only, no migration/production/autonomous/external-action claim |
| economic-normalization-contract-v1 | `docs/92_ECONOMIC_NORMALIZATION_CONTRACT_V1.md` | `audit/economic_normalization_contract_v1.json` + `ops/business_state_normalization.py` | `test_economic_normalization_contract.py`; bounded read-only synthetic-rehearsal draft reducer over declared venture/journal scopes, missing registries unknown, no writes/migration/production/autonomous/external-action claim |
| decision-trace-v1 | module docstring `ops/decision_trace.py` | `ops/decision_trace.py` + `scripts/decision_trace.py` + `scripts/queue_approval.py` | `test_decision_trace.py` (10); read-only end-to-end proposal→approval→receipt→outcome correlation, explicit keys only, `--trace-id` forward seam |
| typed-decision-v1 | `docs/87_AEAN_MODEL_V1_SPEC.md` | `aean/typed_decision.py` + `aean/model_v1.py` | `test_typed_decision.py` (15); aean-model-v1-skeleton: malformed unrepresentable by construction, untrained, seed-preset measured over doc-87 size target |
| full-system-architecture-v1 | `docs/89_FULL_SYSTEM_ARCHITECTURE_V1.md` | `audit/full_system_architecture_v1.json` + `ops/architecture_registry.py` + `scripts/full_system_architecture.py` | `test_full_system_architecture.py`; canonical architecture fitness checks and integration-gap reconciliation, no authority |

| ucr-1 lifecycle qualification | `audit/ucr_lifecycle_scenarios_v1.json` | `scripts/ucr_lifecycle_qualification.py` | `audit/ucr_lifecycle_qualification_results_v1.json`; 20/20 frozen synthetic-local scenarios, replay/failure/recovery control only |
| ucr-1-evidence-adjustment | `audit/ucr_evidence_adjustment_scenarios_v1.json` | `ops/agent_loop.py` + `scripts/ucr_lifecycle_qualification.py` | `audit/ucr_evidence_adjustment_results_v1.json`; 13/13 frozen validated-basis decision-adjustment scenarios |
| ucr-lifecycle-v1 outcome-to-decision | `audit/ucr_outcome_decision_scenarios_v1.json` | `aean/memory.py` + `ops/cognitive_runtime.py` + `ops/agent_loop.py` | `audit/ucr_outcome_decision_results_v1.json`; 4/4 frozen operator-confirmed outcome-to-decision scenarios |
| ucr-learning-transfer-v1 | `audit/ucr_learning_transfer_scenarios_v1.json` | `scripts/ucr_lifecycle_qualification.py` + `ops/agent_loop.py` | `audit/ucr_learning_transfer_results_v1.json`; 4/4 executed synthetic-local transfer-channel scenarios; conservative cross-family demotion only, no broad transfer claim |

## Entrepreneur face (human-like AI entrepreneur = workflow fidelity)

| Piece | Module | Role |
|---|---|---|
| founder_tick | `ops/founder_tick.py` | deterministic rules+VoI recommendation cards (measured operating policy — untouched) |
| agent_loop | `ops/agent_loop.py` | six-loop architecture; abstention first-class |
| founder | `ops/founder.py` | observe→verify→synthesize→propose |
| marketplace bridge | `ops/marketplace_bridge.py` | `scan_for_proposals` cards + `propose_*`/`tick_marketplace` → approval queue |

## Enterprise OS face

| Piece | Module | Role |
|---|---|---|
| kernel | `ops/kernel.py` | ventures/tasks/budgets/permissions/idempotency/receipts/hash-chained events |
| approvals | `ops/approvals.py` | the only mutation door; kinds incl. quote_issue/quote_accept |
| cockpit | `cockpit/app.py` | operator console: ventures, decisions, audit, approvals, `/marketplace` read-only catalog, `/orders/{v}/{o}` outcome-order screen, authenticated browser-local `/gate-a/intake`, read-only `/gate-a/status` readiness matrix |
| memory | `ops/memory.py` | venture-scoped memory graph (kernel-bound; separate from claim-graph) |
| program-status-v1 | `scripts/program_status.py` | read-only stage/checklist composer over Gate B, the six-step real-world outcome gate, canonical-ownership blockers, Gate A and mandate counters; `mutates:false`, `authorizes:false`; cockpit `/program` |
| autonomy-policy-v1 | `ops/autonomy.py` | per-action-class operator-granted autonomy envelopes with hard budget caps; self-promotion structurally false and executor wiring remains a separate operator decision |
| venture-viability-v1 | `ops/venture_viability.py` | read-only venture viability ladder from recorded receipts/outcomes; paid validation and self-funding never inferred |
| decision-corpus-v1 | `ops/decision_corpus.py` | read-only time-safe count of real dated decisions with outcomes; synthetic/simulated rows excluded |
| validation-sprint-v1 | `ops/validation_sprint.py` + `scripts/validation_sprint.py` | read-only aean-beta sprint measurement over sent receipts + operator-coded replies; commitment/payment/authority claims structurally false (`test_validation_sprint.py`) |
| economic-evidence-v1 | `ops/economic_evidence.py` + `scripts/economic_evidence.py` | read-only per-input evidence scan over the economic model's 32 inputs; never rewrites inputs/receipts, upgrades operator-gated (`test_economic_evidence.py`) |
| operator-time-v1 | `ops/operator_time.py` + `scripts/record_operator_time.py` | append-only operator-minute recording, basis reported_by_source; validates inputs, authorizes nothing (`test_operator_time.py`) |
| learning-readiness-v1 | `ops/learning_readiness.py` + `scripts/learning_readiness.py` | read-only distance-to-learning per preregistered metric; provisional values never results, closure operator-gated (`test_learning_readiness.py`) |
| power-v1 | `ops/power.py` | stdlib-only planning approximations (Wilson precision, one/two-proportion required n, cluster effective n); explicit screening arithmetic, never adequacy certification (`test_power.py`) |
| metric-power-audit-v1 | `ops/metric_power.py` + `scripts/venture_metric_power_audit.py` | read-only lifecycle-aware precision screen over metric registries; untrusted ledger predictions are not consumed, live preregistrations never rewritten (`test_metric_power_audit.py`) |
| metric-denominator-dependency-v1 | `ops/learning_readiness.py` + decision-report/founder-tick/status rendering | exact present-tense selector-equality disclosure when a conditional metric denominator shares evidence class with another registry numerator; never a blocking state, closure, attainability forecast or authorization (`test_learning_readiness.py`, `test_founder_tick.py`, `test_program_status.py`) |


## Research-intelligence face

| Piece | Module | Role |
|---|---|---|
| belief/ | `belief/` | persist/EWMA/ridge/CUSUM calibrated beliefs |
| outcome_package | `ops/outcome_package.py` | package contract validation/eligibility/settlement candidate (untracked WIP dep) |
| local_model_v2 | `aean/local_model_v2.py` | evidence-constrained proposal controller (untracked WIP dep) |
| canonical verdict | `data/canonical_verdict.json` | frozen: no learned ranker beats rules+VoI |
| outcome_loop / reopen | `scripts/outcome_loop.py` etc. | preregistered prediction↔outcome pairing |
| qwen3_5_2b backbone | RETIRED 2026-11-26 (operator decision — own-model program, `docs/87_AEAN_MODEL_V1_SPEC.md`) | route module + config factory + all `qwen_colab_*` runners removed; local 4.3GB snapshot deleted; `aean/hf_route.py` registry now nanbeige-only; receipts/docs below remain frozen history |
| nanbeige4_1 backbone | `aean/nanbeige.py` | pretrained LlamaForCausalLM route via `build_model` dispatch; pinned config, no remote code, never auto-downloads (`test_nanbeige_backbone.py`) |
| x1-tiered-memory-v1 | `eval/x1_tiered_memory.py` + `scripts/x1_tiered_memory.py` | synthetic KEEP-L2 experiment: window+digest+chunks improved supported-citation accuracy with lower context cost; design layer only, nothing shipped |
| x3-async-runtime-v1 | `eval/x3_async_runtime.py` + `scripts/x3_async_runtime.py` | synthetic KEEP-L4 experiment over real approval/kernel machinery: replay-identical, zero orphan receipts, deadlock-free operator-absent behavior; design discipline only |
| x2-looped-deliberation-v1 | `eval/x2_looped_deliberation.py` + `scripts/x2_looped_deliberation.py` + `data/x2_looped_deliberation.json` | MEASURED DELETE-L3: two-pass GRU cleared +0.15 survival on no table, no significant loss; looped-deliberation layer deleted per predeclared rule |
| loop-ablation-v1 | `eval/loop_ablation.py` + `scripts/loop_ablation.py` + `data/loop_ablation.json` | MEASURED LOOP-NEUTRAL: seed deltas mixed (-0.28/-0.01/+0.42 nats); cheap hypothesis deleted, 10B design untouched |
| loop-transformer-reference | `aean/loop_transformer.py` + `scripts/loop_tf_info.py` | operator loop-transformer diagram as CPU-tested reference code; random weights, design-target sizing only |
| rhi-002-real-weight-runner | RETIRED 2026-11-26 | provider module + generated runners removed with the Qwen program; the provider seam itself survives in `eval/rhi.py`; history in `docs/84_RHI_002_V1.md` |
| rhi-002-real-weight-result | `evaluation/rhi002/results-498173df581a200c15b4f2842a48d8fd7f1f7621e56c97578146325bee0657ab.json` + `docs/84_RHI_002_V1.md` | full 82-generation run, protocol `rhi-002`, `synthetic:false`, malformed counted |
| rhi-003-chattmpl-result | `evaluation/rhi003/results-498173df581a200c15b4f2842a48d8fd7f1f7621e56c97578146325bee0657ab-quick.json` + `docs/84_RHI_002_V1.md` | heldout quick run, protocol `rhi-003-quick`, chat-template provider, T4 GPU |
| rhi-003-chattmpl-full-result | `evaluation/rhi003/results-498173df581a200c15b4f2842a48d8fd7f1f7621e56c97578146325bee0657ab.json` + `docs/84_RHI_002_V1.md` | full 82-generation run incl. dev search, protocol `rhi-003`, chat-template provider, T4 GPU |
| rhi-004-fewshot-runners | RETIRED 2026-11-26 | few-shot provider flag + generated runners removed with the Qwen program; measured result row below stays |
| rhi-004-quick-result | `evaluation/rhi004/results-498173df581a200c15b4f2842a48d8fd7f1f7621e56c97578146325bee0657ab-quick.json` + `docs/84_RHI_002_V1.md` | protocol `rhi-004-quick`, 2B + few-shot raw; heldout 0.167 all arms, malformed 6/5/5 — few-shot did not repair format |
| rhi-005-checkpoint-runners | RETIRED 2026-11-26 | generic-checkpoint runners removed with the Qwen program; measured result row below stays |
| rhi-005-quick-result | `evaluation/rhi005/results-498173df581a200c15b4f2842a48d8fd7f1f7621e56c97578146325bee0657ab-quick.json` + `docs/84_RHI_002_V1.md` | protocol `rhi-005-quick`, Qwen3.5-4B + chat template + real CUDA; heldout 0.167 all arms, 6/6 malformed — think-truncation confound documented |
| rhi-005b-budget-runners | RETIRED 2026-11-26 | 512-token deconfound runners removed with the Qwen program; measured result row below stays |
| rhi-005b-quick-result | `evaluation/rhi005/results-498173df581a200c15b4f2842a48d8fd7f1f7621e56c97578146325bee0657ab-5b-quick.json` + `docs/84_RHI_002_V1.md` | protocol `rhi-005b-quick`, 512-token budget; malformed stayed 6/6 every arm — truncation confound rejected |
| rhi-006-jsonprefix-runners | RETIRED 2026-11-26 before execution | JSON-prefix-forcing flag + generated runners removed with the Qwen program; never ran `[NOT RUN]` |
| founderbench-colab-runner | RETIRED 2026-11-26 | Colab bench bundle removed with the Qwen program; `eval/founder_bench.py` + `scripts/founder_bench.py` keep the arm definitions and predeclared thresholds |
| founderbench-colab-result | `data/founder_bench_v1_qwen_colab.json` | 136 real LLM calls on T4, `completed:68` per arm; ship = S3 only for both arms — assist stays off S1/S2/S4/S5 |
| aean-model-v1-spec | `docs/87_AEAN_MODEL_V1_SPEC.md` | PROPOSED own-backbone design: K3 stack + typed-decision head; eval contract = beat rules arm on frozen graders before any assist role `[NOT RUN]` |
| efm-econ-bench-v1 | `docs/AEAN_EFM_ARCHITECTURE.md` + `docs/AEAN_MODEL_RESEARCH.md` + `docs/AEAN_EXPERIMENT_PROTOCOL.md` + `docs/AEAN_SECURITY_GOVERNANCE.md` + `aean/efm_provider.py` + `ops/efm_vertical_slice.py` + `scripts/efm_econ_bench.py` | canonical 10-domain Economic Intelligence Benchmark; `verify` replays frozen deterministic results; synthetic-provider boundary explicit, execution/payment authority false |
| architectural-upgrades-v1 | `audit/architectural_upgrades_v1.json` | artifact-only receipt for seven synthetic-unit-tested architectural slices and deferred A2A/AP2 adoption gates; external actions, spending and customer-facing autonomy remain unauthorized |
| operational-inventory-v1 | `audit/operational_inventory_v1.json` | artifact-only operational import/inventory receipt; the generating script is not present in the tree, so this is historical evidence, not a runnable verifier |
| research-freeze-v1 | `audit/research_freeze_v1.json` | artifact-only research-freeze receipt and reactivation gate; the generating script is not present in the tree, so this is historical evidence, not a runnable verifier |

## Invariants held everywhere

- Ledger is the only source of truth; every layer is a view or request.
- Cognition proposes, governance disposes — every mutation path ends
  at operator approval or `by="operator"`.
- `payment_executed`/`authority_granted` are structural `False`s, not
  flags — no code path moves money or grants authority.
- Stale/conflicting/deleted evidence invalidates dependents
  (claim-graph-v1) and blocks purchasability/quotes/execution.
- Simulated/synthetic fixtures never mix with real venture records.
