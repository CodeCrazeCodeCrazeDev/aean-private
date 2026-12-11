"""Build the expanded alternative real-world decision-evidence registry.

Entries are metadata-first assessments. None count toward the frozen gate unless
later row-level validation, license/privacy review and independent qualification
review establish that they satisfy the frozen definitions.
"""
from __future__ import annotations

import argparse
import json
import sys

from ops.research_resources import atomic_write_json

OUT = "NEURAL_ARCHITECTURE_RESEARCH/ALTERNATIVE_DECISION_EVIDENCE_REGISTRY.json"


def entry(
    source_id,
    name,
    category,
    access_location,
    access_status,
    license_status,
    scale_metadata,
    decision_semantics,
    outcome_semantics,
    venture_entity_fit,
    independent_research_value,
    blockers,
    verified_reason,
):
    return {
        "source_id": source_id,
        "name": name,
        "category": category,
        "access_location": access_location,
        "access_status": access_status,
        "license_status": license_status,
        "scale_metadata": scale_metadata,
        "decision_semantics_assessment": decision_semantics,
        "outcome_semantics_assessment": outcome_semantics,
        "venture_entity_fit": venture_entity_fit,
        "independent_research_value": independent_research_value,
        "verified_eligible_decisions_toward_frozen_gate": 0,
        "verified_eligible_ventures_toward_frozen_gate": 0,
        "verified_zero_reason": verified_reason,
        "review_blockers_before_any_count_or_training": blockers,
    }


