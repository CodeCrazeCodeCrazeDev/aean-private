"""connector-contract-v1: declaration validation, lifecycle order,
preflight vs kernel permissions, receipt-derived reputation.
The registry grants nothing — every check here is declaration-layer."""
import json

import pytest

from ops import Operator
from ops.connectors import (ConnectorRegistry, MIN_PERMISSION,
                            SIDEEFFECT_CLASSES, validate_connector)
from ops.kernel import BudgetExceeded


def good_spec(**over):
    spec = {
        "contract": "connector-contract-v1",
        "connector_id": "smtp-mailer",
        "version": 1,
        "owner": "operator",
        "capabilities": ["email.send"],
        "side_effect_class": "external_mutation",
        "data_scope": ["contact_alias", "message_body"],
        "cost_model": {"type": "per_call", "per_call": 0.001,
                       "monthly_cap": 5.0},
        "autonomy_ceiling": 2,
        "approval": "per_action",
        "dry_run": True,
        "credentials": ["env:AEAN_SMTP_PASSWORD"],
        "tools": ["send_email"],
        "receipts_required": True,
    }
    spec.update(over)
    return spec


def _walk_to_listed(reg, spec):
    reg.register(spec)
    cid, ver = spec["connector_id"], spec["version"]
    for st in ("contract_valid", "sandbox_passed", "credentialed",
               "listed"):
        reg.transition(cid, st, ver)
    return cid, ver


def _listed_registry():
    reg = ConnectorRegistry()
    _walk_to_listed(reg, good_spec())
    return reg


def _op_with_venture():
    op = Operator(":memory:")
    vid = op.create_venture("v")
    op.register_agent("a", "worker")
    return op, vid


# ---------- validation ----------

def test_valid_external_spec_passes():
    assert validate_connector(good_spec()) == {"valid": True,
                                               "errors": []}


def test_read_class_minimums():
    s = good_spec(side_effect_class="read", approval="none",
                  autonomy_ceiling=1, dry_run=False, credentials=[],
                  tools=["analytics_snapshot"],
                  capabilities=["analytics.read"])
    assert validate_connector(s)["valid"]


@pytest.mark.parametrize("over,err", [
    ({"contract": "other-v9"}, "contract_mismatch"),
    ({"connector_id": "Bad ID!"}, "invalid_connector_id"),
    ({"version": 0}, "invalid_version"),
    ({"version": True}, "invalid_version"),
    ({"owner": " "}, "missing_or_empty:owner"),
    ({"capabilities": ["send email"]}, "invalid_capabilities"),
    ({"capabilities": []}, "invalid_capabilities"),
    ({"side_effect_class": "magic"}, "invalid_side_effect_class"),
    ({"autonomy_ceiling": 1}, "ceiling_below_class_floor"),
    ({"autonomy_ceiling": 4}, "invalid_autonomy_ceiling"),
    ({"data_scope": "contact"}, "invalid_data_scope"),
    ({"cost_model": {"type": "per_call"}},
     "invalid_cost_model:per_call"),
    ({"cost_model": {"type": "sideways"}}, "invalid_cost_model"),
    ({"approval": "scoped_grant"}, "approval_below_class_minimum"),
    ({"dry_run": False}, "dry_run_required"),
    ({"credentials": ["sk-live-abc123"]}, "invalid_credentials"),
    ({"tools": []}, "invalid_tools"),
    ({"receipts_required": False},
     "receipts_required_must_be_true"),
])
def test_rejection_rules(over, err):
    res = validate_connector(good_spec(**over))
    assert not res["valid"], over
    assert err in res["errors"], (over, res["errors"])


def test_financial_and_regulated_require_per_action():
    for se in ("financial", "regulated"):
        s = good_spec(side_effect_class=se, autonomy_ceiling=3,
                      approval="scoped_grant")
        res = validate_connector(s)
        assert not res["valid"]
        assert "approval_below_class_minimum" in res["errors"]


# ---------- lifecycle ----------

