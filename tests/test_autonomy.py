"""autonomy-policy-v1 — bounded L3 envelopes, operator-only grants."""
import pytest

from ops.autonomy import ACTION_CLASSES, AutonomyPolicy, LEVELS
from ops.kernel import Operator


def _setup():
    op = Operator(":memory:")
    vid = op.create_venture("auto-fixture")
    return op, AutonomyPolicy(op), vid


def test_grant_requires_operator_and_valid_class():
    op, pol, vid = _setup()
    with pytest.raises(PermissionError):
        pol.grant(vid, "email_send", "L3", 1000, actor="agent")
    with pytest.raises(ValueError):
        pol.grant(vid, "bogus", "L1", actor="operator")
    with pytest.raises(ValueError):
        pol.grant(vid, "email_send", "L9", actor="operator")


def test_l3_external_requires_budget():
    op, pol, vid = _setup()
    with pytest.raises(ValueError):
        pol.grant(vid, "email_send", "L3", 0, actor="operator")
    g = pol.grant(vid, "email_send", "L3", 5000, actor="operator")
    assert g["level"] == "L3"


def test_evaluate_levels_and_budget():
    op, pol, vid = _setup()
    # no grant -> approval_required (L1 default)
    r = pol.evaluate(vid, "email_send", 100)
    assert r["decision"] == "approval_required"
    pol.grant(vid, "email_send", "L3", 1000, actor="operator")
    assert pol.evaluate(vid, "email_send", 400)["decision"] == "allow"
    assert pol.evaluate(vid, "email_send", 1200)["decision"] == \
        "approval_required"   # over per-action cap
    # non-monetary class still gated by level only
    pol.grant(vid, "research", "L3", 0, actor="operator")
    assert pol.evaluate(vid, "research")["decision"] == "allow"


def test_revoke_is_operator_only_and_terminates():
    op, pol, vid = _setup()
    g = pol.grant(vid, "draft", "L3", 0, actor="operator")
    with pytest.raises(PermissionError):
        pol.revoke(g["grant_id"], reason="x", actor="agent")
    pol.revoke(g["grant_id"], reason="operator review", actor="operator")
    assert pol.evaluate(vid, "draft")["decision"] == "approval_required"


def test_promotion_review_never_self_applies():
    op, pol, vid = _setup()
    pol.grant(vid, "email_send", "L1", actor="operator")
    rec = pol.promotion_review(vid)
    assert rec["self_promotion"] is False
    assert all(r["recommend"] != "L4" for r in rec["recommendations"])


def test_self_funding_status_read_only():
    op, pol, vid = _setup()
    st = pol.self_funding_status(vid)
    assert st["revenue_minor"] == 0 and st["cost_usd"] == 0.0
    assert st["self_funding_candidate"] is False
    assert st["mutates"] is False


def test_evaluate_rejects_nonfinite_and_negative_amounts():
    """The external-action door must fail closed: NaN sailed past every
    `>` comparison into 'allow'; a negative amount deflated
    spent+amount and bypassed budget exhaustion."""
    op, pol, vid = _setup()
    pol.grant(vid, "spend", "L3", 1000, actor="operator")
    assert pol.evaluate(vid, "spend", 500)["decision"] == "allow"
    for bad in (float("nan"), float("inf"), -50, "500", None):
        r = pol.evaluate(vid, "spend", bad)
        assert r["decision"] == "approval_required", bad
        assert "amount_minor" in r["reason"]


def test_evaluate_spend_survives_missing_receipts_table():
    """A kernel without tool_receipts must not crash the door."""
    op, pol, vid = _setup()
    pol.grant(vid, "spend", "L3", 1000, actor="operator")
    op.db.execute("DROP TABLE IF EXISTS tool_receipts")
    assert pol.evaluate(vid, "spend", 500)["decision"] == "allow"
    assert pol.evaluate(vid, "spend", 2000)["decision"] == \
        "approval_required"
