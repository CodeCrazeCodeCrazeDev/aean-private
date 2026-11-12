"""venture_decision_report marketplace section — read-only catalog +
pending-approval lines appended before sign-off."""
import os

from ops import Operator
from ops.approvals import Approvals
from scripts.venture_decision_report import (marketplace_lines,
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
