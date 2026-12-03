"""store-adapters-v1 — one contract surface over the three business-
state backends, WITHOUT merging them (CG-01 next_change).

CG-01: "SQLite, JSON and JSONL business state lack one atomic
ownership and dependency boundary -> introduce adapters into the
kernel-scoped evidence and outcome contracts; do not bulk-merge
stores."

Three backends, two contracts (from audit/cognitive_architecture_
v1.json interface_contracts):

  evidence-record-v1 : claim, subject, source, event_time,
                       retrieval_time, units, ownership, provenance,
                       verification_status, uncertainty,
                       expiry, dependent_conclusions
  outcome-record-v1  : experiment_ref, observed_at, known_at,
                       metric, value, units, source_ref,
                       verification_status, delayed_harm,
                       correction_ref, reopen_status

Adapters (all read-only):
  adapt_kernel(db)      — sqlite kernel: reports+artifacts ->
                          evidence; verifications -> outcome
  adapt_jsonl(path)     — venture ledger: evidence events ->
                          evidence; result events -> outcome;
                          hash chain verified before trusting
  adapt_catalog(path)   — JSON registry catalogs: entities ->
                          evidence as registry_assertion claims;
                          catalogs hold no outcomes -> []

THE BOUNDARY: every emitted record carries ``ownership`` naming the
store that owns it (``sqlite:kernel``, ``jsonl:<path>``,
``json:<path>``) plus ``store`` provenance. Records are NEVER
copied between stores, never rewritten, never merged — the union
view is read-side only. Unknown fields stay ``"unknown"``/None —
unknown is distinct from zero per evidence-record-v1.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Mapping

from aean.memory import VentureWorkspace

PROTOCOL = "store-adapters-v1"

EVIDENCE_FIELDS = ("claim", "subject", "source", "event_time",
                   "retrieval_time", "units", "ownership",
                   "provenance", "verification_status", "uncertainty",
                   "expiry", "dependent_conclusions")
OUTCOME_FIELDS = ("experiment_ref", "observed_at", "known_at",
                  "metric", "value", "units", "source_ref",
                  "verification_status", "delayed_harm",
                  "correction_ref", "reopen_status")

UNKNOWN = "unknown"


def _sha(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, default=str,
                   ensure_ascii=False).encode("utf-8")).hexdigest()


def _ro(db_path) -> sqlite3.Connection | None:
    p = Path(db_path)
    if not p.exists():
        return None
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _ev(claim, subject, source, event_time, retrieval_time, units,
        ownership, provenance, verification_status, uncertainty,
        dependent_conclusions) -> dict:
    return {
        "claim": claim, "subject": subject, "source": source,
        "event_time": event_time, "retrieval_time": retrieval_time,
        "units": units, "ownership": ownership,
        "provenance": provenance,
        "verification_status": verification_status,
        "uncertainty": uncertainty, "expiry": UNKNOWN,
        "dependent_conclusions": dependent_conclusions,
        "record_kind": "evidence",
    }


def _oc(experiment_ref, observed_at, known_at, metric, value, units,
        source_ref, verification_status, ownership) -> dict:
    return {
        "experiment_ref": experiment_ref, "observed_at": observed_at,
        "known_at": known_at, "metric": metric, "value": value,
        "units": units, "source_ref": source_ref,
        "ownership": ownership,
        "verification_status": verification_status,
        "delayed_harm": UNKNOWN, "correction_ref": UNKNOWN,
        "reopen_status": UNKNOWN, "record_kind": "outcome",
    }


# ---------------------------------------------------------------- sqlite

def adapt_kernel(db_path, venture_id: int | None = None) -> dict:
    """Kernel sqlite -> evidence-record-v1 (reports as claims,
    artifacts as their provenance anchors) + outcome-record-v1
    (verifications as realized verification outcomes)."""
    ownership = "sqlite:kernel"
    con = _ro(db_path)
    if con is None:
        return {"evidence": [], "outcomes": [], "ownership": ownership,
                "note": "kernel db absent"}
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        evidence, outcomes = [], []
        vq = "" if venture_id is None else " WHERE venture_id=?"
        vargs = () if venture_id is None else (venture_id,)
        ver_by_report = {}
        if "verifications" in tables:
            for v in con.execute(
                    "SELECT report_id,verifier_id,outcome,"
                    "report_hash,created_at FROM verifications"):
                ver_by_report.setdefault(v["report_id"], []).append(
                    dict(v))
        if "reports" in tables:
            for r in con.execute(
                    "SELECT id,venture_id,agent_id,claim,provenance,"
                    "confidence,evidence,status,verifier_id,"
                    "verified_at,known_at,created_at,content_hash "
                    f"FROM reports{vq}", vargs):
                vers = ver_by_report.get(r["id"], [])
                if vers:
                    vs = ("verified" if any(
                        v["outcome"] == "verified" for v in vers)
                        else "contested")
                else:
                    vs = {"draft": "unverified",
                          "verified": "verified"}.get(
                              r["status"], r["status"] or UNKNOWN)
                try:
                    ev_ids = json.loads(r["evidence"] or "[]")
                except Exception:
                    ev_ids = UNKNOWN
                evidence.append(_ev(
                    claim=r["claim"], subject=f"venture:{r['venture_id']}",
                    source=f"agent:{r['agent_id']}",
                    event_time=r["created_at"],
                    retrieval_time=r["known_at"] or r["created_at"],
                    units=UNKNOWN, ownership=ownership,
                    provenance=r["content_hash"] or UNKNOWN,
                    verification_status=vs,
                    uncertainty=(None if r["confidence"] is None
                                 else round(1 - r["confidence"], 3)),
                    dependent_conclusions=ev_ids))
        if "verifications" in tables:
            for v in ver_by_report.values():
                for vrow in v:
                    outcomes.append(_oc(
                        experiment_ref=f"report:{vrow['report_id']}",
                        observed_at=vrow["created_at"],
                        known_at=vrow["created_at"],
                        metric="verification_outcome",
                        value=vrow["outcome"],
                        units=UNKNOWN,
                        source_ref="kernel.verifications",
                        verification_status="verified",
                        ownership=ownership))
        return {"evidence": evidence, "outcomes": outcomes,
                "ownership": ownership}
    finally:
        con.close()


# ----------------------------------------------------------------- jsonl

def adapt_jsonl(path, venture_id: str | None = None) -> dict:
    """Venture JSONL ledger -> evidence-record-v1 (kind=evidence)
    + outcome-record-v1 (kind=result). The canonical workspace parser
    and verifier own trust: malformed rows are unreadable, integrity
    failures mark records ``chain_unverified``, and hash-valid semantic
    violations mark records ``semantics_unverified``."""
    p = Path(path)
    ownership = f"jsonl:{p.name}"
    if not p.exists():
        return {"evidence": [], "outcomes": [], "ownership": ownership,
                "note": "ledger absent"}
    try:
        events = VentureWorkspace._read_events(str(p))
    except ValueError as exc:
        return {"evidence": [], "outcomes": [], "ownership": ownership,
                "chain_verified": False, "semantic_verified": False,
                "unreadable": str(exc)}
    if not events:
        return {"evidence": [], "outcomes": [], "ownership": ownership,
                "chain_verified": False, "semantic_verified": False,
                "unreadable": "venture ledger has no events"}
    integrity_error = None
    try:
        VentureWorkspace._verify_integrity(events)
        chain_ok = True
    except ValueError as exc:
        chain_ok = False
        integrity_error = str(exc)
    semantic_error = None
    if chain_ok:
        try:
            VentureWorkspace._verify_events(events)
            semantic_ok = True
        except ValueError as exc:
            semantic_ok = False
            semantic_error = str(exc)
    else:
        semantic_ok = False
        semantic_error = integrity_error
    # dependency index: proposal_id -> evidence_ids cited
    proposal_evidence = {}
    for e in events:
        if e.get("kind") == "proposal":
            proposal_evidence[e.get("id")] = e.get("evidence_ids") or []
    cited_by = {}
    for pid, eids in proposal_evidence.items():
        for eid in (eids if isinstance(eids, list) else []):
            cited_by.setdefault(eid, []).append(f"proposal:{pid}")

    def _vs(basis):
        if not chain_ok:
            return "chain_unverified"
        if not semantic_ok:
            return "semantics_unverified"
        return {"observed": "observed", "verified": "verified",
                "synthetic": "synthetic", "inferred": "inferred",
                "assumed": "assumed"}.get(basis, basis or UNKNOWN)

    evidence, outcomes = [], []
    for e in events:
        kind = e.get("kind")
        if kind == "evidence":
            evidence.append(_ev(
                claim=e.get("claim", UNKNOWN),
                subject=venture_id or p.stem,
                source=e.get("source_id") or UNKNOWN,
                event_time=e.get("observed_at") or e.get("created_at"),
                retrieval_time=e.get("known_at")
                or e.get("created_at"),
                units=UNKNOWN, ownership=ownership,
                provenance=e.get("hash") or UNKNOWN,
                verification_status=_vs(e.get("basis")),
                uncertainty=UNKNOWN,
                dependent_conclusions=cited_by.get(e.get("id"),
                                                   UNKNOWN)))
        elif kind == "result":
            outcomes.append(_oc(
                experiment_ref=(f"proposal:{e['proposal_id']}"
                                if e.get("proposal_id") else UNKNOWN),
                observed_at=e.get("observed_at")
                or e.get("created_at"),
                known_at=e.get("known_at") or e.get("created_at"),
                metric=e.get("metric", UNKNOWN),
                value=e.get("metric_value", UNKNOWN),
                units=UNKNOWN,
                source_ref=e.get("source_id") or UNKNOWN,
                verification_status=_vs(e.get("basis")),
                ownership=ownership))
    return {"evidence": evidence, "outcomes": outcomes,
            "ownership": ownership, "chain_verified": chain_ok,
            "semantic_verified": semantic_ok,
            "verification_error": semantic_error,
            "events": len(events)}


# ----------------------------------------------------------------- json

def adapt_catalog(path) -> dict:
    """JSON registry catalog -> evidence-record-v1 where each entity
    is a registry ASSERTION (claim: '<type> <id> in state <s>'),
    verification_status='registry_assertion' — a catalog entry is a
    claim by its registry, not verified truth. Catalogs hold no
    outcome records -> outcomes always []."""
    p = Path(path)
    ownership = f"json:{p.name}"
    if not p.exists():
        return {"evidence": [], "outcomes": [], "ownership": ownership,
                "note": "catalog absent"}
    doc = json.loads(p.read_text(encoding="utf-8"))
    contract = doc.get("contract", UNKNOWN)
    evidence = []
    for key, coll in doc.items():
        if key in ("contract", "idempotency") or not isinstance(coll, dict):
            continue
        for eid, ent in coll.items():
            if not isinstance(ent, dict):
                continue
            state = ent.get("state") or ent.get("status") or UNKNOWN
            evidence.append(_ev(
                claim=f"{contract}:{key}/{eid} state={state}",
                subject=f"catalog:{p.name}",
                source=f"registry:{contract}",
                event_time=ent.get("created_at") or ent.get("updated_at"),
                retrieval_time=ent.get("updated_at")
                or ent.get("created_at"),
                units=UNKNOWN, ownership=ownership,
                provenance=_sha({"id": eid, "ent": ent}),
                verification_status="registry_assertion",
                uncertainty=UNKNOWN,
                dependent_conclusions=UNKNOWN))
        break
    return {"evidence": evidence, "outcomes": [],
            "ownership": ownership, "contract": contract}


# ------------------------------------------------------------- union view

def union_view(*adapted: Mapping[str, Any]) -> dict:
    """Read-side union ONLY — records keep their own ``ownership``;
    nothing is copied between stores. Fails loudly on duplicate
    ownership labels (two adapters claiming the same store)."""
    owners = [a.get("ownership") for a in adapted]
    if len(owners) != len(set(owners)):
        raise ValueError("duplicate store ownership — adapters must "
                         "not claim the same backend")
    evidence = [r for a in adapted for r in a.get("evidence", [])]
    outcomes = [r for a in adapted for r in a.get("outcomes", [])]
    by_owner = {}
    for a in adapted:
        by_owner[a.get("ownership", "unknown")] = {
            "evidence": len(a.get("evidence", [])),
            "outcomes": len(a.get("outcomes", []))}
    return {
        "protocol": PROTOCOL,
        "mutates": False,
        "merges_stores": False,
        "ownership_boundary": ("each record names its owning store; "
                               "the union is a read view, not a "
                               "migration"),
        "stores": by_owner,
        "evidence": evidence,
        "outcomes": outcomes,
        "summary": {"evidence": len(evidence),
                    "outcomes": len(outcomes),
                    "stores": len(by_owner)},
    }


def to_jsonable(doc: Mapping[str, Any]) -> str:
    return json.dumps(doc, sort_keys=True, indent=1, default=str)