def test_lifecycle_happy_path_records_history():
    reg = _listed_registry()
    e = reg.get("smtp-mailer")
    assert e["state"] == "listed"
    assert [h["to"] for h in e["history"]] == [
        "registered", "contract_valid", "sandbox_passed",
        "credentialed", "listed"]
    assert e["credentialed_at"] is not None


def test_illegal_transition_refused():
    reg = ConnectorRegistry()
    reg.register(good_spec())
    with pytest.raises(ValueError):
        reg.transition("smtp-mailer", "listed")
    assert reg.get("smtp-mailer")["state"] == "registered"


def test_terminal_states_have_no_exit():
    reg = _listed_registry()
    reg.transition("smtp-mailer", "retired")
    with pytest.raises(ValueError):
        reg.transition("smtp-mailer", "listed")
    assert reg.get("smtp-mailer")["state"] == "retired"


def test_suspend_then_reinstate_via_credentialed():
    reg = _listed_registry()
    reg.transition("smtp-mailer", "suspended")
    assert reg.get("smtp-mailer")["state"] == "suspended"
    reg.transition("smtp-mailer", "credentialed")
    reg.transition("smtp-mailer", "listed")
    assert reg.get("smtp-mailer")["state"] == "listed"


def test_contract_valid_runs_validation():
    reg = ConnectorRegistry()
    reg.register(good_spec(receipts_required=False))
    with pytest.raises(ValueError):
        reg.transition("smtp-mailer", "contract_valid")
    assert reg.get("smtp-mailer")["state"] == "registered"
    reg.transition("smtp-mailer", "rejected")
    assert reg.get("smtp-mailer")["state"] == "rejected"


def test_credentialed_requires_declared_credentials():
    reg = ConnectorRegistry()
    reg.register(good_spec(credentials=[]))
    reg.transition("smtp-mailer", "contract_valid")
    reg.transition("smtp-mailer", "sandbox_passed")
    with pytest.raises(ValueError):
        reg.transition("smtp-mailer", "credentialed")


def test_only_operator_transitions():
    reg = ConnectorRegistry()
    reg.register(good_spec())
    with pytest.raises(PermissionError):
        reg.register(good_spec(connector_id="other"), by="agent-1")
    with pytest.raises(PermissionError):
        reg.transition("smtp-mailer", "contract_valid", by="agent-1")


# ---------- versions ----------

def test_versions_immutable_and_monotonic():
    reg = _listed_registry()
    with pytest.raises(ValueError):
        reg.register(good_spec())                 # same id+version
    s3 = good_spec(version=3, cost_model={"type": "free"})
    reg.register(s3)
    with pytest.raises(ValueError):
        reg.register(good_spec(version=2))       # not newer than v3
    assert reg.get("smtp-mailer")["version"] == 3
    assert reg.get("smtp-mailer", version=1)["state"] == "listed"
    assert reg.get("smtp-mailer", version=3)["state"] == "registered"


# ---------- preflight ----------

def test_preflight_requires_listed_state():
    reg = ConnectorRegistry()
    reg.register(good_spec())
    op, vid = _op_with_venture()
    op.grant(vid, "tool:send_email", 3, "operator")
    out = reg.preflight("smtp-mailer", vid, op)
    assert not out["invocable"] and not out["allowed"]
    assert "not_listed" in out["reasons"]


def test_preflight_enforces_class_floor_not_kernel_minimum():
    reg = _listed_registry()
    op, vid = _op_with_venture()
    op.grant(vid, "tool:send_email", 1, "operator")
    out = reg.preflight("smtp-mailer", vid, op)
    # external_mutation floor is L2; an L1 grant is not enough even
    # though execute_tool itself would accept level >= 1
    assert not out["allowed"]
    assert "permission_missing:tool:send_email" in out["reasons"]
    assert out["per_tool"]["send_email"]["required_level"] == \
        MIN_PERMISSION["external_mutation"]
    op.grant(vid, "tool:send_email", 2, "operator")
    out = reg.preflight("smtp-mailer", vid, op)
    assert out["allowed"] and out["invocable"]


