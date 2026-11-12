"""claim-graph-v1: claim lifecycle, correction-as-new-claim,
dependency invalidation, and the package_registry freshness gate
(21 §4.3 — stale claims cannot authorize work)."""
import json

import pytest

from ops.claim_graph import ClaimStore
from ops.package_registry import PackageRegistry
from ops.work_orders import WorkOrderRegistry


def claim(**over):
    c = {"claim_id": "budget-2026", "subject": "authorized budget",
         "value": "KES 0", "provenance": "reported_by_source",
         "source_id": "doc-1"}
    c.update(over)
    return c


def _package(**over):
    pkg = {
        "package_id": "callback-plan-v1", "expert_id": "expert-7",
        "venture_id": "owner-3", "title": "Manual callback plan",
        "promised_outcome": "Prioritized callback plan delivered",
        "metric": "verified_callback_plan", "baseline": "no plan",
        "target": "one reviewed plan", "deadline": "2 business days",
        "procedure": "Review owned missed-call records and draft a plan",
        "stop_rule": "stop if consent expires or evidence conflicts",
        "refund_rule": "full refund if verified plan is not delivered",
        "data_policy": "venture isolated; delete on withdrawal",
        "price": 0, "authorized_budget": 0, "currency": "KES",
        "required_permissions": ["read_owned_call_log"],
        "required_evidence_subjects": ["authorized budget",
                                       "delivery capacity"],
        "consent_required": True, "version": 1,
    }
    pkg.update(over)
    return pkg


ELIGIBLE = {
    "authorized budget": {"a": "The authorized budget is KES 0."},
    "delivery capacity": {"a": "The delivery capacity is 2 units."},
}


def _walk_to_listed(packages, claims=None, version=1):
    packages.register(_package(version=version))
    pid = "callback-plan-v1"
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": ELIGIBLE}),
                   ("operator_review", {}), ("listed", {})):
        packages.transition(pid, st, version, **kw)
    return pid, version


# ---------- claim lifecycle ----------

def test_claim_lifecycle_and_illegal_moves():
    cs = ClaimStore()
    cs.register_claim(claim())
    with pytest.raises(ValueError):
        cs.transition_claim("budget-2026", "expired")   # reported ->
    # reported cannot expire directly; must verify first
    cs.transition_claim("budget-2026", "verified")
    cs.transition_claim("budget-2026", "expired")
    assert cs.get("budget-2026")["status"] == "expired"
    with pytest.raises(ValueError):
        cs.transition_claim("budget-2026", "verified")  # terminal


def test_reported_cannot_jump_to_superseded():
    cs = ClaimStore()
    cs.register_claim(claim())
    with pytest.raises(ValueError):
        cs.transition_claim("budget-2026", "superseded")


def test_correct_registers_new_claim_and_supersedes_old():
    cs = ClaimStore()
    cs.register_claim(claim())
    cs.transition_claim("budget-2026", "verified")
    new = cs.correct("budget-2026",
                     claim(claim_id="ignored",
                           value="KES 100",
                           subject="authorized budget"))
    assert new["claim_id"].startswith("budget-2026-c")
    assert new["supersedes"] == "budget-2026"
    assert cs.get("budget-2026")["status"] == "superseded"
    assert cs.get(new["claim_id"])["status"] == "reported"


def test_duplicate_claim_id_rejected():
    cs = ClaimStore()
    cs.register_claim(claim())
    with pytest.raises(ValueError):
        cs.register_claim(claim(value="different"))


def test_claim_validation():
    cs = ClaimStore()
    with pytest.raises(ValueError):
        cs.register_claim(claim(provenance="vibes"))
    with pytest.raises(ValueError):
        cs.register_claim(claim(value=" "))
    with pytest.raises(ValueError):
        cs.register_claim(claim(claim_id="Bad ID!"))


# ---------- dependency index ----------

def test_stale_claims_and_dependents_blast_radius():
    cs = ClaimStore()
    cs.register_claim(claim())
    cs.add_dependency("package", "pkg@v1", "budget-2026")
    assert cs.stale_claims("package", "pkg@v1") == []
    cs.transition_claim("budget-2026", "verified")
    cs.transition_claim("budget-2026", "retracted")
    stale = cs.stale_claims("package", "pkg@v1")
    assert stale == [{"claim_id": "budget-2026",
                      "status": "retracted"}]
    assert cs.dependents_of("budget-2026") == [
        {"owner_kind": "package", "owner_id": "pkg@v1"}]


