"""Inbound mail processing (inbound-v1): classify, suppress, record.

Every inbound message is untrusted input. Flow per message:

  parse -> classify (bounce | auto | opt_out | human) ->
  sender check -> injection scan -> store raw privately ->
  typed effect (suppress contact / ledger evidence / quarantine)

Rules only — the model never sees raw inbound text; a human-classified
reply lands as ``reported_by_source`` ledger evidence with the alias
and a ≤280-char excerpt, while the verbatim body stays under
``data/private/``. Unknown senders and quarantined text never become
evidence claims about the person.
"""
from __future__ import annotations

import email
import email.policy
import hashlib
import os
import re
import time
from datetime import date

from aean.memory import file_lock, file_snapshot, fsync_dir
from .ledger_read import VID_RE

STOP_RE = re.compile(
    r"\b(stop|unsubscribe|opt[\s-]*out|remove me|do not contact|"
    r"don't contact|take me off)\b", re.I)
AUTO_HEADERS = ("auto-submitted", "x-autoreply", "x-autorespond",
                "precedence", "x-auto-response-suppress")
AUTO_VALUES = re.compile(
    r"auto[-_ ]?(repl(?:y|ied)|generated|notified)|bulk|list|junk|"
    r"^\s*(yes|on|true|1)\s*$", re.I)


def parse(raw: bytes):
    return email.message_from_bytes(
        raw, policy=email.policy.default)


def extract_text(msg) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if (part.get_content_type() == "text/plain"
                    and "attachment" not in
                    (part.get("Content-Disposition") or "")):
                try:
                    return part.get_content()
                except Exception:
                    try:
                        return part.get_payload(decode=True).decode(
                            "utf-8", "replace")
                    except Exception:
                        return ""
        return ""
    try:
        return msg.get_content()
    except Exception:
        payload = msg.get_payload(decode=True)
        return (payload or b"").decode("utf-8", "replace")


def classify(msg, text: str) -> str:
    ctype = msg.get_content_type()
    if (ctype == "multipart/report"
            and "delivery-status" in
            (msg.get_content_type() + str(msg.get_params()))
            or re.search(r"(mailer-daemon|postmaster)@",
                         str(msg.get("From", "")), re.I)
            or msg.get("Return-Path") == "<>"):
        return "bounce"
    for h in AUTO_HEADERS:
        v = msg.get(h)
        if v and AUTO_VALUES.search(str(v)):
            return "auto"
    if msg.get("Auto-Submitted") and str(
            msg["Auto-Submitted"]).lower() not in ("no",):
        return "auto"
    # opt-out only fires on a short human-looking message — a long
    # quoted thread containing the word 'unsubscribe' is not a request
    if len(text) < 600 and STOP_RE.search(text):
        return "opt_out"
    return "human"


def _store(private_dir: str, venture: str, sub: str,
           data: bytes | str, ext: str) -> str:
    sha = hashlib.sha256(
        data if isinstance(data, bytes)
        else data.encode()).hexdigest()
    if not VID_RE.match(venture or ""):
        raise ValueError(f"invalid venture id: {venture!r}")
    d = os.path.join(private_dir, sub, venture)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{int(time.time())}-{sha[:12]}{ext}")
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(path, mode, **({} if mode == "wb"
                             else {"encoding": "utf-8"})) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    fsync_dir(d)
    return path


PERMANENT_FAIL = re.compile(
    r"(failed permanently|does not exist|no such user|user unknown|"
    r"mailbox (not found|unavailable)|address rejected|"
    r"recipient address rejected|5\.1\.[0-9]|\b550\b)", re.I)
RECIPIENT_FIELD = re.compile(
    r"(?:Final-Recipient:\s*rfc822;\s*|failed permanently:?\s*\n?\s*)"
    r"([^\s<>()]+@[^\s<>()]+)", re.I)