def test_preflight_rejects_undeclared_tool():
    reg = _listed_registry()
    op, vid = _op_with_venture()
    op.grant(vid, "tool:send_email", 2, "operator")
    op.grant(vid, "tool:delete_files", 2, "operator")
    # declared tool with a sufficient grant: green
    assert reg.preflight("smtp-mailer", vid, op,
                         tool="send_email")["allowed"]
    # a granted-but-undeclared tool must NOT ride this connector's
    # listing — the declaration is the reviewed surface
    out = reg.preflight("smtp-mailer", vid, op, tool="delete_files")
    assert not out["allowed"]
    assert "tool_not_declared" in out["reasons"]


def test_preflight_unknown_connector():
    reg = _listed_registry()
    op, vid = _op_with_venture()
    out = reg.preflight("nope", vid, op)
    assert not out["allowed"]
    assert "unknown_connector" in out["reasons"]


# ---------- reputation ----------

def _execute(op, vid, tool, fn, budget_cap=None):
    tid = op.spawn_task(vid, "t", budget_cap=budget_cap)
    return op.execute_tool(tid, vid, "a", tool, {}, fn)


def test_reputation_is_derived_from_receipts():
    reg = _listed_registry()
    op, vid = _op_with_venture()
    op.grant(vid, "tool:send_email", 3, "operator")

    _execute(op, vid, "send_email", lambda a: {"sent": True,
                                               "cost": 0.01})

    def boom(args):
        raise RuntimeError("smtp down")
    with pytest.raises(RuntimeError):
        _execute(op, vid, "send_email", boom)

    with pytest.raises(BudgetExceeded):
        _execute(op, vid, "send_email",
                 lambda a: {"cost": 2.0}, budget_cap=1.0)

    rep = reg.reputation(op, "smtp-mailer", min_receipts=3)
    assert rep["status"] == "measured"
    assert rep["n"] == 3
    assert rep["by_status"] == {"completed": 1, "failed": 1,
                              "budget_breached": 1}
    assert rep["success_rate"] == pytest.approx(1 / 3)
    assert rep["cost_total"] == pytest.approx(2.01)
    assert rep["derived_from"] == "tool_receipts"

    thin = reg.reputation(op, "smtp-mailer", min_receipts=5)
    assert thin["status"] == "insufficient_data" and thin["n"] == 3


def test_reputation_never_invents_data():
    reg = _listed_registry()
    op, vid = _op_with_venture()
    rep = reg.reputation(op, "smtp-mailer")
    assert rep["status"] == "insufficient_data"
    assert rep["n"] == 0 and rep["success_rate"] is None
    assert reg.reputation(op, "ghost")["status"] == "unknown_connector"


# ---------- persistence ----------

def test_save_load_roundtrip(tmp_path):
    path = str(tmp_path / "catalog.json")
    reg = ConnectorRegistry(path)
    _walk_to_listed(reg, good_spec())
    reg.transition("smtp-mailer", "suspended")
    reg2 = ConnectorRegistry.load(path)
    e = reg2.get("smtp-mailer")
    assert e["state"] == "suspended"
    assert e["connector_id"] == "smtp-mailer"
    assert len(e["history"]) == 6
    # loaded catalog stays live
    reg2.transition("smtp-mailer", "credentialed")
    assert reg2.get("smtp-mailer")["state"] == "credentialed"


def test_load_fails_closed_on_invalid_spec(tmp_path):
    path = str(tmp_path / "catalog.json")
    doc = {"contract": "connector-contract-v1", "catalog": {
        "bad-conn": {"versions": {"1": {
            "spec": good_spec(connector_id="bad-conn",
                              receipts_required=False),
            "state": "listed", "history": []}}}}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f)
    reg = ConnectorRegistry.load(path)
    e = reg.get("bad-conn")
    assert e["state"] == "rejected"          # was stored 'listed'
    assert any("re-validation failed" in h["note"] for h in e["history"])
    assert reg.load_report[0]["action"] == "forced_rejected"


def test_load_rejects_wrong_contract(tmp_path):
    path = str(tmp_path / "catalog.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"contract": "something-else"}, f)
    with pytest.raises(ValueError):
        ConnectorRegistry.load(path)
