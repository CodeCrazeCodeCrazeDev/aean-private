"""rsi-research-v1: the verification contract is structurally honest.

The contract records what was checked against primary sources; the
verifier enforces that a claimed paper title which is not a verified
exact match is always paired with a discrepancy record, that no
reported result is presented as reproduced, and that the authority
block grants nothing."""
import json
from pathlib import Path

import pytest

from scripts.rsi_research import PROTOCOL, validate_contract


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit" / "rsi_research_v1.json"


def _data(**over):
    d = json.loads(CONTRACT.read_text(encoding="utf-8"))
    d.update(over)
    return d


def test_contract_is_valid():
    res = validate_contract(_data())
    assert res["valid"], res["errors"]
    assert res["paper_count"] == 6
    assert res["verified_exact_count"] == 5


def test_all_six_directives_present():
    data = _data()
    assert {p["directive"] for p in data["papers"]} == \
        {"A", "B", "C", "D", "E", "F"}


def test_misattributed_directive_requires_discrepancy():
    data = _data()
    # remove directive E's discrepancy record -> must fail
    data["discrepancies"] = [d for d in data["discrepancies"]
                             if d.get("directive") != "E"]
    res = validate_contract(data)
    assert not res["valid"]
    assert any("discrepancy" in e for e in res["errors"])


def test_reproduced_status_is_rejected():
    data = _data()
    data["papers"][0]["results_status"] = "reproduced"
    res = validate_contract(data)
    assert not res["valid"]
    assert any("reproduction" in e for e in res["errors"])


def test_unlabeled_result_is_rejected():
    data = _data()
    data["papers"][1]["reported_results"] = ["some number went up"]
    res = validate_contract(data)
    assert not res["valid"]
    assert any("unlabeled" in e for e in res["errors"])


def test_authority_flags_must_stay_false():
    data = _data()
    data["authority"]["training_authorized"] = True
    res = validate_contract(data)
    assert not res["valid"]
    assert any("authority" in e for e in res["errors"])


def test_missing_paper_field_fails():
    data = _data()
    del data["papers"][2]["core_algorithm"]
    res = validate_contract(data)
    assert not res["valid"]
    assert any("core_algorithm" in e for e in res["errors"])


def test_synthesis_and_verdict_bound():
    res = validate_contract(_data())
    data = _data()
    assert "verdict" in data["synthesis"]
    assert res["protocol_id"] == PROTOCOL
