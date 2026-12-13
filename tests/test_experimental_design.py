"""Gate-1 causal experiment-design metadata tests.

These tests pin preregistration discipline only. They do not authorize
external execution or establish causal effects.
"""

import copy
import json
from datetime import date

import pytest

from aean.memory import VentureWorkspace
from scripts.venture_decision_report import report

TODAY = date.today().isoformat()


def _workspace(tmp_path):
    return VentureWorkspace(str(tmp_path / "v1.jsonl"), "v1", "test-venture")


def _evidence(ws):
    return ws.add_evidence("customers report slow follow-up", "src-1",
                           TODAY, TODAY, "reported_by_source")


def _randomized_design():
    return {
        "assignment_type": "randomized",
        "estimand": "intent-to-treat effect of assignment to faster follow-up",
        "analysis_population": "all consented pilot accounts alive at assignment",
        "analysis_plan": "compare preregistered primary metric by assignment with fixed covariates",
        "randomization_unit": "venture account",
        "assignment_rule": "seeded stratified coin flip before outreach drafting",
        "assignment_log_ref": "operator-held assignment ledger reference aliased-pilot-001",
        "delivery_measurement": "record sent/delivered/failed for every assigned unit",
        "attrition_policy": "zero-fill post-exit primary denominator and disclose exclusions",
        "negative_control": {
            "type": "dose_zero",
            "description": "a zero-contact control group receives no outreach during the pilot",
        },
    }


def _nonrandomized_design():
    return {
        "assignment_type": "nonrandomized",
        "estimand": "association between follow-up latency and reply rate",
        "analysis_population": "consented pilot accounts observed before the decision",
        "analysis_plan": "descriptive comparison only; no causal claim",
        "confounding_control": "compare within segment and disclose unmeasured confounding",
    }


def _draft(ws, evidence_id, design):
    return ws.draft_experiment(
        "faster follow-up improves replies", "reply_rate", 0.2, 0.0,
        "stop after the declared pilot window", ["do not change follow-up"],
        [evidence_id], what_would_change="reply rate below baseline",
        failure_modes=["small sample"], permissions_needed=["manual_operator_execution"],
        experimental_design=design)


