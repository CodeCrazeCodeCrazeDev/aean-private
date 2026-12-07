"""onboarding-records-v1 — vendor/expert intake application records.

Spec: docs/39_ONBOARDING_RECORDS_V1.md. Records the pre-package
funnel `onboarding-status-v1` cannot see: an expert's application
exists before (and possibly without) any registered package.
Operator-maintained intake records — received, screened, accepted,
rejected, withdrawn — aliases only, never contact details or PII.
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit

CONTRACT = "onboarding-records-v1"
STATES = ("applied", "screening", "accepted", "rejected",
          "withdrawn", "paused")
TRANSITIONS = {
    "applied": ("screening", "rejected", "withdrawn"),
    "screening": ("accepted", "rejected", "paused", "withdrawn"),
    "paused": ("screening", "withdrawn"),
    "accepted": (),
    "rejected": (),
    "withdrawn": (),
}
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


def _nonempty(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


class OnboardingStore:
    """JSON-persisted intake records.

    path=None keeps records in memory; path=<file> persists the whole
    store as JSON, re-validated on load — malformed applications fail
    closed into `load_report`. No PII: applicant_alias and notes must
    carry aliases, never names/emails/phones (same convention as
    marketplace work orders).
    """

    def __init__(self, path: str | None = None, op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.op = op
        self._apps: dict[str, dict] = {}
        self.load_report: list[dict] = []

    # ---------- queries ----------

    def get(self, application_id: str) -> dict | None:
        e = self._apps.get(application_id)
        return None if e is None else {
            **e, "events": list(e["events"])}

    def list(self, state: str | None = None) -> list[dict]:
        out = []
        for aid in sorted(self._apps):
            e = self.get(aid)
            if state is None or e["state"] == state:
                out.append(e)
        return out

    def summary(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for e in self._apps.values():
            counts[e["state"]] = counts.get(e["state"], 0) + 1
        return {"contract": CONTRACT, "total": len(self._apps),
                "by_state": counts,
                "advisory_only": True, "mutates": False,
                "authorizes": False}

    # ---------- mutations (operator only) ----------

    def receive(self, application_id: str, applicant_alias: str,
                channel: str, *, note: str = "",
                by: str = "operator") -> dict:
        """Record a received application. Idempotent on
        application_id: the same id with the same alias+channel
        returns the existing record; with different fields it is an
        error — mirrors work-order quote idempotency."""
        if by != "operator":
            raise PermissionError("only the operator can record")
        if not isinstance(application_id, str) \
                or not _ID_RE.fullmatch(application_id):
            raise ValueError("application_id must be a slug")
        if not _nonempty(applicant_alias):
            raise ValueError("applicant_alias is required (alias "
                             "only — never a name/email/phone)")
        if not _nonempty(channel):
            raise ValueError("channel is required")
        existing = self._apps.get(application_id)
        if existing is not None:
            same = (existing["applicant_alias"]
                    == applicant_alias.strip()
                    and existing["channel"] == channel.strip())
            if same:
                return self.get(application_id)
            raise ValueError(
                f"application {application_id!r} already exists with "
                "different fields")
        self._apps[application_id] = {
            "application_id": application_id,
            "applicant_alias": applicant_alias.strip(),
            "channel": channel.strip(),
            "state": "applied",
            "created_by": by, "created_at": time.time(),
            "events": [{"ts": time.time(), "by": by, "from": None,
                        "to": "applied", "note": note}]}
        self._persist()
        emit(self.op, "onboarding_received", "onboarding",
             application_id, by,
             applicant_alias=applicant_alias, channel=channel)
        return self.get(application_id)

    def transition(self, application_id: str, to_state: str, *,
                   note: str = "", by: str = "operator") -> dict:
        """Move an application along the intake lifecycle. Terminal
        states (accepted/rejected/withdrawn) never reopen — a reopened
        prospect is a NEW application, preserving the record."""
        if by != "operator":
            raise PermissionError("only the operator can transition")
        if to_state not in STATES:
            raise ValueError(f"unknown state {to_state!r}")
        e = self._apps.get(application_id)
        if e is None:
            raise KeyError(f"unknown application {application_id!r}")
        cur = e["state"]
        if to_state not in TRANSITIONS[cur]:
            raise ValueError(
                f"illegal transition {cur} -> {to_state} for "
                f"{application_id}")
        e["state"] = to_state
        e["events"].append({"ts": time.time(), "by": by, "from": cur,
                            "to": to_state, "note": note})
        self._persist()
        emit(self.op, "onboarding_transition", "onboarding",
             application_id, by, frm=cur, to=to_state, note=note)
        return self.get(application_id)

    # ---------- persistence ----------

    def _check_fresh(self):
        if file_snapshot(self.path) != self._snap:
            raise RuntimeError(
                f"{type(self).__name__} changed on disk since"
                " load — reload before writing")

    def _persist(self):
        if not self.path:
            return
        with file_lock(self.path):
            self._check_fresh()
            doc = {"contract": CONTRACT,
                   "applications": self._apps}
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(doc, f, sort_keys=True)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            fsync_dir(os.path.dirname(self.path))
            self._snap = file_snapshot(self.path)

    @classmethod
    def load(cls, path: str, op=None) -> "OnboardingStore":
        s = cls(path, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        s._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"onboarding store contract {doc.get('contract')!r} "
                f"!= {CONTRACT!r}")
        for aid, rec in (doc.get("applications") or {}).items():
            try:
                if not _ID_RE.fullmatch(aid):
                    raise ValueError("bad application_id")
                state = rec.get("state")
                if state not in STATES:
                    raise ValueError("bad state")
                if not _nonempty(rec.get("applicant_alias")):
                    raise ValueError("bad applicant_alias")
                if not isinstance(rec.get("events"), list):
                    raise ValueError("bad events")
                s._apps[aid] = {
                    "application_id": aid,
                    "applicant_alias": rec["applicant_alias"],
                    "channel": rec.get("channel", ""),
                    "state": state,
                    "created_by": rec.get("created_by", "load"),
                    "created_at": rec.get("created_at", 0.0),
                    "events": list(rec["events"])}
            except Exception as exc:  # noqa: BLE001 — fail closed
                s.load_report.append({"application": aid,
                                      "action": "dropped",
                                      "error": str(exc)[:120]})
        return s
