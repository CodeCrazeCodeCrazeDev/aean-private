"""hypothesis-bridge-v1 — canonical read-only projection over the two
hypothesis stores (CG-03 next_change, docs/38).

HypothesisEngine owns ``hypotheses2`` (phenomenon-scoped, posterior,
status lifecycle); ResearchEngine owns ``hypotheses`` (contract-scoped
statement board with attacks/claim_links). ``ResearchSystem.propose``
writes BOTH and records the pairing in ``research_component_links``
(kind='hypothesis', ref_id=<hypotheses2.id>,
detail={"research_hypothesis": <hypotheses.id>}).

This bridge joins on that existing link — it does NOT synchronize
truth fields and does NOT write. Each side's status is projected
verbatim into its own vocabulary; a coarse ``lifecycle`` bucket is
derived per side. Rows present on only one side are reported under
``unpaired`` — never force-joined, never dropped.

Read-only: all reads go through a SQLite ``mode=ro`` URI. Missing
tables yield empty projections, not errors.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Mapping

BRIDGE = "hypothesis-bridge-v1"

# hypotheses2.status -> lifecycle bucket (ops/hypotheses.py)
ENGINE_LIFECYCLE = {
    "discovered": "open",
    "untested": "open",
    "steelmanned": "open",
    "supported": "supported",
    "contested": "contested",
    "refuted": "refuted",
    "deprecated": "closed",
    "superseded": "closed",
}

# research board has NO status column; lifecycle is derived from
# attacks/decisions and labeled as derived, not stored truth.
BOARD_OPEN = "open"
BOARD_DERIVED_CONTESTED = "contested_derivation"


def _lc_engine(raw: str | None) -> tuple[str, bool]:
    if raw is None:
        return "unmapped", False
    bucket = ENGINE_LIFECYCLE.get(raw)
    return (bucket, True) if bucket else ("unmapped", False)


def _lc_board(attacks: int, decisions: int) -> str:
    """Derived board lifecycle — explicitly a derivation, since the
    hypotheses table stores no status."""
    if attacks > 0:
        return BOARD_DERIVED_CONTESTED
    if decisions > 0:
        return "decided_derivation"
    return BOARD_OPEN


def project_hypothesis_bridge(db_path) -> dict:
    """Read-only canonical projection. Returns protocol doc with
    canonical_hypotheses[], unpaired{engine,board}, summary."""
    path = Path(db_path)
    if not path.exists():
        return _doc([], {"engine": [], "board": []}, "db_missing")
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        engine = _read_engine(con, tables)
        board = _read_board(con, tables)
        links = _read_links(con, tables)
        return _join(engine, board, links,
                     "ok" if tables & {"hypotheses2", "hypotheses"}
                     else "tables_missing")
    finally:
        con.close()


def _read_engine(con, tables) -> dict[int, dict]:
    if "hypotheses2" not in tables:
        return {}
    out = {}
    for r in con.execute(
            "SELECT id, phenomenon_id, contract_id, claim, mechanism,"
            " hclass, prior, posterior, status, parent_id, created_at"
            " FROM hypotheses2"):
        d = dict(r)
        lc, mapped = _lc_engine(d.get("status"))
        d["lifecycle"] = lc
        d["lifecycle_mapped"] = mapped
        out[d["id"]] = d
    return out


def _read_board(con, tables) -> dict[int, dict]:
    if "hypotheses" not in tables:
        return {}
    attacks = {}
    if "attacks" in tables:
        for r in con.execute(
                "SELECT hypothesis_id, COUNT(*) n,"
                " SUM(CASE WHEN status='unresolved' THEN 1 ELSE 0 END)"
                " unres FROM attacks GROUP BY hypothesis_id"):
            attacks[r["hypothesis_id"]] = (r["n"], r["unres"] or 0)
    decisions = {}
    if "research_decisions" in tables:
        for r in con.execute(
                "SELECT hypothesis_id, COUNT(*) n FROM"
                " research_decisions WHERE hypothesis_id IS NOT NULL"
                " GROUP BY hypothesis_id"):
            decisions[r["hypothesis_id"]] = r["n"]
    out = {}
    for r in con.execute(
            "SELECT id, contract_id, statement, created_at"
            " FROM hypotheses"):
        d = dict(r)
        n_att, _unres = attacks.get(d["id"], (0, 0))
        d["attack_count"] = n_att
        d["decision_count"] = decisions.get(d["id"], 0)
        d["lifecycle"] = _lc_board(n_att, d["decision_count"])
        out[d["id"]] = d
    return out


def _read_links(con, tables) -> dict[int, int]:
    """research_component_links kind='hypothesis': ref_id is the
    hypotheses2 id; detail JSON carries research_hypothesis=<board id>."""
    if "research_component_links" not in tables:
        return {}
    pairs = {}
    for r in con.execute(
            "SELECT ref_id, detail FROM research_component_links"
            " WHERE kind='hypothesis'"):
        try:
            detail = json.loads(r["detail"] or "{}")
        except (TypeError, ValueError):
            continue
        rid = detail.get("research_hypothesis")
        if isinstance(rid, int):
            pairs[r["ref_id"]] = rid
    return pairs


def _join(engine: dict, board: dict, links: dict,
          status: str) -> dict:
    canonical, unpaired_engine, unpaired_board = [], [], []
    paired_engine, paired_board = set(), set()
    for hid, rid in sorted(links.items()):
        e, b = engine.get(hid), board.get(rid)
        if e is None or b is None:
            # dangling link — report both sides, never fabricate
            if e is not None:
                unpaired_engine.append(_unpaired("engine", e))
            if b is not None:
                unpaired_board.append(_unpaired("board", b))
            continue
        paired_engine.add(hid)
        paired_board.add(rid)
        canonical.append({
            "canonical_id": f"hyp:{hid}+research:{rid}",
            "paired": True,
            "claim": e["claim"],
            "board_statement": b["statement"],
            "contract_id": e.get("contract_id") or b.get("contract_id"),
            "phenomenon_id": e.get("phenomenon_id"),
            "engine": {
                "id": hid, "status": e.get("status"),
                "lifecycle": e["lifecycle"],
                "lifecycle_mapped": e["lifecycle_mapped"],
                "posterior": e.get("posterior"),
                "hclass": e.get("hclass"),
                "created_at": e.get("created_at"),
            },
            "board": {
                "id": rid,
                "lifecycle": b["lifecycle"],
                "lifecycle_basis": "derived_from_attacks_decisions",
                "attack_count": b["attack_count"],
                "decision_count": b["decision_count"],
                "created_at": b.get("created_at"),
            },
        })
    for hid, e in engine.items():
        if hid not in paired_engine:
            unpaired_engine.append(_unpaired("engine", e))
    for rid, b in board.items():
        if rid not in paired_board:
            unpaired_board.append(_unpaired("board", b))
    return _doc(canonical,
                {"engine": unpaired_engine, "board": unpaired_board},
                status)


def _unpaired(side: str, row: dict) -> dict:
    return {"side": side,
            "id": row["id"],
            "claim_or_statement": row.get("claim")
            or row.get("statement"),
            "status": row.get("status"),
            "lifecycle": row.get("lifecycle"),
            "lifecycle_mapped": row.get("lifecycle_mapped", True),
            "contract_id": row.get("contract_id"),
            "created_at": row.get("created_at")}


def _doc(canonical: list[dict], unpaired: dict,
         status: str) -> dict:
    return {
        "bridge": BRIDGE,
        "mutates": False,
        "authorizes": False,
        "synchronizes_truth": False,
        "status": status,
        "canonical_hypotheses": canonical,
        "unpaired": unpaired,
        "summary": {
            "paired": len(canonical),
            "unpaired_engine": len(unpaired["engine"]),
            "unpaired_board": len(unpaired["board"]),
        },
    }


def to_jsonable(doc: Mapping[str, Any]) -> str:
    return json.dumps(doc, sort_keys=True, indent=1, default=str)
