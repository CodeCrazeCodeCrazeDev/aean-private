"""self-coverage-v1 — enterprise self-model coverage from
authoritative registries (CG-05 next_change).

CG-05: "Self-model coverage does not include complete legal
authority, staff capacity, commitments and production dependencies
-> derive these from authoritative registries; leave absent values
unknown."

This module derives the four coverage dimensions from the stores
that actually own them — never from prose, never fabricated:

  legal_authority        <- kernel `permissions` (action_class ->
                            autonomy level per venture), `entity_record`
                            (controls), approved `commitments`
  staff_capacity         <- kernel `agents` (registered staff) +
                            `tasks` (status/assignee workload)
  commitments            <- controls `commitments` table
  production_dependencies<- connector + package JSON catalogs
                            (listed/credentialed = what the venture
                            runs on / must deliver)

Absent tables, absent catalogs, empty result sets -> the dimension
reports ``coverage:"unknown"`` with the reason. Nothing is
estimated, defaulted, or inferred.

Read-only: sqlite opened ``mode=ro``; JSON catalogs parsed, never
written. ``mutates:false``, ``authorizes:false`` — coverage is
evidence ABOUT the self-model, not a permission.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Mapping

PROTOCOL = "self-coverage-v1"

COVERAGE_DIMS = ("legal_authority", "staff_capacity", "commitments",
                 "production_dependencies")

_TASK_OPEN = ("queued", "running", "awaiting_approval", "blocked")


def _ro_connect(db_path) -> sqlite3.Connection | None:
    p = Path(db_path)
    if not p.exists():
        return None
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _tables(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}


def _rows(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def _catalog_items(path) -> list[dict]:
    """Minimal ops-catalog reader: {contract, <collection>: {id: ent}}.
    Returns entity dicts carrying their collection key; absent file
    -> []."""
    p = Path(path) if path else None
    if p is None or not p.exists():
        return []
    doc = json.loads(p.read_text(encoding="utf-8"))
    out = []
    for key, coll in doc.items():
        if key in ("contract", "idempotency") or not isinstance(coll, dict):
            continue
        for eid, ent in coll.items():
            if isinstance(ent, dict):
                e = dict(ent)
                e["_id"] = eid
                e["_collection"] = key
                out.append(e)
    return out


def _dim(status: str, source: str, **fields) -> dict:
    d = {"coverage": status, "source": source}
    d.update(fields)
    return d


def _unknown(source: str, reason: str) -> dict:
    return {"coverage": "unknown", "source": source, "reason": reason}


def legal_authority(con, tables, venture_id) -> dict:
    src = "kernel.permissions + controls.entity_record/commitments"
    if "permissions" not in tables and "entity_record" not in tables:
        return _unknown(src, "no authority registry tables present")
    perms = entity = []
    if "permissions" in tables:
        q = "SELECT venture_id,action_class,level,granted_by,granted_at FROM permissions"
        args: tuple = ()
        if venture_id is not None:
            q += " WHERE venture_id=?"; args = (venture_id,)
        perms = _rows(con, q, args)
    if "entity_record" in tables:
        entity = _rows(con, "SELECT * FROM entity_record")
    approved_commitments = None
    if "commitments" in tables:
        approved_commitments = _rows(
            con, "SELECT COUNT(*) n FROM commitments WHERE approved=1")[0]["n"]
    if not perms and not entity:
        return _unknown(src, "authority registries present but empty")
    return _dim(
        "measured" if perms or entity else "unknown", src,
        action_class_levels={
            f"v{p['venture_id']}:{p['action_class']}": p["level"]
            for p in perms},
        permission_count=len(perms),
        entities=entity,
        approved_commitments=approved_commitments)


def staff_capacity(con, tables, venture_id) -> dict:
    src = "kernel.agents + kernel.tasks"
    if "agents" not in tables and "tasks" not in tables:
        return _unknown(src, "no staffing registry tables present")
    agents = _rows(con, "SELECT * FROM agents") if "agents" in tables else []
    tasks = []
    if "tasks" in tables:
        q = ("SELECT status, assignee, COUNT(*) n FROM tasks"
             + (" WHERE venture_id=?" if venture_id is not None else "")
             + " GROUP BY status, assignee")
        tasks = _rows(con, q, (venture_id,) if venture_id is not None else ())
    open_tasks = [t for t in tasks
                  if t["status"] in _TASK_OPEN]
    if not agents and not tasks:
        return _unknown(src, "staffing registries present but empty")
    return _dim(
        "measured", src,
        registered_agents=len(agents),
        agent_roles=sorted({a["role"] for a in agents}),
        task_cells=tasks,
        open_task_cells=len(open_tasks),
        unstaffed_open=sum(t["n"] for t in open_tasks
                           if not t["assignee"]))


def commitments(con, tables) -> dict:
    src = "controls.commitments"
    if "commitments" not in tables:
        return _unknown(src, "commitments table absent")
    rows = _rows(con, "SELECT id,kind,counterparty,description,"
                      "reviewed_by,approved,created_at FROM commitments")
    if not rows:
        return _dim("measured", src, commitments=[],
                    note="registry present, zero recorded commitments")
    return _dim(
        "measured", src, commitments=rows,
        approved=sum(1 for r in rows if r["approved"]),
        pending=sum(1 for r in rows if not r["approved"]))


def production_dependencies(connectors_path, packages_path) -> dict:
    src = "connectors + package registries (JSON catalogs)"
    deps = []
    for label, path in (("connector", connectors_path),
                        ("package", packages_path)):
        for ent in _catalog_items(path):
            state = ent.get("state") or ent.get("status")
            deps.append({
                "kind": label, "id": ent.get("_id"),
                "state": state,
                "live": state in ("listed", "credentialed",
                                  "sandbox_passed")})
    live = [d for d in deps if d["live"]]
    if not deps:
        return _unknown(
            src, "no connector/package catalogs bound or non-empty")
    return _dim(
        "measured" if live else "partial", src,
        dependencies=deps, live_count=len(live),
        total_count=len(deps),
        note=("live = listed/credentialed/sandbox_passed; "
              "draft/paused states are declared but not running"))


def coverage_report(kernel_db, *, venture_id=None,
                    connectors_path=None, packages_path=None) -> dict:
    con = _ro_connect(kernel_db)
    if con is None:
        dims = {k: _unknown("kernel db", "kernel db absent")
                for k in COVERAGE_DIMS}
        dims["production_dependencies"] = production_dependencies(
            connectors_path, packages_path)
        return {"protocol": PROTOCOL, "mutates": False,
                "authorizes": False, "venture_id": venture_id,
                "kernel_db": str(kernel_db),
                "dimensions": dims,
                "coverage": "unknown — kernel db absent"}
    try:
        tables = _tables(con)
        dims = {
            "legal_authority": legal_authority(con, tables, venture_id),
            "staff_capacity": staff_capacity(con, tables, venture_id),
            "commitments": commitments(con, tables),
            "production_dependencies": production_dependencies(
                connectors_path, packages_path),
        }
    finally:
        con.close()
    known = sum(1 for d in dims.values()
                if d["coverage"] == "measured")
    return {
        "protocol": PROTOCOL, "mutates": False, "authorizes": False,
        "venture_id": venture_id, "kernel_db": str(kernel_db),
        "dimensions": dims,
        "coverage": (f"{known}/{len(COVERAGE_DIMS)} dimensions "
                     "registry-derived"),
        "boundary": ("coverage describes registry contents only; "
                     "absent values are unknown, never estimated"),
    }


def to_jsonable(doc: Mapping[str, Any]) -> str:
    return json.dumps(doc, sort_keys=True, indent=1, default=str)
