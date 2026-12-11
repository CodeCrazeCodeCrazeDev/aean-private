"""Encrypted, inventory-bound recovery drills for AEAN business stores.

This module is deliberately local and operator-controlled. It proves that a
declared set of stores can be snapshotted, encrypted, restored into a new
isolated directory, integrity checked, and subjected to a rollback probe. It
does not schedule backups, create an off-site copy, or qualify production DR.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import struct
import tempfile
import time
import zipfile
from dataclasses import dataclass

from aean.memory import fsync_dir
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from ops.store_consistency import audit_stores


PROTOCOL = "business-recovery-drill-v1"
MAGIC = b"AEANBK01"
PREFIX = struct.Struct(">8sI")
KDF_ITERATIONS = 600_000
MAX_KDF_ITERATIONS = 2_000_000
CHUNK = 1024 * 1024
MAX_STORES = 1_000
MAX_RESTORE_BYTES = 4 * 1024 * 1024 * 1024
ALLOWED_FAMILIES = frozenset({"sqlite", "jsonl", "json"})
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


@dataclass(frozen=True)
class StoreSpec:
    name: str
    family: str
    path: Path

    @classmethod
    def from_mapping(cls, value: dict) -> "StoreSpec":
        return cls(str(value["name"]), str(value["family"]),
                   Path(value["path"]))


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _derive(passphrase: str, salt: bytes, iterations: int) -> bytes:
    if not isinstance(passphrase, str) or len(passphrase) < 16:
        raise ValueError("backup passphrase must contain at least 16 characters")
    return PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt,
        iterations=iterations).derive(passphrase.encode("utf-8"))


def _validate_specs(stores: Iterable[StoreSpec]) -> list[StoreSpec]:
    rows = list(stores)
    if not rows:
        raise ValueError("at least one store is required")
    if len(rows) > MAX_STORES:
        raise ValueError("store inventory exceeds the recovery bound")
    names, paths, sqlite_count = set(), set(), 0
    for row in rows:
        if not SAFE_NAME.fullmatch(row.name) or row.name in {".", ".."}:
            raise ValueError("store names must be safe single path segments")
        if row.name.casefold() in names:
            raise ValueError("store names must be unique")
        names.add(row.name.casefold())
        if row.family not in ALLOWED_FAMILIES:
            raise ValueError(f"unsupported store family: {row.family}")
        resolved = row.path.resolve()
        if not resolved.is_file():
            raise ValueError(f"store does not exist: {row.path}")
        key = str(resolved).casefold()
        if key in paths:
            raise ValueError("the same physical store cannot appear twice")
        paths.add(key)
        sqlite_count += row.family == "sqlite"
    if sqlite_count > 1:
        raise ValueError("only one authoritative kernel SQLite store is supported")
    return rows


def _audit(specs: list[StoreSpec]) -> dict:
    sqlite_paths = [row.path for row in specs if row.family == "sqlite"]
    result = audit_stores(
        kernel_db=sqlite_paths[0] if sqlite_paths else None,
        venture_ledgers=[row.path for row in specs if row.family == "jsonl"],
        catalogs=[row.path for row in specs if row.family == "json"])
    if not result["valid"]:
        raise ValueError("store consistency audit failed: " +
                         "; ".join(result["errors"]))
    return result


def _snapshot(row: StoreSpec, destination: Path) -> None:
    if row.family == "sqlite":
        source = sqlite3.connect(f"file:{row.path.resolve()}?mode=ro", uri=True)
        target = sqlite3.connect(destination)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        return
    before = _sha(row.path)
    shutil.copyfile(row.path, destination)
    after = _sha(row.path)
    if before != after:
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"store changed while being snapshotted: {row.path}")


def _encrypt(source: Path, output: Path, passphrase: str) -> dict:
    salt, nonce = os.urandom(16), os.urandom(12)
    header = {
        "cipher": "AES-256-GCM", "kdf": "PBKDF2-HMAC-SHA256",
        "iterations": KDF_ITERATIONS, "salt": salt.hex(), "nonce": nonce.hex(),
    }
    header_bytes = json.dumps(
        header, sort_keys=True, separators=(",", ":")).encode("utf-8")
    key = _derive(passphrase, salt, KDF_ITERATIONS)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header_bytes)
    with source.open("rb") as src, output.open("xb") as dst:
        dst.write(PREFIX.pack(MAGIC, len(header_bytes)))
        dst.write(header_bytes)
        for block in iter(lambda: src.read(CHUNK), b""):
            dst.write(encryptor.update(block))
        dst.write(encryptor.finalize())
        dst.write(encryptor.tag)
        dst.flush()
        os.fsync(dst.fileno())
    fsync_dir(str(output.parent))
    return {"cipher": header["cipher"], "kdf": header["kdf"],
            "iterations": KDF_ITERATIONS}


def _decrypt(source: Path, output: Path, passphrase: str) -> None:
    total = source.stat().st_size
    with source.open("rb") as src:
        prefix = src.read(PREFIX.size)
        if len(prefix) != PREFIX.size:
            raise ValueError("backup header is truncated")
        magic, header_len = PREFIX.unpack(prefix)
        if magic != MAGIC or not 1 <= header_len <= 4096:
            raise ValueError("backup format is unsupported")
        header_bytes = src.read(header_len)
        try:
            header = json.loads(header_bytes)
            if header["cipher"] != "AES-256-GCM" or \
                    header["kdf"] != "PBKDF2-HMAC-SHA256":
                raise ValueError("backup cryptographic contract is unsupported")
            iterations = int(header["iterations"])
            if not KDF_ITERATIONS <= iterations <= MAX_KDF_ITERATIONS:
                raise ValueError("backup KDF work factor is outside policy")
            salt = bytes.fromhex(header["salt"])
            nonce = bytes.fromhex(header["nonce"])
            if len(salt) != 16 or len(nonce) != 12:
                raise ValueError("backup salt or nonce length is invalid")
        except (KeyError, TypeError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError("backup cryptographic header is invalid") from exc
        cipher_len = total - PREFIX.size - header_len - 16
        if cipher_len < 0:
            raise ValueError("backup ciphertext is truncated")
        src.seek(total - 16)
        tag = src.read(16)
        src.seek(PREFIX.size + header_len)
        key = _derive(passphrase, salt, iterations)
        decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
        decryptor.authenticate_additional_data(header_bytes)
        remaining = cipher_len
        try:
            with output.open("xb") as dst:
                while remaining:
                    block = src.read(min(CHUNK, remaining))
                    if not block:
                        raise ValueError("backup ciphertext is truncated")
                    remaining -= len(block)
                    dst.write(decryptor.update(block))
                dst.write(decryptor.finalize())
                dst.flush()
                os.fsync(dst.fileno())
            fsync_dir(str(output.parent))
        except InvalidTag as exc:
            output.unlink(missing_ok=True)
            raise ValueError("backup authentication failed") from exc


def create_encrypted_backup(
        output: str | Path, stores: Iterable[StoreSpec], passphrase: str,
        *, rpo_objective_seconds: float, now=None) -> dict:
    """Create a new authenticated backup; existing output is never replaced."""
    output = Path(output)
    if output.exists():
        raise FileExistsError(f"backup already exists: {output}")
    if rpo_objective_seconds < 0:
        raise ValueError("RPO objective must be non-negative")
    specs = _validate_specs(stores)
    source_audit = _audit(specs)
    output.parent.mkdir(parents=True, exist_ok=True)
    started_dt = now() if now else _utc_now()
    started = time.perf_counter()
    partial = output.with_name(output.name + ".partial")
    if partial.exists():
        raise FileExistsError(f"partial backup already exists: {partial}")
    with tempfile.TemporaryDirectory(prefix="aean-backup-",
                                     dir=output.parent) as temp_name:
        temp = Path(temp_name)
        snapshot_dir = temp / "stores"
        snapshot_dir.mkdir()
        snapshot_specs, entries = [], []
        for row in specs:
            target = snapshot_dir / row.name
            _snapshot(row, target)
            snapshot_specs.append(StoreSpec(row.name, row.family, target))
            stat = row.path.stat()
            entries.append({
                "name": row.name, "family": row.family,
                "archive_path": f"stores/{row.name}", "sha256": _sha(target),
                "size": target.stat().st_size, "source_mtime_ns": stat.st_mtime_ns,
            })
        snapshot_audit = _audit(snapshot_specs)
        observed_rpo = time.perf_counter() - started
        manifest = {
            "protocol_id": PROTOCOL, "created_at": _iso(started_dt),
            "stores": entries,
            "rpo": {
                "objective_seconds": rpo_objective_seconds,
                "observed_snapshot_window_seconds": observed_rpo,
                "met": observed_rpo <= rpo_objective_seconds,
                "scope": "local capture-window proxy, not backup schedule data-loss proof",
            },
            "cross_store_atomic_snapshot": False, "production_qualified": False,
        }
        archive = temp / "payload.zip"
        with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr("manifest.json", json.dumps(
                manifest, sort_keys=True, separators=(",", ":")))
            for entry in entries:
                bundle.write(snapshot_dir / entry["name"], entry["archive_path"])
        try:
            crypto = _encrypt(archive, partial, passphrase)
            os.replace(partial, output)
        finally:
            partial.unlink(missing_ok=True)
    return {
        "protocol_id": PROTOCOL, "backup": str(output),
        "backup_sha256": _sha(output), "created_at": manifest["created_at"],
        "stores": entries, "source_audit_valid": source_audit["valid"],
        "snapshot_audit_valid": snapshot_audit["valid"], "rpo": manifest["rpo"],
        "encryption": crypto, "external_copy_created": False,
        "production_qualified": False,
    }


def _safe_manifest(bundle: zipfile.ZipFile) -> dict:
    names = bundle.namelist()
    if names.count("manifest.json") != 1:
        raise ValueError("backup must contain exactly one manifest")
    try:
        manifest = json.loads(bundle.read("manifest.json"))
    except (KeyError, json.JSONDecodeError) as exc:
        raise ValueError("backup manifest is unreadable") from exc
    if manifest.get("protocol_id") != PROTOCOL:
        raise ValueError("backup protocol is unsupported")
    stores = manifest.get("stores")
    if not isinstance(stores, list) or not stores or len(stores) > MAX_STORES:
        raise ValueError("backup store inventory is empty")
    expected, seen_names, total_size = {"manifest.json"}, set(), 0
    for row in stores:
        name = row.get("name")
        archive_path = row.get("archive_path")
        folded = name.casefold() if isinstance(name, str) else None
        if not isinstance(name, str) or not SAFE_NAME.fullmatch(name) or \
                name in {".", ".."} or folded in seen_names:
            raise ValueError("backup store names are invalid")
        seen_names.add(folded)
        if archive_path != f"stores/{name}" or Path(archive_path).is_absolute() \
                or ".." in Path(archive_path).parts:
            raise ValueError("backup contains an unsafe archive path")
        if row.get("family") not in ALLOWED_FAMILIES:
            raise ValueError("backup contains an unsupported store family")
        size = row.get("size")
        if not isinstance(size, int) or size < 0:
            raise ValueError("backup contains an invalid store size")
        total_size += size
        if total_size > MAX_RESTORE_BYTES:
            raise ValueError("backup exceeds the recovery size bound")
        info = bundle.getinfo(archive_path)
        if info.is_dir() or info.file_size != size:
            raise ValueError("backup member size does not match its inventory")
        expected.add(archive_path)
    if set(names) != expected or len(names) != len(expected):
        raise ValueError("backup archive does not match its inventory")
    return manifest


def _copy_exact(source, destination, expected: int) -> None:
    remaining = expected
    while remaining:
        block = source.read(min(CHUNK, remaining))
        if not block:
            raise ValueError("backup member is truncated")
        destination.write(block)
        remaining -= len(block)
    if source.read(1):
        raise ValueError("backup member exceeds its declared size")


def restore_encrypted_backup(
        backup: str | Path, target: str | Path, passphrase: str,
        *, rto_objective_seconds: float, now=None) -> dict:
    """Restore into a new directory and publish only after full verification."""
    backup, target = Path(backup), Path(target)
    if not backup.is_file():
        raise FileNotFoundError(backup)
    if target.exists():
        raise FileExistsError("restore target must not already exist")
    if rto_objective_seconds < 0:
        raise ValueError("RTO objective must be non-negative")
    target.parent.mkdir(parents=True, exist_ok=True)
    started_dt = now() if now else _utc_now()
    started = time.perf_counter()
    staging = Path(tempfile.mkdtemp(prefix="aean-restore-", dir=target.parent))
    decrypted = staging / "payload.zip"
    published = False
    try:
        _decrypt(backup, decrypted, passphrase)
        restored_specs = []
        with zipfile.ZipFile(decrypted, "r") as bundle:
            manifest = _safe_manifest(bundle)
            store_dir = staging / "stores"
            store_dir.mkdir()
            for row in manifest["stores"]:
                destination = store_dir / row["name"]
                with bundle.open(row["archive_path"]) as src, \
                        destination.open("xb") as dst:
                    _copy_exact(src, dst, row["size"])
                    dst.flush()
                    os.fsync(dst.fileno())
                fsync_dir(str(store_dir))
                if destination.stat().st_size != row["size"] or \
                        _sha(destination) != row["sha256"]:
                    raise ValueError(f"restored store failed integrity: {row['name']}")
                restored_specs.append(StoreSpec(
                    row["name"], row["family"], destination))
        decrypted.unlink()
        restored_audit = _audit(restored_specs)
        elapsed = time.perf_counter() - started
        created = datetime.fromisoformat(
            manifest["created_at"].replace("Z", "+00:00"))
        receipt = {
            "protocol_id": PROTOCOL, "backup_sha256": _sha(backup),
            "restored_at": _iso(started_dt),
            "stores": [{"name": row.name, "family": row.family,
                        "path": f"stores/{row.name}"} for row in restored_specs],
            "integrity_verified": True,
            "store_consistency_valid": restored_audit["valid"],
            "rto": {"objective_seconds": rto_objective_seconds,
                    "observed_seconds": elapsed,
                    "met": elapsed <= rto_objective_seconds},
            "backup_age_seconds_at_restore": max(
                0.0, (started_dt - created).total_seconds()),
            "isolated_restore": True, "production_qualified": False,
        }
        (staging / "recovery-receipt.json").write_text(
            json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(staging, target)
        published = True
        return receipt
    except (InvalidTag, zipfile.BadZipFile) as exc:
        raise ValueError("backup authentication or archive validation failed") from exc
    finally:
        if not published:
            shutil.rmtree(staging, ignore_errors=True)


def sqlite_migration_rollback_drill(database: str | Path) -> dict:
    """Prove transaction rollback restores the logical SQLite schema."""
    database = Path(database)
    if not database.is_file():
        raise FileNotFoundError(database)
    connection = sqlite3.connect(database)
    try:
        def schema_hash() -> str:
            rows = connection.execute(
                "SELECT type,name,tbl_name,coalesce(sql,'') FROM sqlite_master "
                "ORDER BY type,name,tbl_name").fetchall()
            return hashlib.sha256(json.dumps(
                rows, separators=(",", ":")).encode("utf-8")).hexdigest()

        before = schema_hash()
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "CREATE TABLE __aean_migration_probe (id INTEGER PRIMARY KEY)")
        applied = connection.execute(
            "SELECT count(*) FROM sqlite_master WHERE name="
            "'__aean_migration_probe'").fetchone()[0] == 1
        connection.rollback()
        after = schema_hash()
        absent = connection.execute(
            "SELECT count(*) FROM sqlite_master WHERE name="
            "'__aean_migration_probe'").fetchone()[0] == 0
        return {
            "protocol_id": PROTOCOL,
            "migration_applied_inside_transaction": applied,
            "rollback_removed_probe": absent, "schema_hash_before": before,
            "schema_hash_after": after,
            "logical_schema_restored": applied and absent and before == after,
            "actual_application_migration_tested": False,
            "production_qualified": False,
        }
    finally:
        connection.close()
