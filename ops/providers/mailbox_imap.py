"""Read-only IMAP fetch (mailbox-imap-v1).

EXAMINE (read-only mailbox select) + BODY.PEEK — nothing on the
server is marked read, flagged or deleted. New messages are tracked
by UID watermark so a re-poll is idempotent. This module performs no
authorization checks itself; ``ops.inbound.poll_imap`` checks the
mail_poll grant before calling.
"""
from __future__ import annotations

import imaplib
import os


def imap_config_from_env() -> dict | None:
    host = os.environ.get("AEAN_IMAP_HOST")
    if not host:
        return None
    return {"host": host,
            "port": int(os.environ.get("AEAN_IMAP_PORT", "993")),
            "user": os.environ.get("AEAN_IMAP_USER", ""),
            "password": os.environ.get("AEAN_IMAP_PASS", ""),
            "mailbox": os.environ.get("AEAN_IMAP_MAILBOX", "INBOX"),
            "timeout": 30.0}


def fetch_new(cfg: dict, watermark: int = 0,
              limit: int = 50) -> tuple[list[tuple[int, bytes]], int]:
    """Return ([(uid, raw_rfc822)], new_watermark). Read-only."""
    out, highest = [], watermark
    with imaplib.IMAP4_SSL(cfg["host"], cfg["port"],
                           timeout=cfg.get("timeout", 30.0)) as imap:
        imap.login(cfg["user"], cfg["password"])
        imap.select(cfg.get("mailbox", "INBOX"), readonly=True)
        typ, data = imap.uid("SEARCH", None,
                             "UID", f"{watermark + 1}:*")
        if typ != "OK" or not data or not data[0]:
            return out, watermark
        uids = [int(u) for u in data[0].split()
                if int(u) > watermark][:limit]
        for uid in uids:
            typ, parts = imap.uid(
                "FETCH", str(uid), "(BODY.PEEK[])")
            if typ != "OK" or not parts or not parts[0]:
                continue
            raw = parts[0][1]
            if raw:
                out.append((uid, raw))
                highest = max(highest, uid)
    return out, highest
