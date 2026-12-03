"""Read-only view over VentureWorkspace JSONL ledgers (ledger-read-v1).

The cockpit, reports and metric close all read venture state through
this module instead of constructing ``VentureWorkspace`` — the
workspace constructor appends a genesis event when the file is missing
and raises on any inconsistency, which is wrong for a *viewer*: a
tampered ledger must render as "chain broken at row N", not crash the
console. Canonical strict parsing and lifecycle checks come from
``VentureWorkspace``; the viewer exposes their failure as bounded
semantic-verification state instead of treating signed malformed history
as trustworthy.

Integrity verification replays the same two hash steps the writer produced and
`tests/test_audit_replay.py` re-derives from raw bytes:

    event["id"]   == sha256(event minus {hash,id})[:16]
    event["hash"] == sha256(event minus {hash})
    event["previous_hash"] == previous event's hash (None at genesis)

Nothing here writes; files are opened read-only and never mutated.
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field

from aean.memory import VentureWorkspace

# record-level basis vocabulary: epistemic set + ledger workflow states
# (mirrors tests/test_audit_replay.py — drift outside this set is a
# finding to surface, not silently accept)
BASES = {"observed", "reported_by_source", "inferred", "simulated",
         "counterfactual", "proxy", "missing",
         "draft", "operator_input"}

EVENT_KINDS = {"venture", "evidence", "proposal", "review", "artifact",
               "artifact_review", "result", "outcomes", "reopen",
               "correction"}

VID_RE = re.compile(r"^[a-z0-9-]{1,64}$")


def _sha(d: dict) -> str:
    return VentureWorkspace._hash(d)


def workspace_for(ventures_dir: str, venture_id: str) -> str:
    """Resolve a venture id to its ledger path without allowing
    traversal — the cockpit passes user input here."""
    if not VID_RE.match(venture_id or ""):
        raise ValueError(f"invalid venture id: {venture_id!r}")
    path = os.path.join(ventures_dir, f"{venture_id}.jsonl")
    return path


def list_ventures(ventures_dir: str) -> list[str]:
    if not os.path.isdir(ventures_dir):
        return []
    return sorted(f[:-6] for f in os.listdir(ventures_dir)
                  if f.endswith(".jsonl"))


def parse_events(path: str) -> list[dict]:
    return VentureWorkspace._read_events(path)


def verify_chain(events: list[dict]) -> dict:
    """Recompute the chain genesis-to-tip. Returns a verdict dict —
    never raises — so a viewer can show WHERE it broke."""
    previous, checked = None, 0
    for i, e in enumerate(events):
        if not isinstance(e, dict):
            return {"ok": False, "checked": checked, "bad_index": i,
                    "bad_id": None, "reason": "event is not an object"}
        try:
            body = {k: v for k, v in e.items() if k != "hash"}
            expected_id = _sha({k: v for k, v in body.items()
                                if k != "id"})[:16]
            expected_hash = _sha(body)
        except (TypeError, ValueError, OverflowError) as exc:
            return {"ok": False, "checked": checked, "bad_index": i,
                    "bad_id": e.get("id"),
                    "reason": f"event cannot be hashed: {exc}"}
        if e.get("id") != expected_id:
            return {"ok": False, "checked": checked, "bad_index": i,
                    "bad_id": e.get("id"),
                    "reason": "id does not recompute from body"}
        if e.get("hash") != expected_hash:
            return {"ok": False, "checked": checked, "bad_index": i,
                    "bad_id": e.get("id"),
                    "reason": "hash does not recompute from body"}
        if e.get("previous_hash") != previous:
            return {"ok": False, "checked": checked, "bad_index": i,
                    "bad_id": e.get("id"),
                    "reason": "previous_hash link broken"}
        previous, checked = e["hash"], checked + 1
    return {"ok": True, "checked": checked}


def unknown_bases(events: list[dict]) -> list[dict]:
    """Records whose basis falls outside the vocabulary — surfaced for
    display; schema evolution should be deliberate."""
    out = []
    for e in events:
        if e.get("basis") is not None and e["basis"] not in BASES:
            out.append({"id": e.get("id"), "kind": e.get("kind"),
                        "basis": e["basis"]})
        fields = e.get("fields")
        if fields is None:
            continue
        if not isinstance(fields, dict):
            out.append({"id": e.get("id"), "kind": e.get("kind"),
                        "field": "fields", "basis": None,
                        "error": "fields is not an object"})
            continue
        for name, f in fields.items():
            fb = f.get("basis") if isinstance(f, dict) else None
            if fb not in BASES:
                out.append({"id": e.get("id"), "kind": e.get("kind"),
                            "field": name, "basis": fb})
    return out


@dataclass
class ProposalView:
    event: dict
    state: str                       # drafted|rejected|approved_pending|closed|reopened
    review: dict | None
    result: dict | None
    outcomes: list = field(default_factory=list)
    artifacts: list = field(default_factory=list)
    reopened: bool = False
    prediction_error: float | None = None


@dataclass
class LedgerView:
    path: str
    events: list
    chain: dict                      # verify_chain() verdict
    warnings: list = field(default_factory=list)
    semantic_verified: bool = True
    verification_error: str | None = None

    @property
    def ok(self) -> bool:
        return self.chain["ok"] and self.semantic_verified

    @property
    def venture(self) -> dict | None:
        return self.events[0] if (self.events and
                                  self.events[0].get("kind")
                                  == "venture") else None

    @property
    def venture_id(self) -> str | None:
        v = self.venture
        return v.get("venture_id") if v else None

    @property
    def business_type(self) -> str | None:
        v = self.venture
        return v.get("business_type") if v else None

    def by_kind(self, kind: str) -> list[dict]:
        return [e for e in self.events if e.get("kind") == kind]

    def corrections(self) -> list[dict]:
        return self.by_kind("correction")

    def evidence(self) -> list[dict]:
        """Evidence rows with corrections merged: `live_claim` is the
        claim a reader should use; the original stays in `claim`."""
        out = []
        for e in self.by_kind("evidence"):
            row = dict(e)
            row["live_claim"] = e.get("claim")
            event_id = e.get("id")
            for c in self.events:
                if (event_id is not None
                        and c.get("kind") == "correction"
                        and c.get("evidence_id") == event_id):
                    row["corrected"] = True
                    row["correction_id"] = c.get("id")
                    row["correction_reason"] = c.get("reason")
                    row["corrected_by"] = c.get("corrected_by")
                    if c.get("replacement_claim") is not None:
                        row["live_claim"] = c["replacement_claim"]
            out.append(row)
        return out

    def proposals(self) -> list[ProposalView]:
        out = []
        for p in self.by_kind("proposal"):
            pid = p.get("id")

            def _for(e, _pid=pid):
                # an id-less proposal must not match an event missing
                # proposal_id (None == None would attach it wrongly)
                return _pid is not None and e.get("proposal_id") == _pid
            reviews = [r for r in self.by_kind("review") if _for(r)]
            review = reviews[-1] if reviews else None
            approved = any(r.get("approved") for r in reviews)
            result = next((r for r in self.by_kind("result")
                           if _for(r)), None)
            outcomes = [o for o in self.by_kind("outcomes") if _for(o)]
            artifacts = [a for a in self.by_kind("artifact") if _for(a)]
            reopened = any(_for(r) for r in self.by_kind("reopen"))
            state = ("reopened" if reopened else
                     "closed" if result else
                     "approved_pending" if approved else
                     "rejected" if reviews else "drafted")
            mv = result.get("metric_value") if result else None
            pv = p.get("predicted_value")
            err = (round(mv - pv, 6)
                   if isinstance(mv, (int, float))
                   and not isinstance(mv, bool)
                   and math.isfinite(mv)
                   and isinstance(pv, (int, float))
                   and not isinstance(pv, bool)
                   and math.isfinite(pv) else None)
            out.append(ProposalView(
                event=p, state=state, review=review, result=result,
                outcomes=outcomes, artifacts=artifacts,
                reopened=reopened, prediction_error=err))
        return out

    def artifacts(self) -> list[dict]:
        rows = []
        reviews = {r.get("artifact_id"): r
                   for r in self.by_kind("artifact_review")
                   if r.get("artifact_id") is not None}
        for a in self.by_kind("artifact"):
            row = dict(a)
            row["review"] = reviews.get(a.get("id"))
            rows.append(row)
        return rows

    def summary(self) -> dict:
        props = self.proposals()
        errs = [p.prediction_error for p in props
                if p.prediction_error is not None]
        return {
            "venture_id": self.venture_id,
            "business_type": self.business_type,
            "ok": self.ok,
            "chain_ok": self.chain["ok"],
            "semantic_ok": self.semantic_verified,
            "verification_error": self.verification_error,
            "chain_checked": self.chain["checked"],
            "events": len(self.events),
            "evidence": len(self.by_kind("evidence")),
            "corrections": len(self.corrections()),
            "proposals": len(props),
            "states": {s: sum(1 for p in props if p.state == s)
                       for s in {p.state for p in props}},
            "results": len(errs),
            "mean_abs_error": (round(sum(abs(e) for e in errs)
                                     / len(errs), 6) if errs else None),
            "unknown_bases": unknown_bases(self.events),
            "warnings": self.warnings,
        }


def load(path: str) -> LedgerView:
    """Parse + verify one ledger. A missing file is a valid empty view
    so the cockpit can render "no ledger yet" instead of an error."""
    if not os.path.exists(path):
        return LedgerView(path=path, events=[],
                          chain={"ok": True, "checked": 0},
                          warnings=["ledger file does not exist"])
    # Per-line canonical parsing preserves the viewer contract: a
    # truncated/corrupt tail renders as a broken chain at row N while the
    # valid prefix remains inspectable.
    events, bad_line, bad_reason = [], None, None
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            if not line.strip():
                continue
            try:
                events.append(VentureWorkspace._parse_event_line(line, i + 1))
            except ValueError as exc:
                bad_line, bad_reason = i + 1, str(exc)
                break
    warnings = []
    if events and events[0].get("kind") != "venture":
        warnings.append("genesis event is not kind=venture")
    chain = verify_chain(events)
    semantic_verified, verification_error = False, None
    if chain["ok"]:
        try:
            VentureWorkspace._verify_events(events)
            semantic_verified = True
        except (ValueError, TypeError, OverflowError) as exc:
            verification_error = str(exc)
            warnings.append(f"semantic validation failed: {exc}")
    if bad_line is not None:
        semantic_verified = False
        chain = {"ok": False, "checked": chain["checked"],
                 "bad_index": len(events),
                 "reason": f"line {bad_line} is not valid JSON "
                           f"({bad_reason})"}
        warnings.append(f"ledger truncated at line {bad_line}")
    return LedgerView(path=path, events=events,
                      chain=chain, warnings=warnings,
                      semantic_verified=semantic_verified,
                      verification_error=verification_error or bad_reason)


def load_venture(ventures_dir: str, venture_id: str) -> LedgerView:
    return load(workspace_for(ventures_dir, venture_id))
