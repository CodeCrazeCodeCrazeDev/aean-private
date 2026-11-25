"""Executable checks for economic-safety-kernel-v1 (upgrade 05)."""
import ast
import pathlib
import sqlite3

import pytest

from ops.authorization import AuthorizationLedger
from ops.kernel import Operator, PermissionDenied
from ops.safety_kernel import EconomicSafetyKernel, SafetyViolation

POLICY = {"currency": "USD", "minor_per_unit": 100,
          "per_action_cap_minor": 5_000, "period_cap_minor": 8_000,
          "period_seconds": 30 * 86400,
          "signatory_limits_minor": {"operator": 50_000, "cfo-agent": 1_000},
          "data_clearances": {"analyst": ["aggregate_metrics"]},
          "cash_floor_minor": 10_000, "max_counterparty_share": 0.6}


def kernel(cash=30_000, **policy):
    op = Operator()
    vid = op.create_venture("esk")
    k = EconomicSafetyKernel(op, vid)
    k.set_policy({**POLICY, **policy})
    if cash is not None:
        k.record_cash(cash, source="bank-statement-2026-11")
    return op, vid, k


def spend(rid, amount=1_000, cp="vendor-a", **kw):
    return {"request_id": rid, "kind": "spend", "principal": "operator",
            "amount_minor": amount, "currency": "USD", "counterparty": cp,
            **kw}


def violations(k, req):
    with pytest.raises(SafetyViolation) as e:
        k.reserve(req)
    return e.value.args[0]


def test_no_policy_denies_and_only_operator_configures():
    op = Operator()
    vid = op.create_venture("x")
    k = EconomicSafetyKernel(op, vid)
    assert k.evaluate(spend("r"))["violations"] == ["no_valid_policy"]
    with pytest.raises(PermissionError):
        k.set_policy(POLICY, by="planner-agent")
    with pytest.raises(PermissionError):
        k.record_cash(1, source="s", by="planner-agent")
    with pytest.raises(ValueError):
        k.set_policy({**POLICY, "per_action_cap_minor": 1.5})


def test_spending_caps_and_cash_floor():
    op, vid, k = kernel()
    assert "spend:per_action_cap_exceeded" in violations(k, spend("a", 6_000))
    k.reserve(spend("b", 4_000, cp="vendor-a"))
    k.reserve(spend("c", 3_000, cp="vendor-b"))
    assert "spend:period_cap_exceeded" in violations(k, spend("d", 2_000,
                                                              cp="vendor-c"))
    op2, _, k2 = kernel(cash=12_000)
    assert "risk:cash_floor_breached" in violations(k2, spend("e", 3_000))
    op3, _, k3 = kernel(cash=None)
    assert "risk:no_operator_cash_position" in violations(k3, spend("f"))


def test_counterparty_concentration():
    op, vid, k = kernel(period_cap_minor=20_000, cash=100_000)
    k.reserve(spend("a", 5_000, cp="vendor-a"))
    assert "risk:counterparty_concentration" in violations(
        k, spend("b", 5_000, cp="vendor-a"))
    k.reserve(spend("c", 5_000, cp="vendor-b"))


def test_contract_authority_requires_receipt_scope_and_signatory():
    op, vid, k = kernel()
    req = {"request_id": "k1", "kind": "contract", "principal": "cfo-agent",
           "amount_minor": 2_000, "currency": "USD", "counterparty": "saas"}
    v = violations(k, req)
    assert "contract:value_exceeds_signatory_limit" in v
    assert "contract:authorization_receipt_missing" in v
    auth = AuthorizationLedger(op)
    rec = auth.issue(vid, "contract:commit", {"max_value_minor": 3_000})
    ok = {**req, "request_id": "k2", "principal": "operator",
          "authorization_id": rec["id"]}
    assert k.reserve(ok)["status"] == "reserved"
    big = {**ok, "request_id": "k3", "amount_minor": 4_000}
    assert "contract:value_exceeds_authorized_scope" in violations(k, big)
    auth.revoke(rec["id"])
    late = {**ok, "request_id": "k4", "amount_minor": 1_000}
    assert "contract:authorization_status_revoked" in violations(k, late)


