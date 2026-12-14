"""Send guard (send-guard-v1): composes approval payloads for email
sends and enforces caps/spacing/eligibility.

The operator approves the *final body text* — the payload hash binds
exactly what leaves the mailbox. Templates are versioned constants
in this file (v1 = a short, honest research email); changing a
template bumps its version so the approval record shows which text
was signed off.

Footer is appended at compose time and names the sender + the opt-out
path; it is part of the hashed payload, so it cannot be stripped
after approval.
"""
from __future__ import annotations

import json
import os
import re
import time

from aean.memory import file_lock, file_snapshot, fsync_dir
from ..copylint import lint

TEMPLATES = {
    "warm-research-v1": {
        "version": 1,
        "subject": "quick question about validating your idea",
        "body": (
            "Hi{greeting},\n\n"
            "I'm researching how solo founders validate ideas before "
            "building — what the process looks like, where it eats "
            "time, and where it goes wrong.\n\n"
            "Would you be up for a short reply? Two questions:\n\n"
            "1. What are you building right now?\n"
            "2. What's been the hardest part of figuring out whether "
            "anyone wants it?\n\n"
            "This is research, not a pitch — honest answers only, "
            "and I won't add you to anything.\n\n"
            "Thanks,\n{sender}\n\n"
            "--\nSent with the help of an AI assistant I'm building; "
            "a human reviewed and sent this.\n"
            "Reply STOP and I'll never email you again.\n"),
    },
    "warm-research-v2": {
        "version": 2,
        "subject": "quick question about validating your idea",
        "body": (
            "Hi{greeting},\n\n"
            "I'm researching how solo founders decide whether an idea "
            "is worth building — especially where validation and routine "
            "operations eat time or go wrong.\n\n"
            "Would you be open to a 20-minute conversation? I'm trying "
            "to understand the workflow, not pitch you. If easier, a "
            "short reply is fine:\n\n"
            "1. What are you building or deciding right now?\n"
            "2. What did you do the last time you tried to decide "
            "whether anyone wanted it, and where did that process "
            "break down?\n\n"
            "This is research, not a pitch — I won't add you to "
            "anything.\n\n"
            "Thanks,\n{sender}\n\n"
            "--\nSent with the help of an AI assistant I'm building; "
            "a human reviewed and sent this.\n"
            "Reply STOP and I'll never email you again.\n"),
    },
    "warm-followup-v1": {
        "version": 1,
        "subject": "re: validating your idea",
        "body": (
            "Hi{greeting},\n\n"
            "Bumping once in case my earlier note got buried — still "
            "curious how you're validating what you're building.\n\n"
            "No worries if now's a bad time.\n\n"
            "Thanks,\n{sender}\n\n"
            "--\nSent with the help of an AI assistant I'm building; "
            "a human reviewed and sent this.\n"
            "Reply STOP and I'll never email you again.\n"),
    },
    "mailbox-self-test-v1": {
        "version": 1,
        "subject": "AEAN mailbox self-test",
        "auto_submitted": "auto-generated",
        "body": (
            "Hi{greeting},\n\n"
            "This is an operator-approved mailbox self-test from the "
            "AEAN approval pipeline. No reply is needed.\n\n"
            "Purpose: verify that the configured sending mailbox can "
            "submit a real message and that inbound processing can "
            "observe it. This is not customer outreach.\n\n"
            "If this message was not expected, ignore it.\n\n"
            "Thanks,\n{sender}\n\n"
            "--\nSent with the help of an AI assistant I'm building; "
            "a human reviewed and sent this.\n"),
    },
}

MAX_DAILY_SENDS = 20
MIN_SECONDS_BETWEEN = 60.0
STATE_FILE = "send_state.json"


def _state_path(private_dir: str) -> str:
    return os.path.join(private_dir, STATE_FILE)


