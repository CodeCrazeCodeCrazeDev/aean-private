"""Waitlist ingestion (waitlist-v1): form submissions -> consent ->
contact alias -> ledger evidence.

Three entry points, one ingestion path:
  ingest(submission, ctx)   — a normalized submission dict
  import_csv(path, ctx)     — Netlify CSV export (manual fallback)
  poll_netlify(ctx)         — API pull, needs the forms_pull grant

Consent is checked on the raw submission: no consent checkbox, no
contact row and no ledger evidence — the row goes to quarantine for
audit. Honeypot hits are dropped silently. Raw submissions are stored
in the private dir; the ledger only sees the alias + source id.
"""
from __future__ import annotations

import csv
import json
import os
import time

from aean.memory import file_lock, fsync_dir
from .ledger_read import VID_RE

TRUTHY = {"yes", "true", "1", "on", "y"}


def _store(private_dir: str, venture: str, record: dict) -> str:
    d = os.path.join(private_dir, "waitlist")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{venture}.jsonl")
    with file_lock(path):
        created = not os.path.exists(path)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")
            f.flush()
            os.fsync(f.fileno())
        if created:
            fsync_dir(d)
    return path


def _seen(private_dir: str, venture: str) -> dict:
    path = os.path.join(private_dir, "waitlist", f"{venture}-seen.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {"source_ids": [], "email_shas": []}


def _note_seen(private_dir: str, venture: str, source_id: str,
               email_sha: str | None = None):
    path = os.path.join(private_dir, "waitlist", f"{venture}-seen.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with file_lock(path):
        seen = _seen(private_dir, venture)
        for key, val in (("source_ids", source_id),
                         ("email_shas", email_sha)):
            if val and val not in seen[key]:
                seen[key].append(val)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(seen, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        fsync_dir(os.path.dirname(path))


def _signup_evidence(ws, alias: str, source_id: str):
    from .inbound import today
    ws.add_evidence(
        f"Waitlist opt-in from {alias} via {source_id}",
        f"waitlist:{source_id}", today(), today(),
        basis="reported_by_source",
        fields={"waitlist_signup": {
            "value": True, "basis": "reported_by_source",
            "known_at": today(),
            "source_id": f"waitlist:{source_id}"}})


def ingest(sub: dict, ctx: dict) -> dict:
    """ctx: contact_book, ws (VentureWorkspace|None), private_dir,
    venture. Returns a typed outcome."""
    from .contacts import sha256_email
    book, ws = ctx["contact_book"], ctx.get("ws")
    private_dir, venture = ctx["private_dir"], ctx["venture"]
    if not VID_RE.match(venture or ""):
        return {"action": "invalid_venture"}
    fields = sub.get("fields")
    if not isinstance(fields, dict):
        fields = {}
    honeypot = fields.get("bot-field") or fields.get("bot_field") \
        or sub.get("bot-field") or sub.get("bot_field")
    if honeypot:
        return {"action": "spam_dropped"}
    raw_email = sub.get("email")
    if not isinstance(raw_email, str) or not raw_email.strip():
        return {"action": "rejected", "reason": "no email"}
    email = raw_email.strip().lower()
    consent = str(sub.get("consent") or "").strip().lower()
    source_id = sub.get("source_id") or f"manual:{int(time.time())}"
    sha = sha256_email(email)
    seen = _seen(private_dir, venture)
    if source_id in seen["source_ids"] or sha in seen["email_shas"]:
        return {"action": "duplicate", "source_id": source_id}
    if consent not in TRUTHY:
        _store(private_dir, venture, {"quarantined": True,
                                      "reason": "no consent",
                                      "source_id": source_id,
                                      "email_sha": sha})
        # Dedupe this submission only — absence of consent is not a
        # refusal, so the email must not be blocked from a later
        # submission that does consent (old exports lack the column).
        _note_seen(private_dir, venture, source_id)
        return {"action": "quarantined", "reason": "no consent",
                "source_id": source_id}
    if book.is_suppressed(email):
        _store(private_dir, venture, {"quarantined": True,
                                      "reason": "suppressed",
                                      "source_id": source_id,
                                      "email_sha": sha})
        # Dedupe this submission only — book.add would raise
        # PermissionError, which crashed ingest mid-poll and poisoned
        # every later poll on the same row. Suppression is mutable;
        # a fresh submission after deliberate removal should ingest.
        _note_seen(private_dir, venture, source_id)
        return {"action": "suppressed", "source_id": source_id}
    record = {"source_id": source_id,
              "submitted_at": sub.get("submitted_at"),
              "email": email, "name": sub.get("name"),
              "fields": fields}
    _store(private_dir, venture, record)
    try:
        row = book.add(venture, email, "inbound_optin",
                       name=sub.get("name"),
                       proof_ref=f"waitlist:{source_id}")
        alias = row["alias"]
    except ValueError as e:
        existing = book._resolve(email)
        if existing is None:
            _note_seen(private_dir, venture, source_id, sha)
            return {"action": "duplicate", "reason": str(e),
                    "source_id": source_id}
        # Email known via another path (import/outreach) but never
        # waitlist-ingested — this consented submission is still a
        # signup; record the evidence under the existing alias.
        if ws is not None:
            _signup_evidence(ws, existing["alias"], source_id)
        _note_seen(private_dir, venture, source_id, sha)
        return {"action": "ingested", "existing_contact": True,
                "alias": existing["alias"], "source_id": source_id}
    if ws is not None:
        _signup_evidence(ws, alias, source_id)
    _note_seen(private_dir, venture, source_id, sha)
    return {"action": "ingested", "alias": alias,
            "source_id": source_id}


def import_csv(path: str, ctx: dict) -> dict:
    """Netlify submissions CSV export. Column names are matched
    case-insensitively; consent column may be absent for old exports —
    those rows quarantine, not ingest."""
    out = {"ingested": 0, "results": []}
    with open(path, encoding="utf-8-sig", newline="") as f:
        i = 1
        try:
            for i, row in enumerate(csv.DictReader(f), start=2):
                low = {k.strip().lower(): v for k, v in row.items()
                       if k is not None}
                sub = {"email": low.get("email"),
                       "name": low.get("name") or low.get("first name"),
                       "consent": low.get("consent"),
                       "submitted_at": (low.get("created at")
                                        or low.get("created_at")),
                       "source_id": "csv:" + (low.get("id")
                                              or low.get("number")
                                              or f"line-{i}"),
                       "fields": {k: v for k, v in low.items()
                                  if k not in ("email", "name",
                                               "first name", "consent",
                                               "created at",
                                               "created_at",
                                               "id", "number", "title",
                                               "last name")}}
                r = ingest(sub, ctx)
                out["results"].append(r)
                if r["action"] == "ingested":
                    out["ingested"] += 1
        except (csv.Error, UnicodeDecodeError) as e:
            raise ValueError(f"malformed csv near line {i}: {e}")
    return out


def poll_netlify(ctx: dict) -> list[dict]:
    """Pull submissions via API. Requires ctx['op'] to hold a current
    forms_pull grant (a 'forms_pull' approval item) — checked here."""
    op, vid = ctx["op"], ctx["vid"]
    op.require(vid, "forms_pull", 1, "waitlist")
    cfg = ctx.get("netlify") or {}
    from .providers.netlify_api import list_submissions
    subs = list_submissions(cfg["site_id"],
                            form_name=cfg.get("form_name", "waitlist"))
    return [ingest(s, ctx) for s in subs]
