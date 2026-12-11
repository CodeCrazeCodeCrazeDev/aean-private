"""package-search-v1: deterministic gated ranking over listed,
evidence-fresh Outcome Packages. Advisory only — no quotes, no
purchases, no provisioning."""
import pytest

from ops.claim_graph import ClaimStore
from ops.package_registry import PackageRegistry
from ops.package_search import search, validate_query

_EV = {"authorized budget": {"a": "The authorized budget is KES 0."},
       "delivery capacity": {"a": "The delivery capacity is 2."}}


def _package(pid="pkg-a", expert="expert-1", price=100,
             currency="KES", metric="reply_rate",
             title="Callback plan", outcome="More booked callbacks",
             procedure="Call missed callers within one hour",
             permissions=None):
    return {
        "package_id": pid, "expert_id": expert, "venture_id": "o",
        "title": title, "promised_outcome": outcome, "metric": metric,
        "baseline": "b", "target": "t", "deadline": "d",
        "procedure": procedure, "stop_rule": "s", "refund_rule": "r",
        "data_policy": "d", "price": price,
        "authorized_budget": 50, "currency": currency,
        "required_permissions":
            ["read_call_log"] if permissions is None else permissions,
        "required_evidence_subjects": ["authorized budget",
                                       "delivery capacity"],
        "consent_required": True, "version": 1,
    }


def _listed(tmp_path, packages, name="packages.json"):
    """Build a PackageRegistry with claims and walk each package to
    'listed'. Returns (registry, claims)."""
    claims = ClaimStore(str(tmp_path / "claims.json"))
    pkgs = PackageRegistry(str(tmp_path / name), claims=claims)
    for pkg in packages:
        pkgs.register(pkg)
        pid = pkg["package_id"]
        for st, kw in (("structurally_valid", {}),
                       ("evidence_qualified",
                        {"evidence_by_subject": _EV}),
                       ("operator_review", {}), ("listed", {})):
            pkgs.transition(pid, st, pkg["version"], **kw)
    return pkgs, claims


def test_search_ranks_context_match(tmp_path):
    pkgs, _ = _listed(tmp_path, [
        _package("pkg-reply", title="Missed-call callback recovery",
                 outcome="Recover missed sales calls",
                 procedure="Call every missed caller back within "
                           "60 minutes and book the next step"),
        _package("pkg-invoice", expert="expert-2", metric="invoice_time",
                 title="Invoice chasing", outcome="Faster invoice "
                 "collection", procedure="Send polite invoice "
                 "reminders on a fixed schedule"),
    ])
    rep = search(pkgs, {"terms": ["callback", "missed", "call"]})
    assert rep["contract"] == "package-search-v1"
    assert rep["counts"]["eligible"] == 2
    top = rep["candidates"][0]
    assert top["package_id"] == "pkg-reply"
    assert top["components"]["context_match"] == 1.0
    assert top["score"] > rep["candidates"][1]["score"]
    assert rep["purchase_authorized"] is False
    assert rep["purchase_or_provisioning_executed"] is False


def test_search_excludes_stale_evidence(tmp_path):
    pkgs, claims = _listed(tmp_path, [_package("pkg-a")])
    cid = next(iter(claims._claims))
    claims.transition_claim(cid, "verified")
    claims.transition_claim(cid, "retracted")
    rep = search(pkgs, {"terms": ["callback"]})
    assert rep["counts"]["eligible"] == 0
    assert rep["excluded"][0]["reasons"] == ["stale_evidence"]
    assert cid in rep["excluded"][0]["stale_claims"]


def test_search_budget_currency_gates(tmp_path):
    pkgs, _ = _listed(tmp_path, [
        _package("pkg-cheap", price=100, currency="KES"),
        _package("pkg-pricey", expert="e2", price=900, currency="KES"),
        _package("pkg-usd", expert="e3", price=50, currency="USD"),
    ])
    rep = search(pkgs, {"max_price": 200, "currency": "KES"})
    ids = {c["package_id"] for c in rep["candidates"]}
    assert ids == {"pkg-cheap"}
    reasons = {e["package_id"]: e["reasons"] for e in rep["excluded"]}
    assert reasons["pkg-pricey"] == ["over_budget"]
    assert reasons["pkg-usd"] == ["currency_mismatch"]
    assert reasons["pkg-usd"][0] == "currency_mismatch"
    # max_price without currency fails closed at validation
    with pytest.raises(ValueError, match="currency"):
        validate_query({"max_price": 10})


def test_search_permissions(tmp_path):
    pkgs, _ = _listed(tmp_path, [_package("pkg-a")])
    # grants absent -> unverified annotation, not exclusion
    rep = search(pkgs, {"terms": ["callback"]})
    assert rep["candidates"][0]["permission_status"] == "unverified"
    # satisfied
    rep = search(pkgs, {"granted_permissions": ["read_call_log",
                                               "other"]})
    assert rep["candidates"][0]["permission_status"] == "satisfied"
    # missing -> excluded with exact set
    rep = search(pkgs, {"granted_permissions": ["other"]})
    assert rep["counts"]["eligible"] == 0
    assert rep["excluded"][0]["reasons"] == ["missing_permissions"]
    assert rep["excluded"][0]["missing_permissions"] == ["read_call_log"]