def test_missing_claim_fails_closed():
    cs = ClaimStore()
    cs._deps[("package", "pkg@v1")] = {"ghost-claim"}
    stale = cs.stale_claims("package", "pkg@v1")
    assert stale == [{"claim_id": "ghost-claim",
                      "status": "missing"}]


def test_claim_persistence_roundtrip_and_fail_closed(tmp_path):
    path = str(tmp_path / "claims.json")
    cs = ClaimStore(path)
    cs.register_claim(claim())
    cs.add_dependency("package", "pkg@v1", "budget-2026")
    cs2 = ClaimStore.load(path)
    assert cs2.get("budget-2026")["status"] == "reported"
    assert cs2.stale_claims("package", "pkg@v1") == []

    bad = str(tmp_path / "bad.json")
    doc = {"contract": "claim-graph-v1",
           "claims": {"x": {"claim_id": "x", "subject": "s",
                            "value": "v", "provenance": "bogus",
                            "status": "verified"}},
           "dependencies": {}}
    with open(bad, "w", encoding="utf-8") as f:
        json.dump(doc, f)
    cs3 = ClaimStore.load(bad)
    assert cs3.get("x")["status"] == "retracted"
    assert cs3.load_report[0]["action"] == "forced_retracted"


# ---------- package wiring (21 §4.3) ----------

def test_evidence_qualified_registers_claims_and_deps():
    claims = ClaimStore()
    pkgs = PackageRegistry(claims=claims)
    _walk_to_listed(pkgs)
    stale = claims.stale_claims("package",
                                "callback-plan-v1@v1")
    assert stale == []
    # two subjects x one doc each = two claims + two deps
    cids = [c for c in claims._claims]
    assert len(cids) == 2
    assert all(c.startswith("callback-plan-v1@v1:")
               for c in cids)


def test_invalidated_claim_blocks_purchasable_and_quote():
    claims = ClaimStore()
    pkgs = PackageRegistry(claims=claims)
    _walk_to_listed(pkgs)
    wo = WorkOrderRegistry(packages=pkgs)
    # find the claim backing 'authorized budget'
    target = next(c for c in claims._claims
                  if "authorized_budget" in c)
    claims.transition_claim(target, "verified")
    claims.transition_claim(target, "retracted")
    assert pkgs.purchasable("callback-plan-v1") is None
    st = pkgs.staleness("callback-plan-v1")
    assert st["stale"] and st["stale"][0]["status"] == "retracted"
    with pytest.raises(ValueError, match="invalidated"):
        wo.quote("callback-plan-v1", customer="o", goal="g",
                 acceptance_criteria="a", approved_budget=0,
                 deadline="d", idempotency_key="q1")


def test_correction_does_not_unstale_old_version():
    """A superseding claim fixes the CLAIM graph, not the package:
    the listed v1 stays invalidated — remediation is a new package
    version re-earning qualification with fresh evidence."""
    claims = ClaimStore()
    pkgs = PackageRegistry(claims=claims)
    _walk_to_listed(pkgs)
    target = next(c for c in claims._claims
                  if "authorized_budget" in c)
    claims.transition_claim(target, "verified")
    claims.transition_claim(target, "retracted")
    claims.correct(target, {"subject": "authorized budget",
                            "value": "KES 50",
                            "provenance": "reported_by_source"})
    # old claim still superseded/retracted -> v1 still blocked
    assert pkgs.purchasable("callback-plan-v1") is None
    # v2 with fresh evidence is purchasable after full qualification
    pkgs.register(_package(version=2))
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": ELIGIBLE}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 2, **kw)
    assert pkgs.purchasable("callback-plan-v1")["version"] == 2
    assert pkgs.get("callback-plan-v1", version=1)["state"] == "listed"


def test_unbound_claims_store_keeps_legacy_behavior():
    pkgs = PackageRegistry()                # no claims bound
    _walk_to_listed(pkgs)
    assert pkgs.purchasable("callback-plan-v1") is not None
    assert pkgs.staleness("callback-plan-v1")["bound"] is False