def _failed_recipients(msg, text: str) -> list:
    """Bounced recipients whose failure is permanent (5.x / 'does not
    exist' class). DSN parts are authoritative; plain mailer-daemon
    text falls back to explicit recipient fields near a permanent
    marker. Transient (4.x / 'try again') never lands here — a soft
    bounce must not suppress a live address."""
    out = []
    for part in msg.walk():
        if part.get_content_type() != "message/delivery-status":
            continue
        blocks = part.get_payload()
        if not isinstance(blocks, list):
            continue
        for block in blocks[1:]:  # blocks[0] is per-message fields
            action = str(block.get("Action", "")).lower()
            status = str(block.get("Status", ""))
            fr = str(block.get("Final-Recipient", ""))
            addr = fr.split(";")[-1].strip()
            permanent = status.startswith("5.") or (
                "failed" in action and not status.startswith("4."))
            if addr and "@" in addr and permanent:
                out.append({"email": addr.lower(), "permanent": True})
    if not out and PERMANENT_FAIL.search(text):
        for addr in RECIPIENT_FIELD.findall(text):
            out.append({"email": addr.lower().rstrip(".,;"),
                        "permanent": True})
    return out


def _already_recorded(ws, source) -> bool:
    """A reprocessed message (re-dropped .eml, or an IMAP refetch after
    a crash between evidence append and watermark save) must not append
    a second reply/opt-out event for the same source — the evidence is
    idempotent on its mailbox source_id."""
    src = f"mailbox:{source}"
    return any(e.get("kind") == "evidence" and e.get("source_id") == src
               for e in ws.events)


def _arrival_provenance(ctx: dict) -> tuple[str, str, str, str]:
    """Return (observed_at, known_at, time_basis, time_basis_kind).

    Transport arrival metadata may improve observed_at, but known_at is
    always the day this process ingested the message. Sender-controlled
    Date headers are deliberately not consulted. Invalid or future
    transport dates fail closed to processing date with an explicit
    inferred basis rather than silently becoming evidence time.
    """
    known_day = today()
    transport = ctx.get("transport")
    arrival = ctx.get("arrival_at")
    valid_arrival = False
    if isinstance(arrival, str) and arrival:
        try:
            parsed = date.fromisoformat(arrival)
            valid_arrival = (parsed.isoformat() == arrival
                             and arrival <= known_day)
        except (TypeError, ValueError):
            valid_arrival = False
    future_arrival = False
    if isinstance(arrival, str) and arrival and not valid_arrival:
        try:
            parsed = date.fromisoformat(arrival)
            future_arrival = (parsed.isoformat() == arrival
                              and arrival > known_day)
        except (TypeError, ValueError):
            future_arrival = False
    if valid_arrival:
        return (arrival, known_day,
                ctx.get("arrival_time_basis") or "transport_arrival_date",
                "reported_by_source")

    if transport == "imap":
        if future_arrival:
            basis = "processing_date_fallback_future_imap_internaldate"
        elif arrival or ctx.get("arrival_time_error") == (
                "invalid_imap_internaldate"):
            basis = "processing_date_fallback_invalid_imap_internaldate"
        else:
            basis = "processing_date_fallback_missing_imap_internaldate"
    elif transport == "dropdir":
        basis = "dropdir_processing_date_original_arrival_unavailable"
    elif arrival:
        basis = "processing_date_fallback_invalid_transport_arrival_timestamp"
    else:
        basis = "processing_date_fallback_missing_transport_arrival_timestamp"
    return known_day, known_day, basis, "inferred"


