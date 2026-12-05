"""economic-world-model-v1 — evidence-grounded economic state (upgrade 01).

Represents businesses, customers, software, capital, suppliers, contracts
and constraints, plus their economic dependencies, as an append-only set of
dated assertions inside the Operator kernel database.

Invariants:
- Every non-``missing`` assertion cites a kernel artifact in the SAME
  venture; ``missing`` carries no value. Unknown is never stored as zero.
- Provenance uses ``ops.kernel.PROVENANCE`` verbatim. The default state view
  admits only ``observed`` / ``reported_by_source``; simulated, inferred,
  counterfactual and proxy assertions never silently become the state.
- ``known_at`` may not lie in the future; ``state(as_of)`` only sees
  assertions known at that instant (no look-ahead).
- Rows are append-only (SQLite triggers); a correction is a new assertion.
- Same-instant disagreement between admissible sources is a surfaced
  conflict, never averaged away.
"""
from __future__ import annotations

import json
import math
import time

from .kernel import PROVENANCE

PROTOCOL = "economic-world-model-v1"
ENTITY_KINDS = ("business", "customer", "software", "capital", "supplier",
                "contract", "constraint")
RELATIONS = ("depends_on", "supplies", "pays", "owns", "bound_by",
             "integrates_with", "competes_with")
DEPENDENCY_RELATIONS = ("depends_on", "bound_by", "integrates_with", "pays")
DEFAULT_ADMISSIBLE = ("observed", "reported_by_source")

SCHEMA = """
CREATE TABLE IF NOT EXISTS ewm_entities(
  venture_id INTEGER NOT NULL, entity_id TEXT NOT NULL, kind TEXT NOT NULL,
  created_at REAL NOT NULL, PRIMARY KEY(venture_id, entity_id));
CREATE TABLE IF NOT EXISTS ewm_assertions(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  entity_id TEXT NOT NULL, field TEXT NOT NULL, value_json TEXT,
  provenance TEXT NOT NULL, artifact_id INTEGER, known_at REAL NOT NULL,
  recorded_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS ewm_edges(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, src TEXT NOT NULL,
  relation TEXT NOT NULL, dst TEXT NOT NULL, active INTEGER NOT NULL,
  provenance TEXT NOT NULL, artifact_id INTEGER, known_at REAL NOT NULL,
  recorded_at REAL NOT NULL);
CREATE TRIGGER IF NOT EXISTS ewm_assertions_no_update BEFORE UPDATE ON
  ewm_assertions BEGIN SELECT RAISE(ABORT, 'ewm assertions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS ewm_assertions_no_delete BEFORE DELETE ON
  ewm_assertions BEGIN SELECT RAISE(ABORT, 'ewm assertions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS ewm_edges_no_update BEFORE UPDATE ON
  ewm_edges BEGIN SELECT RAISE(ABORT, 'ewm edges are append-only'); END;
CREATE TRIGGER IF NOT EXISTS ewm_edges_no_delete BEFORE DELETE ON
  ewm_edges BEGIN SELECT RAISE(ABORT, 'ewm edges are append-only'); END;
"""


