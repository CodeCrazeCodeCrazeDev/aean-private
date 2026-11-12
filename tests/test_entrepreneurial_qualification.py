"""Gates for entrepreneurial-qualification-v1."""

from copy import deepcopy
import json
from pathlib import Path

from scripts.entrepreneurial_qualification import validate_contract


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/entrepreneurial_qualification_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_contract_covers_all_domains_but_qualifies_none():
    result = validate_contract(current())
    assert result["valid"], result["errors"]
    assert result["domain_count"] == 20
    assert result["qualified_real_ability_domains"] == []
    assert result["real_outcome_count"] == 0
    assert result["human_baseline_domains"] == 0
    assert result["general_entrepreneurial_intelligence_supported"] is False
    assert result["current_customer_autonomy_ceiling"] == 1


def test_missing_domain_baseline_or_metric_fails():
    data = current()
    data["domains"].pop()
    assert not validate_contract(data)["valid"]
    data = current()
    data["required_baselines"] = data["required_baselines"][1:]
    assert any("missing mandated baselines" in error
               for error in validate_contract(data)["errors"])
    data = current()
    data["required_metrics"].remove("decision_regret")
    assert any("missing mandated metrics" in error
               for error in validate_contract(data)["errors"])


def test_software_or_synthetic_status_cannot_become_real_ability():
    data = current()
    domain = data["domains"][10]
    domain["real_ability_status"] = "qualified"
    data["current_decision"]["qualified_real_ability_domains"] = [domain["id"]]
    result = validate_contract(data)
    assert any("claims ability without outcomes" in error for error in result["errors"])
    assert any("lacks human baseline" in error for error in result["errors"])


def test_transfer_claim_requires_independent_replication():
    data = current()
    domain = data["domains"][18]
    domain["real_ability_status"] = "bounded_transfer_qualified"
    domain["real_outcome_count"] = 1
    domain["human_baseline_completed"] = True
    data["current_decision"]["qualified_real_ability_domains"] = [domain["id"]]
    result = validate_contract(data)
    assert any("transfer claim lacks independent replication" in error
               for error in result["errors"])


def test_contract_never_grants_spending_or_higher_autonomy():
    data = current()
    data["spending_authorized"] = "1"
    data["external_actions_authorized"] = True
    data["current_customer_autonomy_ceiling"] = 2
    result = validate_contract(data)
    assert not result["valid"]
    assert result["external_actions_authorized"] is False
    assert result["autonomy_increase_supported"] is False
