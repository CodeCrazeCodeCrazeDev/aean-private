"""founder_tick script marketplace_cards — the entrepreneur's regular
tick now surfaces listed-package x customer quote gaps."""
import os

from scripts.founder_tick import marketplace_cards


def _listed_catalog(mdir):
    os.makedirs(mdir, exist_ok=True)
    from ops.claim_graph import ClaimStore
    from ops.package_registry import PackageRegistry
    from ops.quotes import QuoteRegistry
    claims = ClaimStore(os.path.join(mdir, "claims.json"))
    pkgs = PackageRegistry(os.path.join(mdir, "packages.json"),
                           claims=claims)
    pkg = {
        "package_id": "callback-plan-v1", "expert_id": "e",
        "venture_id": "o", "title": "t",
        "promised_outcome": "p", "metric": "m", "baseline": "b",
        "target": "t", "deadline": "d", "procedure": "p",
        "stop_rule": "s", "refund_rule": "r", "data_policy": "d",
        "price": 0, "authorized_budget": 0, "currency": "KES",
        "required_permissions": [],
        "required_evidence_subjects": ["authorized budget",
                                       "delivery capacity"],
        "consent_required": True, "version": 1,
    }
    ev = {"authorized budget":
          {"a": "The authorized budget is KES 0."},
          "delivery capacity":
          {"a": "The delivery capacity is 2."}}
    pkgs.register(pkg)
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": ev}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 1, **kw)
    QuoteRegistry(os.path.join(mdir, "quotes.json"),
                  packages=pkgs).save()


def test_cards_for_gaps_and_dedup(tmp_path):
    mdir = str(tmp_path / "mkt")
    _listed_catalog(mdir)
    cards = marketplace_cards(mdir, ["cust-1", "cust-2"])
    assert len(cards) == 2
    assert all(c["kind"] == "marketplace_proposal" for c in cards)
    # live quote for cust-1 suppresses its card
    from ops.quotes import QuoteRegistry
    from ops.package_registry import PackageRegistry
    from ops.work_orders import WorkOrderRegistry
    from ops.claim_graph import ClaimStore
    claims = ClaimStore.load(os.path.join(mdir, "claims.json"))
    pkgs = PackageRegistry.load(os.path.join(mdir, "packages.json"),
                                claims=claims)
    wos = WorkOrderRegistry(os.path.join(mdir, "work_orders.json"),
                            packages=pkgs)
    quotes = QuoteRegistry.load(os.path.join(mdir, "quotes.json"),
                                packages=pkgs, work_orders=wos)
    quotes.issue("callback-plan-v1", customer="cust-1", goal="g",
                 acceptance_criteria="a", deadline="d",
                 idempotency_key="k1")
    cards2 = marketplace_cards(mdir, ["cust-1", "cust-2"])
    assert [c["customer"] for c in cards2] == ["cust-2"]


def test_absent_catalog_returns_empty(tmp_path):
    assert marketplace_cards(str(tmp_path / "nope"), ["c"]) == []