def registry(commit: str) -> dict:
    entries = [
        entry(
            "aean-operator-controlled-venture-ledgers",
            "AEAN authorized operator-controlled venture ledgers",
            "authorized operator-controlled venture records",
            "data/ventures/ (private repository-local append-only ledgers)",
            "local read-only scan completed; no external action",
            "operator-controlled repository records; external redistribution not implied",
            {
                "ledgers_seen": 4,
                "ledgers_scanned": 4,
                "ventures_with_legacy_decision_rows": 3,
                "legacy_decision_rows": 12,
                "legacy_decisions_with_outcomes": 4,
                "forward_window_outcomes": 2,
                "same_day_verification_outcomes": 2,
                "measurement_label": "MEASURED aggregate scan; not independent qualification",
            },
            "the strongest available decision semantics: proposals/reviews/results are explicit operator/venture workflow records, but the canonical external-corpus schema still requires review of exact decision timestamps, alternatives, constraints, actor authority, privacy, provenance and independent review status",
            "some outcomes are real operational metric closures; only 2 of 4 are forward-window under the legacy classifier",
            "strong fit for venture definition because these are actual operator-controlled ventures, but scale is only 3 ventures with legacy decision rows",
            "highest-priority prospective evidence path; can mature into qualifying evidence if the protocol, consent/privacy review and independent review are approved",
            [
                "independent schema/qualification review missing",
                "only 12 legacy decision rows and 4 with outcomes, far below 500/20",
                "some outcomes are same-day verification rather than forward-window evidence",
                "prospective protocol not activated",
            ],
            "operational rows are real candidates but have not passed the full canonical license/privacy/schema/independent-review process; therefore verified eligible count remains zero",
        ),
        entry(
            "bpi-challenge-2019-procurement",
            "BPI Challenge 2019 purchase-order handling event log",
            "procurement/business process event log",
            "https://data.4tu.nl/articles/dataset/BPI_Challenge_2019/12715853 and DOI https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1",
            "public metadata verified; no download performed in this cycle",
            "CC BY 4.0 according to public metadata",
            {
                "cases_reported": 251734,
                "events_reported": 1595828,
                "time_coverage": "2018",
                "entities": "purchase document/item cases across about 60 subsidiaries",
            },
            "contains process activities, timestamps, user/resource roles and purchase-order state transitions; it does not directly document a venture operator choosing among alternatives, and the challenge documentation says the approval workflow of purchase orders/invoices is absent",
            "process outcomes such as invoice matching, payment, receipt and compliance timing are observable, but they are process outcomes rather than venture-level economic decision outcomes",
            "weak for the frozen venture definition: cases are purchase order items, not ventures; subsidiaries are part of one large company rather than independent ventures",
            "legitimate non-decision value for process representation, temporal process modeling, missingness/censoring analysis and leakage-test methodology under CC BY after schema review",
            [
                "row-level schema not yet extracted",
                "decision alternatives and actor intent absent",
                "entity definition mismatch",
                "privacy/confidentiality review still required despite anonymization",
            ],
            "process events/transactions are not operator decisions and cases are not independent ventures",
        ),
        entry(
            "bpi-challenge-2017-loan-applications",
            "BPI Challenge 2017 loan application event log",
            "business process event log / financial operations",
            "https://data.4tu.nl/articles/dataset/BPI_Challenge_2017/12696884",
            "public metadata verified; no download performed in this cycle",
            "4TU General Terms of Use; public terms include a noncommercial remix/build restriction, unlike CC BY-only entries",
            {
                "time_coverage": "2016-01-01 to 2017-02-01",
                "compressed_file_bytes_reported": 29658747,
                "entities": "loan applications and offers",
            },
            "records application/offer process events and multiple offers, but these are institutional workflow events rather than documented venture-operator decisions with alternatives",
            "loan process outcomes may be observable, but venture-level economic outcomes are not the target population",
            "poor fit: applicants/cases are not independent startup ventures in the frozen sense",
            "possible noncommercial process-mining research only; commercial downstream use appears incompatible with the general terms unless separately licensed",
            [
                "noncommercial terms conflict with AEAN commercial downstream context",
                "decision semantics and venture entity mismatch",
                "schema/license review required",
            ],
            "workflow events are not operator decisions and entities do not satisfy the venture definition",
        ),
        entry(
            "aea-icpsr-kenya-replication-119063",
            "AEA/ICPSR replication data for Growing Markets through Business Training for Female Entrepreneurs",
            "entrepreneurship intervention replication dataset",
            "https://www.icpsr.umich.edu/sites/aea/view/studies/119063/versions/V1.0",
            "public metadata verified; no download or terms acceptance performed",
            "metadata states Creative Commons Attribution 4.0 International; overlap with World Bank Kenya microdata requires exact deduplication and legal review",
            {
                "time_periods": "2013-06 to 2017-08",
                "baseline_cases_reported_in_worldbank_metadata": 3537,
                "followups": "four rounds approximately one and three years after training",
            },
            "randomized training assignment is an experimenter/program assignment, not a venture-operator decision; business practice variables may reflect behavior but explicit decision timestamps/alternatives are unverified",
            "sales, profits, employment and wellbeing outcomes are reported longitudinally",
            "strong venture-like entity fit but not decision-semantics fit under the frozen definition",
            "potentially valuable license-cleared observational representation, forecasting and program-effect research after privacy/overlap/schema review; not direct decision-corpus evidence",
            [
                "randomized assignment cannot count as operator decision",
                "overlap with World Bank copy must be deduplicated",
                "row-level schema and privacy review required",
            ],
            "treatment assignment and business-practice observations are not documented operator decisions among alternatives",
        ),
        entry(
            "project-gate-dol",
            "Project GATE final evaluation public-use dataset",
            "entrepreneurship intervention/public workforce evaluation",
            "https://www.dol.gov/agencies/eta/reports/project-gate-dataset and https://catalog-old.data.gov/dataset/project-gate-growing-america-through-entrepreneurship-final-evaluation-dataset-03231",
            "public metadata located; no download performed",
            "public access intended, but catalog says no license information was provided; U.S. Government-work status may not cover all contractor-collected data, so exact reuse rights require review",
            {
                "participants": 4198,
                "followups_months": [6, 18, 60],
                "design": "random-assignment demonstration",
            },
            "random assignment to program services is not a participant/venture-operator decision; application and program-participation variables may be behavioral events but decision timestamps/alternatives are unverified",
            "business creation/sustain/expansion outcomes and administrative/survey follow-ups exist",
            "participants/ventures may fit entrepreneurial entities better than process logs, but unit and venture definitions require row-level review",
            "potential observational forecasting/program-effect research source if license is clarified; not direct decision evidence",
            [
                "license absent from catalog metadata",
                "randomized program assignment excluded",
                "schema, privacy and decision-time review required",
            ],
            "program assignment is not a venture-operator decision and exact reuse license is unresolved",
        ),
        entry(
            "nigeria-youwin-impact-evaluation",
            "Nigeria YouWiN business-plan competition impact evaluation",
            "entrepreneurship intervention/business experiment",
            "https://microdata.worldbank.org/index.php/catalog/2329 and replication metadata https://doi.org/10.3886/e113101v1",
            "public metadata located; no download or account/terms action performed",
            "World Bank access path requires terms review; replication-package license requires separate verification",
            {
                "applicants_reported": 24000,
                "followup_target": 3139,
                "randomized_semifinalists": 1841,
                "randomly_selected_winners": 729,
                "time_coverage": "2011-2016",
            },
            "winning/grant assignment is randomized program allocation, not an operator decision; application/business-plan choices may be documented only as survey responses rather than timestamped decision records",
            "firm entry, survival, profits, sales and employment outcomes exist across follow-ups",
            "strong entrepreneurial entity fit but weak explicit-decision fit",
            "high-value observational forecasting, survival and program-effect source after access/license/schema review; not direct decision-corpus evidence",
            [
                "randomized grant assignment excluded",
                "World Bank/replication license path unresolved",
                "decision alternatives/timestamps unverified",
            ],
            "grant assignment is not a venture-operator decision and application records do not automatically satisfy decision-time evidence requirements",
        ),
        entry(
            "construction-project-portfolio-figshare",
            "Real construction project portfolio cost/progress dataset",
            "project management cost/control history",
            "https://figshare.com/articles/dataset/Project_Portfolio_Dataset/12998822 and article https://pmc.ncbi.nlm.nih.gov/articles/PMC7770534/",
            "public metadata verified; no download performed",
            "article and dataset distribution are described as CC BY/open access; exact dataset file license still requires verification before use",
            {
                "projects": 6,
                "consecutive_weeks": 109,
                "actual_cost_records": 12139,
            },
            "contains time-phased costs, progress and revenue claimed, not documented project-manager decisions, alternatives or decision rationale",
            "cost/progress/revenue trajectories are meaningful project outcomes",
            "weak venture fit: six projects in one construction company, not independent ventures",
            "useful non-decision longitudinal project state/forecasting data if license verified; inadequate scale and semantics for the frozen gate",
            [
                "only six projects",
                "no explicit decision records",
                "same-company correlation and entity mismatch",
            ],
            "economic events and cost/progress measurements are not operator decisions",
        ),
        entry(
            "zenodo-public-project-decision-episodes",
            "Public anonymized project decision-making replication dataset",
            "project management decision history",
            "https://doi.org/10.5281/zenodo.22730158",
            "metadata search result located; direct fetch returned HTTP 403 in this environment and no file/license inspection was possible",
            "unresolved; no license verified",
            {
                "projects_reported": 80,
                "decision_episodes_reported": 240,
                "countries": ["Kosovo", "Albania", "North Macedonia", "Montenegro"],
            },
            "metadata claims decision episodes, but exact dates are deliberately excluded to protect confidentiality, so the frozen decision-timestamp requirement is not publicly satisfied",
            "decision-outcome variables may be survey/derived measures rather than later observed economic outcomes; row schema unverified",
            "weak venture fit: public-sector projects rather than independent ventures",
            "could inform decision-instrument design if accessible, but cannot count without dates, outcomes, license and privacy review",
            [
                "exact dates excluded",
                "license/access unresolved",
                "entity mismatch",
                "no row-level validation",
            ],
            "public anonymization removes exact decision timing and entities are public-sector projects rather than ventures",
        ),
        entry(
            "intel-microprocessor-forecast-orders",
            "Intel 187 weeks of microprocessor customer forecasts and orders",
            "operations forecasting/resource-planning observations",
            "https://pubsonline.informs.org/doi/10.1287/msom.2020.0933",
            "public metadata/abstract located; access route and file license not verified",
            "unresolved",
            {
                "weeks": 187,
                "records": 26114,
                "skus": 86,
                "distribution_centers": 5,
            },
            "contains forecasts and actual customer orders, not inventory/production decisions chosen by an operator",
            "actual orders/demand outcomes are useful forecasting targets",
            "not a venture-level entrepreneurial entity corpus",
            "legitimate temporal forecasting benchmark if access/license permit; no frozen-gate value",
            [
                "no documented action or alternatives",
                "license/access unresolved",
                "entity mismatch",
            ],
            "forecasts and demand realizations are not operator decisions",
        ),
        entry(
            "inventory-carryover-lab-zenodo",
            "Inventory management with carryover laboratory experiment data",
            "controlled inventory decision experiment",
            "https://zenodo.org/records/15775268",
            "public metadata verified; no download performed",
            "CC BY 4.0 according to public metadata",
            {
                "package_size_mb": 1.0,
                "design": "laboratory inventory-management experiment",
            },
            "explicit ordering decisions and controlled decision contexts may exist, but participants are laboratory subjects rather than real venture operators",
            "experiment profit/ordering performance outcomes may be observed",
            "does not satisfy the frozen venture definition",
            "useful behavioral decision-modeling or validation contrast under CC BY after schema review; cannot count toward venture gate",
            [
                "laboratory participants are not real ventures",
                "generalization to real operations unproven",
                "row schema not yet inspected",
            ],
            "explicit decisions may exist but the frozen entity requirement fails because these are experimental participants rather than legitimate ventures",
        ),
        entry(
            "historical-economic-policy-decisions",
            "Historical economic policy decision corpora",
            "historical economic policy decisions",
            "no single verified corpus identified in this cycle",
            "search class assessed only; no qualified source located",
            "varies/unresolved",
            {},
            "policy decisions can be explicit and dated, but the actor/entity is a government or institution rather than a venture operator deciding under venture constraints",
            "macroeconomic outcomes are delayed, diffuse and confounded",
            "does not satisfy the frozen venture definition without a separately approved amendment",
            "possible background world-model or causal-inference study material, but not direct evidence for the frozen venture-decision corpus",
            [
                "entity mismatch",
                "identification/confounding severe",
                "no verified structured corpus",
            ],
            "economic policy decisions are not venture-operator decisions under the frozen specification",
        ),
    ]
    return {
        "schema": "alternative-decision-evidence-registry-v1",
        "generated_at_utc": "2026-12-11T21:30:00Z",
        "baseline_commit": commit,
        "program_qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "method": "metadata-first web and local-registry review; no accounts created, no agreements accepted, no restricted data downloaded, no rows counted",
        "frozen_gate_counts": {
            "verified_eligible_decisions": 0,
            "verified_eligible_ventures": 0,
            "required_decisions": 500,
            "required_ventures": 20,
        },
        "high_level_findings": [
            "public operational datasets are usually transactions/process events/forecasts rather than documented operator decisions",
            "entrepreneurship intervention datasets have strong venture/outcome entities but randomized treatment assignment is not operator choice",
            "laboratory decision experiments can have explicit action/outcome structure but fail the real-venture entity requirement",
            "the strongest path remains authorized operator-controlled prospective evidence, but current scale is far below the frozen gate",
        ],
        "entries": entries,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", default="2b39fea604a625e1e24b2ecba79fd97129a9239d")
    args = ap.parse_args(argv)
    digest = atomic_write_json(OUT, registry(args.commit))
    print(json.dumps({OUT: digest}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
