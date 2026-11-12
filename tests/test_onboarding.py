"""onboarding-status-v1: per-expert lifecycle rollup, derived only."""
import pytest

from ops.claim_graph import ClaimStore
from ops.onboarding import onboarding_status
from ops.org_identity import OrgDirectory
from ops.package_registry import PackageRegistry

_EV = {"authorized budget": {"a": "The authorized budget is KES 0."}}


def _pkg(pid, expert):
    return {
        "package_id": pid, "expert_id": expert, "venture_id": "o",
        "title": "t", "promised_outcome": "p", "metric": "m",
        "baseline": "b", "target": "t", "deadline": "d",
        "procedure": "p", "stop_rule": "s", "refund_rule": "r",
        "data_policy": "d", "price": 0, "authorized_budget": 0,
        "currency": "KES", "required_permissions": [],
        "required_evidence_subjects": ["authorized budget"],
        "consent_required": True, "version": 1,
    }


def _world():
    claims = ClaimStore()
    pkgs = PackageRegistry(claims=claims)
    # expert-a: one listed package
    pkgs.register(_pkg("pkg-a1", "expert-a"))
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": _EV}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("pkg-a1", st, 1, **kw)
    # expert-b: two drafts, never submitted
    pkgs.register(_pkg("pkg-b1", "expert-b"))
    pkgs.register(_pkg("pkg-b2", "expert-b"))
    return pkgs


def test_empty_world():
    rep = onboarding_status()
    assert rep["experts"] == [] and rep["experts_total"] == 0
    assert rep["sources"] == {"packages": False, "orgs": False}
    assert rep["advisory_only"] and rep["mutates"] is False


def test_per_expert_rollup():
    rep = onboarding_status(packages=_world())
    by = {e["expert_id"]: e for e in rep["experts"]}
    a = by["expert-a"]
    assert a["packages_total"] == 1 and a["listed"] == 1
    assert a["furthest_stage"] == "listed"
    assert a["by_state"] == {"listed": 1}
    assert a["blockers"] == []
    b = by["expert-b"]
    assert b["packages_total"] == 2 and b["listed"] == 0
    assert b["furthest_stage"] == "draft"
    assert b["by_state"] == {"draft": 2}
    assert "nothing_listed" in b["blockers"]
    # deterministic order: expert-b has more packages -> first
    assert rep["experts"][0]["expert_id"] == "expert-b"


def test_org_join_is_hint_only():
    pkgs = _world()
    orgs = OrgDirectory()
    orgs.create_org("acme", "Acme", "owner-x")
    orgs.add_member("acme", "expert-a", "member")
    orgs.add_member("acme", "not-an-expert", "viewer")
    rep = onboarding_status(packages=pkgs, orgs=orgs)
    by = {e["expert_id"]: e for e in rep["experts"]}
    assert by["expert-a"]["orgs"] == ["acme"]
    assert by["expert-b"]["orgs"] == []
    assert "not-an-expert" not in by


def test_stale_listed_blocks():
    pkgs = _world()
    claims = pkgs.claims
    cid = next(c for c in claims._claims
               if c.startswith("pkg-a1@v1"))
    claims.transition_claim(cid, "verified")
    claims.transition_claim(cid, "retracted")
    rep = onboarding_status(packages=pkgs)
    a = next(e for e in rep["experts"]
             if e["expert_id"] == "expert-a")
    assert a["stale_listed"] == 1
    assert "stale_evidence_on_listed" in a["blockers"]
