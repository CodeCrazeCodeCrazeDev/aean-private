"""Read-only view over VentureWorkspace JSONL ledgers (ledger-read-v1).

The cockpit, reports and metric close all read venture state through
this module instead of constructing ``VentureWorkspace`` — the
workspace constructor appends a genesis event when the file is missing
and raises on any inconsistency, which is wrong for a *viewer*: a
tampered ledger must render as "chain broken at row N", not crash the
console.

Verification replays the same two hash steps the writer produced and
`tests/test_audit_replay.py` re-derives from raw bytes:

    event["id"]   == sha256(event minus {hash,id})[:16]
    event["hash"] == sha256(event minus {hash})
    event["previous_hash"] == previous event's hash (None at genesis)

Nothing here writes; files are opened read-only and never mutated.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass, field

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
    return hashlib.sha256(json.dumps(
        d, sort_keys=True, allow_nan=False).encode()).hexdigest()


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
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def verify_chain(events: list[dict]) -> dict:
    """Recompute the chain genesis-to-tip. Returns a verdict dict —
    never raises — so a viewer can show WHERE it broke."""
    previous, checked = None, 0
    for i, e in enumerate(events):
        body = {k: v for k, v in e.items() if k != "hash"}
        if e.get("id") != _sha({k: v for k, v in body.items()
                                if k != "id"})[:16]:
            return {"ok": False, "checked": checked, "bad_index": i,
                    "bad_id": e.get("id"),
                    "reason": "id does not recompute from body"}
        if e.get("hash") != _sha(body):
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
        for name, f in (e.get("fields") or {}).items():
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

    @property
    def ok(self) -> bool:
        return self.chain["ok"]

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
            for c in self.events:
                if (c.get("kind") == "correction"
                        and c.get("evidence_id") == e["id"]):
                    row["corrected"] = True
                    row["correction_id"] = c["id"]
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
        reviews = {r["artifact_id"]: r
                   for r in self.by_kind("artifact_review")}
        for a in self.by_kind("artifact"):
            row = dict(a)
            row["review"] = reviews.get(a["id"])
            rows.append(row)
        return rows

    def summary(self) -> dict:
        props = self.proposals()
        errs = [p.prediction_error for p in props
                if p.prediction_error is not None]
        return {
            "venture_id": self.venture_id,
            "business_type": self.business_type,
            "chain_ok": self.ok,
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
    # per-line parse so a truncated/corrupt tail (e.g. crash mid-append)
    # renders as "chain broken at row N" instead of raising
    # JSONDecodeError out of every viewer — the contract this module
    # exists for. parse_events stays strict for raw-bytes replay tests.
    events, bad_line = [], None
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                bad_line = i + 1
                break
    warnings = []
    if events and events[0].get("kind") != "venture":
        warnings.append("genesis event is not kind=venture")
    chain = verify_chain(events)
    if bad_line is not None:
        chain = {"ok": False, "checked": chain["checked"],
                 "bad_index": len(events),
                 "reason": f"line {bad_line} is not valid JSON "
                           "(truncated or corrupt write)"}
        warnings.append(f"ledger truncated at line {bad_line}")
    return LedgerView(path=path, events=events,
                      chain=chain, warnings=warnings)


def load_venture(ventures_dir: str, venture_id: str) -> LedgerView:
    return load(workspace_for(ventures_dir, venture_id))