def process(raw: bytes, ctx: dict) -> dict:
    """ctx: contact_book, ws (VentureWorkspace), controls (optional
    ops.controls.Controls for injection scan), private_dir, venture,
    uid (optional source ref). Returns a typed outcome dict."""
    book, ws = ctx["contact_book"], ctx["ws"]
    private_dir = ctx["private_dir"]
    venture = ctx["venture"]
    if not VID_RE.match(venture or ""):
        return {"action": "invalid_venture",
                "reason": f"invalid venture id: {venture!r}"}
    controls = ctx.get("controls")
    msg = parse(raw)
    text = extract_text(msg)
    kind = classify(msg, text)
    frm = email.utils.parseaddr(str(msg.get("From", "")))[1].lower()
    message_id = str(msg.get("Message-ID") or "").strip()
    source = (ctx.get("uid") or message_id
              or f"sha256:{hashlib.sha256(raw).hexdigest()[:16]}")
    raw_path = _store(private_dir, venture, "inbound-raw", raw, ".eml")
    observed_day, known_day, time_basis, time_basis_kind = \
        _arrival_provenance(ctx)
    time_basis_field = {
        "value": time_basis, "basis": time_basis_kind,
        "known_at": known_day, "source_id": f"mailbox:{source}"}

    out = {"kind": kind, "from": frm, "source": str(source),
           "raw": raw_path}

    if kind in ("bounce", "auto"):
        suppressed = []
        if kind == "bounce":
            for r in _failed_recipients(msg, text):
                addr = r["email"]
                sender = book.eligibility(addr)
                if not sender.get("ok"):
                    continue
                book.suppress(addr, "bounce",
                              detail=f"inbound {source}")
                suppressed.append(addr)
                if ws is not None and not _already_recorded(ws, source):
                    ws.add_evidence(
                        f"Hard bounce: send to {sender['alias']} "
                        "undeliverable — address suppressed",
                        f"mailbox:{source}", observed_day, known_day,
                        basis="observed",
                        fields={"reply_class": {
                            "value": "bounce", "basis": "observed",
                            "known_at": known_day,
                            "source_id": f"mailbox:{source}"},
                            "to_alias": {
                            "value": sender["alias"], "basis": "observed",
                            "known_at": known_day,
                            "source_id": f"mailbox:{source}"},
                            "observed_time_basis":
                            dict(time_basis_field)})
        out["action"] = "suppressed" if suppressed else "none"
        if suppressed:
            out["suppressed"] = suppressed
        return out

    sender = book.eligibility(frm) if frm else {"ok": False}
    if kind == "opt_out":
        known_contact = (sender.get("ok") or
                         sender.get("reason") == "suppressed")
        if frm and known_contact:
            book.suppress(frm, "opt_out",
                          detail=f"inbound {source}")
        if sender.get("ok") and ws is not None:
            if _already_recorded(ws, source):
                out["duplicate"] = True
            else:
                ws.add_evidence(
                    f"Opt-out received from {sender['alias']} — "
                    "address suppressed",
                    f"mailbox:{source}", observed_day, known_day,
                    basis="observed",
                    fields={"reply_class": {
                        "value": "opt_out", "basis": "observed",
                        "known_at": known_day,
                        "source_id": f"mailbox:{source}"},
                        "observed_time_basis": dict(time_basis_field)})
        out["action"] = "suppressed" if known_contact else "none"
        return out

    # human — but only if we know them
    if not sender.get("ok"):
        q = _store(private_dir, venture, "quarantine", raw, ".eml")
        out["action"] = "quarantined"
        out["reason"] = "unknown sender"
        out["path"] = q
        return out

    if controls is not None:
        scan = controls.scan_untrusted(text, f"mailbox:{sender['alias']}")
        if not scan["safe"]:
            q = _store(private_dir, venture, "quarantine", raw, ".eml")
            out["action"] = "quarantined"
            out["reason"] = f"injection scan tier={scan['tier']}"
            out["path"] = q
            return out

    excerpt = re.sub(r"\s+", " ", text).strip()[:280]
    _store(private_dir, venture, "inbound-text", text, ".txt")
    # the ledger is committed — the excerpt gets the same contact-aware
    # + pattern scrub the model-call path uses so a signature or quoted
    # header can't carry an address/phone into git. The verbatim text
    # stays under data/private/ untouched.
    from .redact import Redactor
    excerpt, _ = Redactor(book).scrub(excerpt)
    if ws is not None:
        if _already_recorded(ws, source):
            out["action"] = "duplicate"
        else:
            ws.add_evidence(
                f"Reply from {sender['alias']}: {excerpt}",
                f"mailbox:{source}", observed_day, known_day,
                basis="reported_by_source",
                fields={"reply_class": {
                    "value": "human", "basis": "observed",
                    "known_at": known_day,
                    "source_id": f"mailbox:{source}"},
                    "to_alias": {
                    "value": sender["alias"], "basis": "observed",
                    "known_at": known_day,
                    "source_id": f"mailbox:{source}"},
                    "observed_time_basis": dict(time_basis_field)})
            out["action"] = "evidence"
    else:
        out["action"] = "evidence"
    out["alias"] = sender["alias"]
    out["excerpt"] = excerpt
    return out


def today() -> str:
    return date.today().isoformat()