def _ident(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be nonempty text")
    return value


def _time(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative timestamp")
    if value > time.time() + 1e-6:
        raise ValueError(f"{name} lies in the future")
    return float(value)


class EconomicWorldModel:
    def __init__(self, op, venture_id: int, *,
                 principal_id: str | None = None):
        self.op, self.vid, self.pid = op, venture_id, principal_id
        op.db.executescript(SCHEMA)
        op.db.commit()
        if op.db.execute("SELECT 1 FROM ventures WHERE id=?",
                         (venture_id,)).fetchone() is None:
            raise ValueError(f"unknown venture {venture_id}")

    # ---------- writes ----------
    def add_entity(self, entity_id: str, kind: str) -> None:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "research:write", 1)
        _ident(entity_id, "entity_id")
        if kind not in ENTITY_KINDS:
            raise ValueError(f"kind must be one of {ENTITY_KINDS}")
        row = self._entity(entity_id)
        if row is not None:
            if row["kind"] != kind:
                raise ValueError(f"{entity_id} already exists as {row['kind']}")
            return
        with self.op._tx("ewm_entity_added", "ewm_entity", entity_id, None,
                         venture_id=self.vid, entity_kind=kind):
            self.op.db.execute(
                "INSERT INTO ewm_entities VALUES(?,?,?,?)",
                (self.vid, entity_id, kind, time.time()))

    def _grounding(self, provenance, artifact_id, value_present):
        if provenance not in PROVENANCE:
            raise ValueError(f"provenance must be one of {PROVENANCE}")
        if provenance == "missing":
            if value_present:
                raise ValueError("a missing assertion carries no value")
            return None
        if not value_present:
            raise ValueError("absent value must be asserted as 'missing', "
                             "never stored under another provenance")
        if isinstance(artifact_id, bool) or not isinstance(artifact_id, int):
            raise ValueError("assertion must cite a kernel artifact id")
        row = self.op.db.execute("SELECT venture_id FROM artifacts WHERE id=?",
                                 (artifact_id,)).fetchone()
        if row is None or row["venture_id"] != self.vid:
            raise PermissionError("evidence artifact does not exist in this "
                                  "venture")
        return artifact_id

    def assert_fact(self, entity_id: str, field: str, value, *,
                    provenance: str, known_at: float,
                    artifact_id: int | None = None) -> int:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "research:write", 1)
        if self._entity(entity_id) is None:
            raise KeyError(f"unknown entity {entity_id}")
        _ident(field, "field")
        known_at = _time(known_at, "known_at")
        aid = self._grounding(provenance, artifact_id, value is not None)
        encoded = None if value is None else json.dumps(
            value, sort_keys=True, allow_nan=False)
        with self.op._tx("ewm_fact_asserted", "ewm_entity", entity_id, None,
                         venture_id=self.vid,
                         field=field, provenance=provenance):
            return self.op.db.execute(
                "INSERT INTO ewm_assertions(venture_id,entity_id,field,"
                "value_json,provenance,artifact_id,known_at,recorded_at)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (self.vid, entity_id, field, encoded, provenance, aid,
                 known_at, time.time())).lastrowid

    def link(self, src: str, relation: str, dst: str, *, provenance: str,
             known_at: float, artifact_id: int | None = None,
             active: bool = True) -> int:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "research:write", 1)
        for ent in (src, dst):
            if self._entity(ent) is None:
                raise KeyError(f"unknown entity {ent}")
        if src == dst:
            raise ValueError("self-dependency is not an economic edge")
        if relation not in RELATIONS:
            raise ValueError(f"relation must be one of {RELATIONS}")
        if provenance == "missing":
            raise ValueError("an edge cannot be asserted as missing")
        aid = self._grounding(provenance, artifact_id, True)
        known_at = _time(known_at, "known_at")
        with self.op._tx("ewm_edge_asserted", "ewm_edge", None, None,
                         venture_id=self.vid, src=src, relation=relation,
                         dst=dst, active=bool(active)):
            return self.op.db.execute(
                "INSERT INTO ewm_edges(venture_id,src,relation,dst,active,"
                "provenance,artifact_id,known_at,recorded_at)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                (self.vid, src, relation, dst, int(bool(active)), provenance,
                 aid, known_at, time.time())).lastrowid

    # ---------- reads ----------
    def _entity(self, entity_id):
        return self.op.db.execute(
            "SELECT * FROM ewm_entities WHERE venture_id=? AND entity_id=?",
            (self.vid, entity_id)).fetchone()

    def state(self, as_of: float | None = None, *,
              admissible: tuple = DEFAULT_ADMISSIBLE) -> dict:
        """Latest admissible assertion per (entity, field) known at as_of.
        Fields with only non-admissible assertions report status missing
        and list which provenance classes were withheld."""
        self.op.require_tenant_read(self.vid, self.pid, "research")
        as_of = time.time() if as_of is None else float(as_of)
        bad = set(admissible) - set(PROVENANCE)
        if bad:
            raise ValueError(f"unknown provenance {sorted(bad)}")
        rows = self.op.db.execute(
            "SELECT * FROM ewm_assertions WHERE venture_id=? AND known_at<=?"
            " ORDER BY known_at, id", (self.vid, as_of)).fetchall()
        out: dict = {}
        for e in self.op.db.execute(
                "SELECT entity_id,kind FROM ewm_entities WHERE venture_id=?"
                " ORDER BY entity_id", (self.vid,)):
            out[e["entity_id"]] = {"kind": e["kind"], "fields": {}}
        withheld: dict = {}
        for r in rows:
            fields = out[r["entity_id"]]["fields"]
            if r["provenance"] in admissible or r["provenance"] == "missing":
                fields[r["field"]] = {
                    "status": "missing" if r["provenance"] == "missing"
                    else "known",
                    "value": None if r["value_json"] is None
                    else json.loads(r["value_json"]),
                    "provenance": r["provenance"],
                    "known_at": r["known_at"],
                    "artifact_id": r["artifact_id"],
                    "assertion_id": r["id"]}
            else:
                withheld.setdefault((r["entity_id"], r["field"]), set()).add(
                    r["provenance"])
        for (ent, field), provs in withheld.items():
            fields = out[ent]["fields"]
            if field not in fields:
                fields[field] = {"status": "missing", "value": None,
                                 "provenance": "missing", "known_at": None,
                                 "artifact_id": None, "assertion_id": None}
            fields[field]["withheld_provenance"] = sorted(provs)
        return {"protocol": PROTOCOL, "venture_id": self.vid, "as_of": as_of,
                "admissible": list(admissible), "entities": out,
                "conflicts": self.conflicts(as_of, admissible=admissible)}

    def conflicts(self, as_of: float | None = None, *,
                  admissible: tuple = DEFAULT_ADMISSIBLE) -> list[dict]:
        self.op.require_tenant_read(self.vid, self.pid, "research")
        as_of = time.time() if as_of is None else float(as_of)
        rows = self.op.db.execute(
            "SELECT * FROM ewm_assertions WHERE venture_id=? AND known_at<=?"
            " ORDER BY id", (self.vid, as_of)).fetchall()
        latest: dict = {}
        for r in rows:
            if r["provenance"] not in admissible:
                continue
            key = (r["entity_id"], r["field"])
            cur = latest.get(key)
            if cur is None or r["known_at"] > cur[0]:
                latest[key] = (r["known_at"], [r])
            elif r["known_at"] == cur[0]:
                cur[1].append(r)
        found = []
        for (ent, field), (t, group) in sorted(latest.items()):
            values = {g["value_json"] for g in group}
            if len(values) > 1:
                found.append({"entity_id": ent, "field": field,
                              "known_at": t,
                              "assertion_ids": [g["id"] for g in group]})
        return found

    def edges(self, as_of: float | None = None, *,
              admissible: tuple = DEFAULT_ADMISSIBLE) -> list[dict]:
        self.op.require_tenant_read(self.vid, self.pid, "research")
        as_of = time.time() if as_of is None else float(as_of)
        current: dict = {}
        for r in self.op.db.execute(
                "SELECT * FROM ewm_edges WHERE venture_id=? AND known_at<=?"
                " ORDER BY known_at, id", (self.vid, as_of)):
            if r["provenance"] in admissible:
                current[(r["src"], r["relation"], r["dst"])] = dict(r)
        return [e for e in current.values() if e["active"]]

    def exposure(self, entity_id: str, as_of: float | None = None, *,
                 admissible: tuple = DEFAULT_ADMISSIBLE) -> dict:
        """Entities that transitively depend on ``entity_id`` — what is at
        risk if it fails. Only admissible, active dependency edges count."""
        self.op.require_tenant_read(self.vid, self.pid, "research")
        if self._entity(entity_id) is None:
            raise KeyError(f"unknown entity {entity_id}")
        rev: dict = {}
        for e in self.edges(as_of, admissible=admissible):
            if e["relation"] in DEPENDENCY_RELATIONS:
                rev.setdefault(e["dst"], set()).add(e["src"])
        seen, frontier = set(), [entity_id]
        while frontier:
            for dep in rev.get(frontier.pop(), ()):
                if dep not in seen and dep != entity_id:
                    seen.add(dep)
                    frontier.append(dep)
        return {"entity_id": entity_id, "dependents": sorted(seen)}
