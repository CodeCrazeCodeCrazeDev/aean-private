"""Bounded encrypted backup and isolated recovery checks."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from aean.memory import VentureWorkspace
from ops.kernel import Operator
from ops.recovery import (StoreSpec, create_encrypted_backup,
                          restore_encrypted_backup,
                          sqlite_migration_rollback_drill)
from ops.store_consistency import audit_stores


SECRET = "synthetic recovery fixture passphrase"
NOW = lambda: datetime(2026, 11, 15, tzinfo=timezone.utc)


def stores(tmp_path):
    db = tmp_path / "kernel.sqlite"
    operator = Operator(str(db))
    operator.create_venture("recovery-fixture")
    operator.db.close()
    ledger = tmp_path / "venture.jsonl"
    VentureWorkspace(str(ledger), "recovery-fixture", "synthetic").add_evidence(
        "fixture observation", "fixture-source", "2026-11-15", "2026-11-15",
        basis="observed")
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({
        "contract": "package-registry-v1",
        "packages": {"fixture": {"state": "draft"}},
    }), encoding="utf-8")
    return [StoreSpec("kernel.sqlite", "sqlite", db),
            StoreSpec("venture.jsonl", "jsonl", ledger),
            StoreSpec("catalog.json", "json", catalog)]


def test_encrypted_backup_roundtrip_and_receipts(tmp_path):
    source = stores(tmp_path)
    backup = tmp_path / "snapshot.aeanbk"
    created = create_encrypted_backup(
        backup, source, SECRET, rpo_objective_seconds=30, now=NOW)
    assert backup.read_bytes()[:8] == b"AEANBK01"
    assert b"fixture observation" not in backup.read_bytes()
    assert created["source_audit_valid"] is True
    assert created["snapshot_audit_valid"] is True
    assert created["external_copy_created"] is False
    assert created["production_qualified"] is False

    target = tmp_path / "restored"
    receipt = restore_encrypted_backup(
        backup, target, SECRET, rto_objective_seconds=30, now=NOW)
    assert receipt["integrity_verified"] is True
    assert receipt["store_consistency_valid"] is True
    assert receipt["isolated_restore"] is True
    assert (target / "recovery-receipt.json").is_file()
    check = audit_stores(
        kernel_db=target / "stores/kernel.sqlite",
        venture_ledgers=[target / "stores/venture.jsonl"],
        catalogs=[target / "stores/catalog.json"])
    assert check["valid"], check["errors"]


@pytest.mark.parametrize("mode", ["wrong-passphrase", "tamper"])
def test_authentication_failure_never_publishes_partial_restore(tmp_path, mode):
    backup = tmp_path / "snapshot.aeanbk"
    create_encrypted_backup(
        backup, stores(tmp_path), SECRET, rpo_objective_seconds=30, now=NOW)
    passphrase = SECRET
    if mode == "wrong-passphrase":
        passphrase = "different synthetic passphrase"
    else:
        content = bytearray(backup.read_bytes())
        content[len(content) // 2] ^= 1
        backup.write_bytes(content)
    target = tmp_path / "restored"
    with pytest.raises(ValueError):
        restore_encrypted_backup(
            backup, target, passphrase, rto_objective_seconds=30, now=NOW)
    assert not target.exists()


def test_existing_backup_and_restore_targets_are_never_overwritten(tmp_path):
    source = stores(tmp_path)
    backup = tmp_path / "snapshot.aeanbk"
    backup.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        create_encrypted_backup(
            backup, source, SECRET, rpo_objective_seconds=30, now=NOW)
    backup.unlink()
    create_encrypted_backup(
        backup, source, SECRET, rpo_objective_seconds=30, now=NOW)
    target = tmp_path / "restored"
    target.mkdir()
    marker = target / "keep.txt"
    marker.write_text("keep")
    with pytest.raises(FileExistsError):
        restore_encrypted_backup(
            backup, target, SECRET, rto_objective_seconds=30, now=NOW)
    assert marker.read_text() == "keep"


def test_inventory_rejects_duplicate_paths_and_unsafe_names(tmp_path):
    source = stores(tmp_path)
    with pytest.raises(ValueError, match="physical store"):
        create_encrypted_backup(
            tmp_path / "duplicate.aeanbk",
            [source[0], StoreSpec("kernel-copy.sqlite", "sqlite",
                                  source[0].path)], SECRET,
            rpo_objective_seconds=30, now=NOW)
    with pytest.raises(ValueError, match="path segments"):
        create_encrypted_backup(
            tmp_path / "unsafe.aeanbk",
            [StoreSpec("../escape", "sqlite", source[0].path)], SECRET,
            rpo_objective_seconds=30, now=NOW)


def test_short_passphrase_is_rejected_without_creating_backup(tmp_path):
    backup = tmp_path / "snapshot.aeanbk"
    with pytest.raises(ValueError, match="at least 16"):
        create_encrypted_backup(
            backup, stores(tmp_path), "too short",
            rpo_objective_seconds=30, now=NOW)
    assert not backup.exists()


def test_sqlite_migration_probe_rolls_back_logical_schema(tmp_path):
    database = stores(tmp_path)[0].path
    result = sqlite_migration_rollback_drill(database)
    assert result["migration_applied_inside_transaction"] is True
    assert result["rollback_removed_probe"] is True
    assert result["logical_schema_restored"] is True
    assert result["actual_application_migration_tested"] is False
    assert result["production_qualified"] is False
