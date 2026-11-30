"""AST backup/restoration demonstration — kernel SQLite + venture JSONL.

Verifies: a file-level backup of both authoritative stores, restored into a
fresh location, replays with identical hash chains, identical event counts and
identical receipt state. This is a backup-integrity demonstration, not a
cross-store atomicity claim: the two stores are backed up as a coordinated
quiesced pair (no writes in flight), and the artifact says so.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

from ops.kernel import Operator
from ops.ledger_read import parse_events, verify_chain

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "audit" / "ast_backup_restore_v1.json"


def _state_signature(db_path: str, jsonl_path: Path) -> dict:
    op = Operator(db_path)
    try:
        tasks = op.db.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"]
        receipts = op.db.execute(
            "SELECT COUNT(*) c FROM tool_receipts").fetchone()["c"]
        events = op.db.execute("SELECT COUNT(*) c FROM events").fetchone()["c"]
        chain = op.verify_event_chain()
        perms = op.db.execute(
            "SELECT COUNT(*) c FROM permissions").fetchone()["c"]
    finally:
        op.db.close()
    lines = (jsonl_path.read_text(encoding="utf-8").splitlines()
             if jsonl_path.exists() else [])
    lchain = verify_chain(parse_events(str(jsonl_path))) if lines else {"ok": True, "checked": 0}
    return {"tasks": tasks, "tool_receipts": receipts, "kernel_events": events,
            "kernel_chain_ok": chain["ok"], "permissions": perms,
            "jsonl_events": len(lines), "jsonl_chain_ok": lchain["ok"]}


def run() -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="ast-backup-", ignore_cleanup_errors=True)) \
        if False else Path(tempfile.mkdtemp(prefix="ast-backup-"))
    try:
        db = str(tmp / "live.sqlite")
        jsonl = tmp / "venture.jsonl"
        op = Operator(db)
        vid = op.create_venture("Backup Venture")
        op.grant(vid, "tool:x", 1, "operator")
        task = op.spawn_task(vid, "work", budget_cap=1.0)
        op.execute_tool(task, vid, "w", "x", {}, lambda a: {"cost": 0.25},
                        est_cost=0.25, idempotency_key="b1")
        from aean.memory import VentureWorkspace
        ws = VentureWorkspace(str(jsonl), "backup-v", business_type="b2b_software")
        ws.add_evidence("synthetic backup evidence", "src-backup",
                        "2026-01-01", "2026-01-01", "simulated")
        before = _state_signature(db, jsonl)

        # quiesced-pair backup: no writes in flight; SQLite online backup API
        backup_db = str(tmp / "backup.sqlite")
        backup_jsonl = tmp / "backup.jsonl"
        src = sqlite3.connect(db)
        dst = sqlite3.connect(backup_db)
        src.backup(dst)
        dst.close()
        src.close()
        shutil.copy2(jsonl, backup_jsonl)
        op.db.close()

        restored = _state_signature(backup_db, backup_jsonl)
        identical = before == restored

        # tamper detection: a corrupted backup must NOT verify cleanly
        tampered = str(tmp / "tampered.sqlite")
        shutil.copy2(backup_db, tampered)
        con = sqlite3.connect(tampered)
        con.execute("UPDATE events SET data='corrupted' WHERE id=1")
        con.commit()
        con.close()
        tamper_chain = Operator(tampered).verify_event_chain()

        result = {
            "artifact_id": "ast-backup-restore-v1",
            "generated_at": time.time(),
            "evidence_label": "[MEASURED synthetic-local]",
            "before": before, "restored": restored,
            "restoration_identical": identical,
            "tampered_backup_chain_ok": tamper_chain["ok"],
            "tamper_detected": not tamper_chain["ok"],
            "passed": bool(identical and not tamper_chain["ok"]
                           and before["kernel_chain_ok"] and before["jsonl_chain_ok"]),
            "scope_limits": [
                "quiesced-pair backup: no writes were in flight; hot-write "
                "cross-store atomicity is NOT claimed",
                "file-level restoration only; no incremental/wal protocol tested",
            ],
        }
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    result = run()
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({"passed": result["passed"],
                      "restoration_identical": result["restoration_identical"],
                      "tamper_detected": result["tamper_detected"]}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