def _read_state_unlocked(private_dir: str) -> dict:
    try:
        with open(_state_path(private_dir), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _write_state_unlocked(private_dir: str, state: dict):
    tmp = _state_path(private_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(20):
        try:
            os.replace(tmp, _state_path(private_dir))
            break
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(min(0.05, 0.005 * (attempt + 1)))
    fsync_dir(private_dir)


def _state(private_dir: str) -> dict:
    with file_lock(_state_path(private_dir)):
        return _read_state_unlocked(private_dir)


def _save_state(private_dir: str, state: dict,
                expected: bytes | None = "__sentinel__"):
    os.makedirs(private_dir, exist_ok=True)
    with file_lock(_state_path(private_dir)):
        if expected != "__sentinel__" and \
                file_snapshot(_state_path(private_dir)) != expected:
            raise RuntimeError(
                "send state changed on disk since read — retry")
        _write_state_unlocked(private_dir, state)


def sends_today(private_dir: str, now: float | None = None) -> int:
    day = time.strftime("%Y-%m-%d", time.gmtime(now or time.time()))
    return int(_state(private_dir).get(day, {}).get("n", 0))


def last_send_at(private_dir: str) -> float:
    return float(_state(private_dir).get("last_send_at", 0.0))


def note_send(private_dir: str, now: float | None = None):
    """Called by the executor after a live send (any result)."""
    now = now or time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    os.makedirs(private_dir, exist_ok=True)
    path = _state_path(private_dir)
    with file_lock(path):
        snap = file_snapshot(path)
        st = _read_state_unlocked(private_dir)
        st.setdefault(day, {})["n"] = int(st.get(day, {}).get("n", 0)) + 1
        st["last_send_at"] = now
        if file_snapshot(path) != snap:
            raise RuntimeError(
                "send state changed on disk since read — retry")
        _write_state_unlocked(private_dir, st)


def cap_status(private_dir: str, now: float | None = None) -> dict:
    n = sends_today(private_dir, now)
    last = last_send_at(private_dir)
    wait = max(0.0, MIN_SECONDS_BETWEEN - ((now or time.time()) - last))
    return {"sent_today": n, "cap": MAX_DAILY_SENDS,
            "under_cap": n < MAX_DAILY_SENDS,
            "wait_seconds": round(wait, 1)}


def compose(contact_book, to_alias: str, template_id: str,
            sender: str, vars: dict | None = None,
            private_dir: str = "data/private",
            batch_id: str | None = None,
            in_reply_to: str | None = None) -> dict:
    """Build the approval payload for one send. Raises on any guard
    violation — the request never reaches the queue if the contact is
    suppressed, the template is unknown, or the copy lints. The daily
    cap is enforced at execution time: queueing a hash-bound approval is
    not itself a send and may be intended for a later day."""
    tpl = TEMPLATES.get(template_id)
    if tpl is None:
        raise ValueError(f"unknown template {template_id!r} — "
                         f"known: {sorted(TEMPLATES)}")
    elig = contact_book.eligibility(to_alias)
    if not elig["ok"]:
        raise PermissionError(
            f"{to_alias} not eligible: {elig['reason']}")
    if not sender or not sender.strip():
        raise ValueError("sender identity is required (no anonymous "
                         "outreach)")
    vars = dict(vars or {})
    clash = sorted(set(vars) & {"greeting", "sender"})
    if clash:
        raise ValueError(f"template vars may not override {clash}")
    if not all(isinstance(k, str) and k.isidentifier() for k in vars):
        raise ValueError("template vars must map identifier names")
    name = ""
    row = contact_book._resolve(to_alias)
    if row is not None and row["name"]:
        parts = row["name"].split()
        if parts:
            name = f" {parts[0]}"
    try:
        body = tpl["body"].format(greeting=name, sender=sender.strip(),
                                  **vars)
    except (KeyError, IndexError, AttributeError, ValueError) as e:
        raise ValueError(f"template substitution failed: {e}")
    hits = lint(body)
    if hits:
        raise ValueError("copylint violations in composed body: "
                         + "; ".join(h["rule"] for h in hits))
    payload = {"to_alias": elig["alias"], "to_sha": elig["email_sha"],
               "subject": tpl["subject"], "body": body,
               "template_id": template_id,
               "template_version": tpl["version"],
               "batch_id": batch_id, "in_reply_to": in_reply_to}
    if tpl.get("auto_submitted"):
        payload["auto_submitted"] = tpl["auto_submitted"]
    return payload
