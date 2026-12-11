"""venture_decision_report marketplace section — read-only catalog +
pending-approval lines appended before sign-off."""
import hashlib
import json
import os

from aean.memory import VentureWorkspace
from ops import Operator
from ops.approvals import Approvals
from scripts.venture_decision_report import (load_ledger,
                                             marketplace_lines,
                                             report)


def _venture_rec():
    return {"kind": "venture", "venture_id": "v",
            "created_at": "2026-01-01T00:00:00", "business_type": "svc"}


def test_no_marketplace_no_section(tmp_path):
    lines = marketplace_lines(str(tmp_path / "absent"),
                              str(tmp_path / "no.db"), "v")
    assert lines == []
    md = report([_venture_rec()], True, "v", extra_lines=lines)
    assert "Marketplace" not in md


def test_marketplace_section_renders(tmp_path):
    # catalog with one draft package
    mdir = tmp_path / "mkt"
    mdir.mkdir()
    from ops.package_registry import PackageRegistry
    PackageRegistry(str(mdir / "packages.json")).register(
        {"package_id": "demo-pkg", "version": 1})
    # kernel db with venture + one pending approval
    kdb = str(tmp_path / "k.db")
    op = Operator(kdb)
    vid = op.create_venture("v")
    appr = Approvals(op)
    appr.request(vid, "quote_issue",
                 {"package_id": "demo-pkg"}, "founder_tick")
    op.db.close()

    lines = marketplace_lines(str(mdir), kdb, "v")
    text = "\n".join(lines)
    assert "Marketplace & approvals" in text
    assert "demo-pkg" not in text          # states summarized, not ids
    assert "draft 1" in text
    assert "#1 quote_issue" in text

    md = report([_venture_rec()], True, "v", extra_lines=lines)
    assert "## Marketplace & approvals" in md
    assert md.index("Marketplace") < md.index("Operator sign-off")


def test_load_ledger_uses_shared_id_bound_chain_check(tmp_path):
    path = tmp_path / "v.jsonl"
    VentureWorkspace(str(path), "v", business_type="svc")
    recs, ok = load_ledger(str(path))
    assert ok is True and recs
    event = json.loads(path.read_text(encoding="utf-8").strip())
    bad = dict(event)
    bad["id"] = "0" * 16
    body = {k: v for k, v in bad.items() if k != "hash"}
    bad["hash"] = hashlib.sha256(json.dumps(
        body, sort_keys=True, allow_nan=False).encode()).hexdigest()
    path.write_text(json.dumps(bad, sort_keys=True) + "\n",
                    encoding="utf-8")
    recs, ok = load_ledger(str(path))
    assert ok is False


def test_unreadable_approval_queue_discloses(tmp_path):
    """A kernel db that exists but cannot be read must surface as
    'unreadable' — pending approvals may never render as absent."""
    kdb = tmp_path / "k.db"
    kdb.write_bytes(b"not a sqlite database")
    lines = marketplace_lines(str(tmp_path / "absent"), str(kdb), "v")
    text = "\n".join(lines)
    assert "Marketplace & approvals" in text
    assert "pending approvals unreadable" in text


def test_broken_catalog_scan_discloses(tmp_path, monkeypatch):
    """A catalog dir that exists but whose scan raises must also say
    unreadable instead of rendering a clean empty section."""
    mdir = tmp_path / "mkt"
    mdir.mkdir()
    import scripts.sleep_cycle as sc
    monkeypatch.setattr(sc, "stage_marketplace",
                        lambda *a, **k: 1 / 0)
    lines = marketplace_lines(str(mdir), str(tmp_path / "no.db"), "v")
    text = "\n".join(lines)
    assert "catalog scan unreadable" in text
