"""contract-coverage-v1 — index honesty checker."""

import json

from scripts import contract_coverage as cc


def _root(tmp_path, index_text, audits):
    (tmp_path / "docs").mkdir()
    (tmp_path / "audit").mkdir()
    (tmp_path / "docs" / "24_CONTRACT_INDEX.md").write_text(
        index_text, encoding="utf-8")
    for name, pid in audits.items():
        (tmp_path / "audit" / name).write_text(
            json.dumps({"protocol_id": pid}), encoding="utf-8")
    return tmp_path


def test_all_declared_paths_exist(tmp_path):
    root = _root(
        tmp_path,
        "| contract | spec | impl | test |\n"
        "| c1-v1 | `docs/a.md` | `ops/x.py` | `test_x.py` |\n",
        {"c1.json": "c1-v1"})
    (root / "docs" / "a.md").write_text("x")
    (root / "ops").mkdir()
    (root / "ops" / "x.py").write_text("x")
    (root / "tests").mkdir()
    (root / "tests" / "test_x.py").write_text("x")  # bare name resolves
    doc = cc.scan(root)
    assert doc["missing_declared_paths"] == []
    assert doc["unindexed_audit_contracts"] == []


def test_missing_declared_path_flagged(tmp_path):
    root = _root(
        tmp_path,
        "| contract | spec | impl | test |\n"
        "| c1 | `docs/a.md` | `ops/nope.py` | - |\n",
        {"c1.json": "c1-v1"})
    (root / "docs" / "a.md").write_text("x")
    doc = cc.scan(root)
    assert doc["missing_declared_paths"] == [
        {"row": "c1", "path": "ops/nope.py"}]


def test_unindexed_audit_flagged(tmp_path):
    root = _root(tmp_path, "| nothing indexed here |\n",
                 {"orphan.json": "orphan-v1"})
    doc = cc.scan(root)
    assert doc["unindexed_audit_contracts"] == [
        {"protocol_id": "orphan-v1", "audit": "audit/orphan.json"}]


def test_non_path_backticks_ignored(tmp_path):
    root = _root(
        tmp_path,
        "| x | `mode=ro` `mutates:false` | `n` | - |\n",
        {})
    doc = cc.scan(root)
    assert doc["missing_declared_paths"] == []
