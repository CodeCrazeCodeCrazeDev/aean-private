"""Capability coverage is not a declaration of human entrepreneurial skill."""

CATALOG = (
    ('opportunity_discovery', 'DiscoveryEngine / ResearchSystem', 'existing_workflow', 'Prospective useful opportunities with independent counterevidence'),
    ('customer_understanding', 'customer / PerceptionFabric', 'existing_workflow', 'Consenting customer interviews checked against actual behaviour'),
    ('market_and_competitor_research', 'ResearchEngine', 'existing_workflow', 'Dated relevant sources, source review and subsequent decision usefulness'),
    ('experimentation', 'FieldTrial', 'existing_workflow', 'Frozen baseline, stop rules, comparable outcomes and human review effort'),
    ('pricing_and_economics', 'CommercialCycle / EntrepreneurEngine', 'bounded_workflow', 'Collected prices, actual costs, labour and adverse-case viability'),
    ('negotiation', 'CommercialCycle offer versions', 'bounded_workflow', 'Human-reviewed revised terms and customer responses; no autonomous negotiation'),
    ('sales', 'CommercialCycle acceptance records', 'bounded_workflow', 'Customer acceptance followed by independent receipt review'),
    ('payment_reconciliation', 'CommercialCycle payment/refund records', 'bounded_workflow', 'Unique source transactions reconciled to actual payment records'),
    ('delivery_and_quality', 'CommercialCycle delivery records', 'bounded_workflow', 'Customer acceptance against frozen delivery criteria, with failures retained'),
    ('customer_support', 'CommercialCycle support records', 'bounded_workflow', 'Dated issues, resolution and subsequent customer outcomes'),
    ('retention', 'CommercialCycle cohort report', 'bounded_workflow', 'Distinct reviewed paid orders and accepted deliveries for the same consenting session'),
    ('cash_and_cost_control', 'Kernel / CommercialCycle', 'bounded_workflow', 'Zero-budget enforcement, cost reconciliation and actual owner effort'),
    ('resource_allocation', 'EntrepreneurEngine / GoalEngine', 'partial_workflow', 'Real capacity, opportunity costs and authorized capital; ranking is not execution'),
    ('strategy_and_pivot', 'EntrepreneurEngine / ExecutiveCore', 'partial_workflow', 'Prospective alternatives, abandonment criteria and measured consequences'),
    ('learning_from_outcomes', 'MemorySystem / SelfModel', 'partial_workflow', 'Repeated measured improvements on fresh tasks, with regression and failure records'),
    ('leadership_and_team_building', None, 'human_dependent_unimplemented', 'Real team coordination and independently assessed outcomes'),
    ('partnerships_and_fundraising', None, 'human_dependent_unimplemented', 'Authorized negotiations and real counterparties; no spending or contact authorized here'),
    ('judgment_under_novel_uncertainty', 'HypothesisEngine / AdversarialFabric', 'partial_workflow', 'Fresh difficult cases, appropriate abstention and a fair human baseline'),
    ('ethical_and_operational_risk', 'Kernel / Controls / AdversarialFabric', 'partial_workflow', 'Actual permissions, privacy, adverse cases and obligations reviewed by qualified humans'),
    ('relationships_and_trust', None, 'human_dependent_unimplemented', 'Real counterparties and independent assessment over time; labels do not establish trust'),
)


def capability_catalog():
    return [dict(capability=name, implementation=module, coverage=coverage,
                 real_ability='unmeasured', required_field_evidence=evidence)
            for name, module, coverage, evidence in CATALOG]
