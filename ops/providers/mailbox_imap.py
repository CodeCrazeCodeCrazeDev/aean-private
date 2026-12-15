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
import re
from datetime import datetime, timedelta, timezone

_INTERNALDATE_RE = re.compile(
    r'INTERNALDATE\s+"([^"\r\n]+)"', re.IGNORECASE)
_IMAP_DATE_RE = re.compile(
    r"^(\d{1,2})-([A-Za-z]{3})-(\d{4}) "
    r"(\d{2}):(\d{2}):(\d{2}) ([+-])(\d{2})(\d{2})$")
_MONTHS = {name: index + 1 for index, name in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun",
     "jul", "aug", "sep", "oct", "nov", "dec"))}


def parse_internaldate(header: bytes | str | None) -> tuple[str | None, str]:
    """Parse an IMAP INTERNALDATE response fragment to (UTC day, status).

    The timestamp is server-reported metadata, not sender-controlled and
    not independently observed truth. Missing and malformed values are
    distinguished so the evidence writer can disclose the fallback.
    """
    if header is None:
        return None, "missing"
    text = (header.decode("ascii", "replace")
            if isinstance(header, bytes) else str(header))
    match = _INTERNALDATE_RE.search(text)
    if not match:
        return None, "missing"
    raw = match.group(1).strip()
    parts = _IMAP_DATE_RE.match(raw)
    if not parts:
        return None, "invalid"
    day, mon, year, hour, minute, second, sign, zh, zm = parts.groups()
    month = _MONTHS.get(mon.lower())
    if month is None:
        return None, "invalid"
    try:
        direction = 1 if sign == "+" else -1
        offset = timedelta(hours=int(zh), minutes=int(zm)) * direction
        stamp = datetime(int(year), month, int(day), int(hour),
                         int(minute), int(second),
                         tzinfo=timezone(offset))
        return (stamp.astimezone(timezone.utc).date().isoformat(),
                "valid")
    except (OverflowError, OSError, ValueError):
        return None, "invalid"


def _fetch_arrival_meta(parts, raw: bytes) -> dict:
    """Extract INTERNALDATE metadata from the FETCH response header.

    The raw message body may itself contain the string INTERNALDATE, so
    only the tuple header associated with the BODY payload is parsed.
    """
    header = None
    for part in parts or []:
        if (isinstance(part, tuple) and len(part) >= 2
                and part[1] is raw):
            header = part[0]
            break
    day, status = parse_internaldate(header)
    return {"arrival_day": day, "arrival_status": status}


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
              limit: int = 50,
              diagnostics: dict | None = None,
              ) -> tuple[list[tuple[int, bytes, dict]], int]:
    """Return ([(uid, raw_rfc822, arrival_meta)], new_watermark).

    Read-only: BODY.PEEK does not mark messages read. arrival_meta is
    server-reported INTERNALDATE provenance, never sender Date data. If a
    UID fetch fails or returns malformed bytes, the batch stops there so
    the watermark cannot silently skip that UID while later mail succeeds;
    the failed UID is retried on a later poll. When supplied, diagnostics
    receives stalled_uid/stall_reason for that fail-closed stop, or
    stalled_source/stall_reason when SEARCH itself fails or is malformed.
    """
    out, highest = [], watermark
    if diagnostics is not None:
        diagnostics.pop("stalled_uid", None)
        diagnostics.pop("stalled_source", None)
        diagnostics.pop("stall_reason", None)
    with imaplib.IMAP4_SSL(cfg["host"], cfg["port"],
                           timeout=cfg.get("timeout", 30.0)) as imap:
        imap.login(cfg["user"], cfg["password"])
        imap.select(cfg.get("mailbox", "INBOX"), readonly=True)
        typ, data = imap.uid("SEARCH", None,
                             "UID", f"{watermark + 1}:*")
        if typ != "OK":
            if diagnostics is not None:
                diagnostics["stalled_source"] = "imap:search"
                diagnostics["stall_reason"] = "search_failed"
            return out, watermark
        if (not isinstance(data, (list, tuple)) or not data
                or not isinstance(data[0], bytes)):
            if diagnostics is not None:
                diagnostics["stalled_source"] = "imap:search"
                diagnostics["stall_reason"] = (
                    "malformed_search_response")
            return out, watermark
        if not data[0]:
            return out, watermark
        uids = []
        parsed_tokens = 0
        for token in data[0].split():
            try:
                uid = int(token)
                parsed_tokens += 1
            except (TypeError, ValueError):
                continue
            if uid > watermark:
                uids.append(uid)
        if parsed_tokens == 0:
            if diagnostics is not None:
                diagnostics["stalled_source"] = "imap:search"
                diagnostics["stall_reason"] = (
                    "malformed_search_response")
            return out, watermark
        for uid in sorted(set(uids))[:limit]:
            typ, parts = imap.uid(
                "FETCH", str(uid), "(INTERNALDATE BODY.PEEK[])")
            if typ != "OK" or not parts or not parts[0]:
                if diagnostics is not None:
                    diagnostics["stalled_uid"] = uid
                    diagnostics["stall_reason"] = "fetch_failed"
                break
            first = parts[0]
            if (not isinstance(first, tuple) or len(first) < 2
                    or not isinstance(first[1], bytes) or not first[1]):
                if diagnostics is not None:
                    diagnostics["stalled_uid"] = uid
                    diagnostics["stall_reason"] = (
                        "malformed_fetch_response")
                break
            raw = first[1]
            try:
                meta = _fetch_arrival_meta(parts, raw)
            except (OverflowError, OSError, TypeError, ValueError):
                meta = {"arrival_day": None, "arrival_status": "invalid"}
            out.append((uid, raw, meta))
            highest = max(highest, uid)
    return out, highest