def test_search_exclusions_and_highest_version(tmp_path):
    claims = ClaimStore(str(tmp_path / "claims.json"))
    pkgs = PackageRegistry(str(tmp_path / "packages.json"),
                           claims=claims)
    p1 = _package("pkg-a")
    p2 = dict(_package("pkg-a"), version=2, price=10)
    p3 = _package("pkg-b", expert="expert-9")
    for pkg in (p1, p2, p3):
        pkgs.register(pkg)
        for st, kw in (("structurally_valid", {}),
                       ("evidence_qualified",
                        {"evidence_by_subject": _EV}),
                       ("operator_review", {}), ("listed", {})):
            pkgs.transition(pkg["package_id"], st, pkg["version"],
                            **kw)
    rep = search(pkgs, {"exclude_expert_ids": ["expert-9"]})
    # only the highest listed version of pkg-a surfaces
    assert [c["package_id"] for c in rep["candidates"]] == ["pkg-a"]
    assert rep["candidates"][0]["version"] == 2
    assert [e["package_id"] for e in rep["excluded"]] == ["pkg-b"]
    assert rep["excluded"][0]["reasons"] == ["excluded_expert"]
    rep2 = search(pkgs, {"exclude_package_ids": ["pkg-a"]})
    assert [c["package_id"] for c in rep2["candidates"]] == ["pkg-b"]


def test_search_outcome_counts_optional(tmp_path):
    pkgs, _ = _listed(tmp_path, [_package("pkg-a"),
                                _package("pkg-b", expert="e2")])
    rep = search(pkgs, {})
    assert all(c["verified_observed_outcomes"] == "unmeasured"
               for c in rep["candidates"])
    assert all(c["components"]["verified_outcome_evidence"] is None
               for c in rep["candidates"])
    rep = search(pkgs, {}, outcome_counts={"pkg-a": 3, "pkg-b": 0})
    by_id = {c["package_id"]: c for c in rep["candidates"]}
    assert by_id["pkg-a"]["verified_observed_outcomes"] == 3
    assert by_id["pkg-a"]["components"][
        "verified_outcome_evidence"] == 1.0
    assert by_id["pkg-b"]["verified_observed_outcomes"] == 0
    assert by_id["pkg-b"]["components"][
        "verified_outcome_evidence"] == 0.0


def test_search_outcome_counts_require_minimum_volume(tmp_path):
    pkgs, _ = _listed(tmp_path, [_package("pkg-a"),
                                _package("pkg-b", expert="e2")])
    rep = search(pkgs, {}, outcome_counts={"pkg-a": 1, "pkg-b": 3})
    by_id = {c["package_id"]: c for c in rep["candidates"]}
    assert by_id["pkg-a"]["verified_observed_outcomes"] == 1
    assert by_id["pkg-a"]["verified_outcome_volume"] == "low_volume"
    assert by_id["pkg-a"]["components"][
        "verified_outcome_evidence"] == 0.0
    assert by_id["pkg-b"]["verified_observed_outcomes"] == 3
    assert by_id["pkg-b"]["verified_outcome_volume"] == "sufficient"
    assert by_id["pkg-b"]["components"][
        "verified_outcome_evidence"] == 1.0


def test_search_metric_match_and_tie(tmp_path):
    pkgs, _ = _listed(tmp_path, [
        _package("pkg-a", metric="reply_rate"),
        _package("pkg-b", expert="e2", metric="reply_rate"),
        _package("pkg-c", expert="e3", metric="invoice_time"),
    ])
    rep = search(pkgs, {"metric": "reply_rate"})
    # exact normalized metric equality is a component, not a gate
    assert rep["counts"]["eligible"] == 3
    scores = {c["package_id"]: c["score"] for c in rep["candidates"]}
    assert scores["pkg-a"] == scores["pkg-b"] > scores["pkg-c"]
    assert rep["top_tie"] is True
    tied = [c for c in rep["candidates"] if c.get("top_tie")]
    assert {c["package_id"] for c in tied} == {"pkg-a", "pkg-b"}
    # "reply-rate" normalizes to the same metric
    rep2 = search(pkgs, {"metric": "reply-rate"})
    assert rep2["candidates"][0]["components"]["metric_match"] == 1.0


def test_search_non_listed_never_evaluated(tmp_path):
    claims = ClaimStore(str(tmp_path / "claims.json"))
    pkgs = PackageRegistry(str(tmp_path / "packages.json"),
                           claims=claims)
    pkgs.register(_package("pkg-draft"))  # stays draft
    rep = search(pkgs, {})
    assert rep["counts"] == {"listed_versions_evaluated": 0,
                             "eligible": 0, "excluded": 0}
    assert rep["candidates"] == [] and rep["excluded"] == []


def test_search_query_validation(tmp_path):
    pkgs, _ = _listed(tmp_path, [_package()])
    for bad in ({"unknown_key": 1}, {"terms": "notalist"},
                {"max_price": -1}, {"currency": "usd"},
                {"granted_permissions": "x"}, {"metric": "  "}):
        with pytest.raises(ValueError):
            search(pkgs, bad)