def poll_dropdir(ctx: dict) -> list[dict]:
    """Zero-config inbound: operator drops .eml files into
    <private_dir>/inbox/<venture>/. Processed files move to
    inbox-processed/."""
    if not VID_RE.match(ctx["venture"] or ""):
        return [{"kind": "error", "action": "invalid_venture",
                 "reason": f"invalid venture id: {ctx['venture']!r}"}]
    d = os.path.join(ctx["private_dir"], "inbox", ctx["venture"])
    if not os.path.isdir(d):
        return []
    done = os.path.join(ctx["private_dir"], "inbox-processed",
                        ctx["venture"])
    os.makedirs(done, exist_ok=True)
    out = []
    for name in sorted(os.listdir(d)):
        if not name.endswith(".eml"):
            continue
        src = os.path.join(d, name)
        raw = None
        try:
            raw = open(src, "rb").read()
            out.append(process(raw, {**ctx, "uid": f"drop:{name}",
                                     "transport": "dropdir"}))
        except Exception as exc:
            # One poison file must not wedge the drop-dir: record the
            # failure, quarantine the bytes, keep moving.
            rec = {"kind": "error", "action": "quarantined",
                   "reason": f"processing error: {type(exc).__name__}",
                   "source": f"drop:{name}"}
            if raw is not None:
                rec["path"] = _store(ctx["private_dir"], ctx["venture"],
                                     "quarantine", raw, ".eml")
            out.append(rec)
        try:
            os.replace(src, os.path.join(done, name))
        except OSError:
            pass  # file vanished mid-poll — nothing left to move
    return out


def poll_imap(ctx: dict) -> list[dict]:
    """Read-only IMAP poll. Requires ctx['op'] to hold a current
    mail_poll grant (kind 'mail_poll' approval) — checked here, not
    assumed. ctx adds: op, vid, imap (config), state_path."""
    if not VID_RE.match(ctx.get("venture") or ""):
        return [{"kind": "error", "action": "invalid_venture",
                 "reason": f"invalid venture id: {ctx.get('venture')!r}"}]
    op, vid = ctx["op"], ctx["vid"]
    op.require(vid, "mail_poll", 1, "inbound")
    cfg = ctx.get("imap")
    if cfg is None:
        return []
    from .providers.mailbox_imap import fetch_new
    state_path = ctx["state_path"]
    snap = file_snapshot(state_path)
    state = _load_state(state_path)
    diagnostics = {}
    msgs, watermark = fetch_new(cfg, state.get("watermark", 0),
                                diagnostics=diagnostics)
    out = []
    for msg in msgs:
        uid, raw = msg[:2]
        meta = msg[2] if len(msg) > 2 and isinstance(msg[2], dict) else {}
        status = meta.get("arrival_status", "missing")
        arrival_error = None
        if status == "invalid":
            arrival_error = "invalid_imap_internaldate"
        elif status == "missing":
            arrival_error = "missing_imap_internaldate"
        try:
            out.append(process(raw, {
                **ctx, "uid": f"imap:{uid}", "transport": "imap",
                "arrival_at": meta.get("arrival_day"),
                "arrival_time_basis": "imap_internaldate",
                "arrival_time_error": arrival_error}))
        except Exception as exc:
            # A crashy message must not wedge the watermark — an
            # unprocessed poison uid re-fetches the whole batch next
            # poll and re-appends every earlier message's evidence.
            rec = {"kind": "error", "action": "quarantined",
                   "reason": f"processing error: {type(exc).__name__}",
                   "source": f"imap:{uid}"}
            try:
                rec["path"] = _store(ctx["private_dir"], ctx["venture"],
                                     "quarantine", raw, ".eml")
            except Exception:
                pass  # outcome record still lands; raw stays unretryable
            out.append(rec)
    stalled_source = None
    retry_subject = "the mailbox search will be retried"
    if "stalled_uid" in diagnostics:
        stalled_source = f"imap:{diagnostics['stalled_uid']}"
        retry_subject = "the UID will be retried"
    elif "stalled_source" in diagnostics:
        stalled_source = diagnostics["stalled_source"]
    if stalled_source is not None:
        reason = diagnostics.get("stall_reason", "fetch_failed")
        out.append({"kind": "error", "action": "stalled",
                    "source": stalled_source,
                    "reason": f"{reason}; watermark kept at {watermark} "
                              f"and {retry_subject}"})
    state["watermark"] = watermark
    _save_state(state_path, state, expected=snap)
    return out


def _load_state(path: str) -> dict:
    import json
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _save_state(path: str, state: dict,
                expected: bytes | None = "__sentinel__"):
    import json
    os.makedirs(os.path.dirname(os.path.abspath(path)),
                exist_ok=True)
    with file_lock(path):
        if expected != "__sentinel__" and \
                file_snapshot(path) != expected:
            raise RuntimeError(
                "imap state changed on disk since read — retry poll")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        fsync_dir(os.path.dirname(os.path.abspath(path)))