def test_valid_randomized_design_round_trips_and_report_renders(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    original = _randomized_design()
    design = copy.deepcopy(original)
    prop = _draft(ws, ev["id"], design)

    assert design == original  # validator must not mutate caller input
    assert prop["experimental_design"]["assignment_type"] == "randomized"

    reloaded = VentureWorkspace(str(tmp_path / "v1.jsonl"), "v1", "test-venture")
    loaded = next(e for e in reloaded.events if e["kind"] == "proposal")
    assert loaded["experimental_design"] == original

    text = report(reloaded.events, True, "v1")
    assert "assignment: randomized" in text
    assert "estimand: intent-to-treat" in text
    assert "negative control: dose_zero" in text


@pytest.mark.parametrize("missing", [
    "estimand", "analysis_population", "analysis_plan", "randomization_unit",
    "assignment_rule", "assignment_log_ref", "delivery_measurement",
    "attrition_policy", "negative_control",
])
def test_randomized_design_requires_each_discipline_field(tmp_path, missing):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    design = _randomized_design()
    design.pop(missing)
    with pytest.raises(ValueError, match="experimental_design"):
        _draft(ws, ev["id"], design)


@pytest.mark.parametrize("bad", ["x", [], 1, True])
def test_experimental_design_must_be_object(tmp_path, bad):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    with pytest.raises(ValueError, match="experimental_design"):
        _draft(ws, ev["id"], bad)


def test_closed_schema_rejects_unknown_and_cross_type_fields(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    design = _randomized_design()
    design["unexpected"] = "drift"
    with pytest.raises(ValueError, match="unknown|missing"):
        _draft(ws, ev["id"], design)

    design = _nonrandomized_design()
    design["randomization_unit"] = "account"
    with pytest.raises(ValueError, match="randomized-only"):
        _draft(ws, ev["id"], design)

    design = _randomized_design()
    design["confounding_control"] = "regression adjustment"
    with pytest.raises(ValueError, match="nonrandomized-only"):
        _draft(ws, ev["id"], design)


def test_assignment_type_is_closed_enum(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    design = _randomized_design()
    design["assignment_type"] = "mostly_random"
    with pytest.raises(ValueError, match="assignment_type"):
        _draft(ws, ev["id"], design)


def test_negative_control_shape_and_none_reason_are_enforced(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    design = _randomized_design()
    design["negative_control"] = {"type": "none"}
    with pytest.raises(ValueError, match="none_reason"):
        _draft(ws, ev["id"], design)

    design = _randomized_design()
    design["negative_control"] = {
        "type": "none",
        "none_reason": "no feasible placebo because the pilot only tests timing of an already-approved manual email",
    }
    prop = _draft(ws, ev["id"], design)
    assert prop["experimental_design"]["negative_control"]["type"] == "none"


@pytest.mark.parametrize("field", ["delivery_measurement", "attrition_policy"])
def test_delivery_and_attrition_none_requires_reason(tmp_path, field):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    design = _randomized_design()
    design[field] = "none"
    with pytest.raises(ValueError, match="none:"):
        _draft(ws, ev["id"], design)

    design = _randomized_design()
    design[field] = "none: manual pilot has no measurable attrition channel"
    prop = _draft(ws, ev["id"], design)
    assert prop["experimental_design"][field].startswith("none:")


def test_nonrandomized_design_requires_confounding_control(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    design = _nonrandomized_design()
    prop = _draft(ws, ev["id"], design)
    assert prop["experimental_design"]["assignment_type"] == "nonrandomized"

    design.pop("confounding_control")
    with pytest.raises(ValueError, match="experimental_design"):
        _draft(ws, ev["id"], design)


def test_load_path_rejects_malformed_design_not_just_write_path(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    prop = _draft(ws, ev["id"], _randomized_design())
    rows = (tmp_path / "v1.jsonl").read_text(encoding="utf-8").splitlines()
    events = [json.loads(row) for row in rows]
    for event in events:
        if event["kind"] == "proposal" and event["id"] == prop["id"]:
            event["experimental_design"].pop("estimand")
            event["id"] = "tampered"
            event["hash"] = "tampered"
    (tmp_path / "bad.jsonl").write_text(
        "\n".join(json.dumps(e, sort_keys=True) for e in events) + "\n",
        encoding="utf-8")
    with pytest.raises(ValueError):
        VentureWorkspace(str(tmp_path / "bad.jsonl"), "v1", "test-venture")


def test_design_does_not_relax_bounded_or_permission_gates(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    bounded = {"baseline": "manual baseline", "capacity_limit": "two accounts",
               "zero_spend": True, "consent_ref": "consent-1"}
    with pytest.raises(ValueError, match="zero cost_cap"):
        ws.draft_experiment(
            "h", "reply_rate", 0.2, 1.0, "stop", ["alt"], [ev["id"]],
            what_would_change="x", failure_modes=["f"],
            permissions_needed=["manual_operator_execution"], bounded=bounded,
            experimental_design=_randomized_design())


def test_design_size_and_identifier_hygiene(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    design = _randomized_design()
    design["analysis_plan"] = "x" * 5000
    with pytest.raises(ValueError, match="4096"):
        _draft(ws, ev["id"], design)

    design = _randomized_design()
    design["randomization_unit"] = "customer email person@example.com"
    with pytest.raises(ValueError, match="identifier"):
        _draft(ws, ev["id"], design)


def test_nonrandomized_design_may_carry_negative_control(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    design = _nonrandomized_design()
    design["negative_control"] = {
        "type": "negative_outcome",
        "description": "compare against a preregistered outcome the intervention cannot affect",
    }
    prop = _draft(ws, ev["id"], design)
    assert prop["experimental_design"]["negative_control"]["type"] == "negative_outcome"


def test_design_keys_must_be_text(tmp_path):
    ws = _workspace(tmp_path)
    ev = _evidence(ws)
    design = _randomized_design()
    design[1] = "bad"
    with pytest.raises(ValueError, match="keys"):
        _draft(ws, ev["id"], design)