def test_data_access_and_transaction_integrity():
    op, vid, k = kernel()
    d = {"request_id": "d1", "kind": "data_access", "principal": "analyst",
         "data_class": "customer_pii"}
    assert violations(k, d) == ["data:principal_not_cleared_for_class"]
    assert k.reserve({**d, "request_id": "d2",
                      "data_class": "aggregate_metrics"})["status"] == "reserved"
    t = {"request_id": "t1", "kind": "transfer", "principal": "operator",
         "amount_minor": 500, "currency": "USD", "counterparty": "vendor-a",
         "entries": [{"account": "expense", "debit_minor": 500},
                     {"account": "cash", "credit_minor": 400}]}
    assert "integrity:entries_unbalanced" in violations(k, t)
    assert "integrity:currency_mismatch" in violations(
        k, spend("x", currency="EUR"))
    assert "integrity:amount_not_positive_integer_minor_units" in violations(
        k, spend("y", 10.5))
    k.reserve(spend("z", 1_000))
    assert k.reserve(spend("z", 1_000))["replayed"] is True
    with pytest.raises(SafetyViolation):
        k.reserve(spend("z", 1_001))
    with pytest.raises(SafetyViolation):
        k.settle("z", 1_200)
    k.settle("z", 900)
    with pytest.raises(sqlite3.DatabaseError):
        op.db.execute("DELETE FROM esk_requests")
    with pytest.raises(sqlite3.DatabaseError):
        op.db.execute("UPDATE esk_policy SET policy_json='{}'")


def test_execute_tool_rechecks_reservation():
    op, vid, k = kernel()
    op.register_agent("worker")
    op.grant(vid, "tool:pay_vendor", 1, "operator")
    k.reserve(spend("p1", 2_000))
    tid = op.spawn_task(vid, "pay", payload={"economic_request_id": "p1"},
                        budget_cap=100)
    with pytest.raises(PermissionError):
        op.execute_tool(tid, vid, "worker", "pay_vendor", {}, lambda a: {},
                        est_cost=25)
    out = op.execute_tool(tid, vid, "worker", "pay_vendor", {},
                          lambda a: {"cost": 20}, est_cost=20)
    assert out["cost"] == 20
    tid2 = op.spawn_task(vid, "pay", payload={"economic_request_id": "nope"})
    with pytest.raises(PermissionError):
        op.execute_tool(tid2, vid, "worker", "pay_vendor", {}, lambda a: {})
    k.reserve(spend("p2", 1_000, cp="vendor-b"))
    k.set_policy({**POLICY, "per_action_cap_minor": 4_000})
    tid3 = op.spawn_task(vid, "pay", payload={"economic_request_id": "p2"})
    with pytest.raises(PermissionError, match="policy changed"):
        op.execute_tool(tid3, vid, "worker", "pay_vendor", {}, lambda a: {})


def test_kernel_is_independent_of_cognition_modules():
    src = pathlib.Path("ops/safety_kernel.py").read_text()
    mods = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.ImportFrom):
            mods.add((node.level, node.module))
        elif isinstance(node, ast.Import):
            mods.update((0, a.name) for a in node.names)
    allowed = {(0, "__future__"), (0, "hashlib"), (0, "json"), (0, "time"),
               (1, "authorization")}
    assert mods <= allowed, mods


def test_reservation_is_consumed_by_one_execution():
    op, vid, k = kernel()
    op.register_agent("worker")
    op.grant(vid, "tool:pay_vendor", 1, "operator")
    k.reserve(spend("p1", 2_000))
    t1 = op.spawn_task(vid, "pay", payload={"economic_request_id": "p1"})
    op.execute_tool(t1, vid, "worker", "pay_vendor", {},
                    lambda a: {"cost": 20}, est_cost=20, idempotency_key="k")
    assert op.execute_tool(t1, vid, "worker", "pay_vendor", {},
                           lambda a: {"cost": 99}, est_cost=20,
                           idempotency_key="k")["cost"] == 20
    t2 = op.spawn_task(vid, "pay", payload={"economic_request_id": "p1"})
    with pytest.raises(PermissionError, match="already consumed"):
        op.execute_tool(t2, vid, "worker", "pay_vendor", {},
                        lambda a: {"cost": 20}, est_cost=20)
    assert k.settle("p1", 2_000)["status"] == "settled"


def test_cash_refresh_keeps_open_reservations_committed():
    op, vid, k = kernel()
    k.reserve(spend("r1", 5_000))
    k.record_cash(15_000, source="bank-statement-2026-12")
    assert "risk:cash_floor_breached" in violations(k, spend("r2", 1_000))


def test_legacy_request_table_gains_consumed_by():
    op = Operator()
    op.db.execute("CREATE TABLE esk_requests(id INTEGER PRIMARY KEY, "
                  "venture_id INTEGER NOT NULL, request_id TEXT NOT NULL, "
                  "kind TEXT NOT NULL, principal TEXT NOT NULL, amount_minor "
                  "INTEGER NOT NULL, counterparty TEXT, authorization_id "
                  "INTEGER, payload_hash TEXT NOT NULL, policy_id INTEGER, "
                  "status TEXT NOT NULL, violations TEXT NOT NULL, "
                  "settled_minor INTEGER, created_at REAL NOT NULL, "
                  "updated_at REAL NOT NULL, UNIQUE(venture_id, request_id))")
    EconomicSafetyKernel(op, op.create_venture("legacy"))
    cols = {r[1] for r in op.db.execute("PRAGMA table_info(esk_requests)")}
    assert "consumed_by" in cols
