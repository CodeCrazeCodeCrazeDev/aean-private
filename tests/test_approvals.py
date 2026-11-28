"""approvals-v1: pending -> operator decide -> execute via execute_tool
with hash-bound payload, idempotency, transient grants and the
orphan-receipt audit query."""
import json
import time

import pytest

from ops.approvals import Approvals, payload_hash
from ops.kernel import Operator


@pytest.fixture
def env():
    op = Operator(":memory:")
    vid = op.create_venture("v")
    appr = Approvals(op)
    calls = []

    def provider(payload, ctx):
        calls.append(payload)
        return {"status": "completed", "echo": payload, "cost": 0.0}

    return {"op": op, "vid": vid, "appr": appr, "calls": calls,
            "reg": {"email_send": provider,
                    "page_deploy": provider}}


def test_request_dedupes_identical_pending(env):
    a = env["appr"].request(env["vid"], "email_send",
                            {"to_alias": "contact-1"}, "agent")
    b = env["appr"].request(env["vid"], "email_send",
                            {"to_alias": "contact-1"}, "agent")
    assert a == b and len(env["appr"].pending(env["vid"])) == 1


def test_unknown_kind_rejected(env):
    with pytest.raises(ValueError):
        env["appr"].request(env["vid"], "wire_money", {}, "agent")


def test_only_operator_decides(env):
    iid = env["appr"].request(env["vid"], "email_send", {"x": 1},
                             "agent")
    with pytest.raises(PermissionError):
        env["appr"].decide(iid, True, decided_by="aean-model")
    r = env["appr"].decide(iid, True, decided_by="operator",
                           seconds=42.0)
    assert r["status"] == "approved"


def test_unapproved_never_executes(env):
    iid = env["appr"].request(env["vid"], "email_send", {"x": 1},
                             "agent")
    with pytest.raises(PermissionError):
        env["appr"].execute(iid, env["reg"])
    env["appr"].decide(iid, False)
    with pytest.raises(PermissionError):
        env["appr"].execute(iid, env["reg"])
    assert env["calls"] == []


def test_approved_executes_once_with_receipt(env):
    payload = {"to_alias": "contact-7", "subject": "hi"}
    iid = env["appr"].request(env["vid"], "email_send", payload,
                             "agent")
    env["appr"].decide(iid, True)
    out = env["appr"].execute(iid, env["reg"])
    assert out["status"] == "executed" and out["receipt_id"]
    assert env["calls"] == [payload]
    # re-execute is idempotent — the provider is NOT called again
    out2 = env["appr"].execute(iid, env["reg"])
    assert out2["idempotent"] and len(env["calls"]) == 1
    # the transient grant is gone
    assert not env["op"].check(env["vid"], "tool:email_send", 1)
    # audit: the receipt joins the approval
    assert env["appr"].orphan_receipts() == []


def test_payload_tamper_detected(env):
    iid = env["appr"].request(env["vid"], "email_send",
                             {"to_alias": "contact-1"}, "agent")
    env["appr"].decide(iid, True)
    env["op"].db.execute(
        "UPDATE pending_items SET payload_json=? WHERE id=?",
        (json.dumps({"to_alias": "evil@x.com"}), iid))
    with pytest.raises(PermissionError):
        env["appr"].execute(iid, env["reg"])


def test_expiry_blocks_decide(env):
    iid = env["appr"].request(env["vid"], "email_send", {},
                             "agent", ttl_seconds=0.05)
    time.sleep(0.1)
    with pytest.raises(ValueError):
        env["appr"].decide(iid, True)
    assert env["appr"].pending() == []


def test_grant_kind_issues_timeboxed_permission(env):
    iid = env["appr"].request(env["vid"], "mail_poll",
                             {"ttl_seconds": 60}, "agent")
    env["appr"].decide(iid, True)
    out = env["appr"].execute(iid, env["reg"])
    assert out["status"] == "executed"
    assert env["op"].check(env["vid"], "mail_poll", 1)


def test_receipts_without_approval_are_orphans(env):
    # simulate a direct tool call made outside the approvals path
    op, vid = env["op"], env["vid"]
    op.grant(vid, "tool:email_send", 1, "operator")
    tid = op.spawn_task(vid, "rogue")
    op.execute_tool(tid, vid, "rogue", "email_send", {},
                    lambda a: {"status": "completed"})
    assert env["appr"].orphan_receipts() == [op.db.execute(
        "SELECT id FROM tool_receipts").fetchone()["id"]]


def test_failed_execution_receipt_is_not_orphan(env):
    """execute() stamps receipt_id on the item even when the provider
    returns status=failed — that receipt came through the approval
    chain, so it must not trip the no-unapproved-action audit."""
    appr, reg = env["appr"], dict(env["reg"])
    reg["email_send"] = lambda payload, ctx: {"status": "failed",
                                             "error": "smtp down"}
    iid = appr.request(env["vid"], "email_send", {"x": 1}, "agent")
    appr.decide(iid, True)
    out = appr.execute(iid, reg)
    assert out["status"] == "failed" and out["receipt_id"]
    assert appr.orphan_receipts() == []


def test_event_chain_still_verifies(env):
    iid = env["appr"].request(env["vid"], "email_send", {"x": 1},
                             "agent")
    env["appr"].decide(iid, True, seconds=5)
    env["appr"].execute(iid, env["reg"])
    env["appr"].decide  # noqa
    v = env["op"].verify_event_chain()
    assert v["ok"] and v["checked"] > 5
