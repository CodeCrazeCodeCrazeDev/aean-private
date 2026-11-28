"""SMTP send provider (email-smtp-v1) — kind 'email_send'.

Dry-run by default: with no ctx["smtp"] config the provider writes the
exact approved message to ``data/private/outbox/*.eml`` and reports
dry_run=True. Live sending needs ctx["smtp"] (host/port/user/password
from env, STARTTLS) AND runs only inside an approved pending item —
this module itself never checks authority; the approvals executor is
the only caller and it binds the item.

Post-DATA ambiguity: if the connection dies after DATA completes we
do NOT retry — the receipt says 'unknown' and the operator reconciles,
because retrying an accepted-but-unacked send duplicates mail.
"""
from __future__ import annotations

import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid


def smtp_config_from_env() -> dict | None:
    host = os.environ.get("AEAN_SMTP_HOST")
    if not host:
        return None
    return {"host": host,
            "port": int(os.environ.get("AEAN_SMTP_PORT", "587")),
            "user": os.environ.get("AEAN_SMTP_USER", ""),
            "password": os.environ.get("AEAN_SMTP_PASS", ""),
            "from_addr": os.environ.get(
                "AEAN_FROM", os.environ.get("AEAN_SMTP_USER", "")),
            "timeout": 30.0}


def _build_message(payload: dict, to_email: str,
                   from_addr: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to_email
    msg["Subject"] = payload["subject"]
    msg["Date"] = formatdate(timeval=None, localtime=False, usegmt=True)
    msg["Message-ID"] = make_msgid("aean-beta")
    if payload.get("in_reply_to"):
        msg["In-Reply-To"] = payload["in_reply_to"]
        msg["References"] = payload["in_reply_to"]
    msg["List-Unsubscribe"] = (
        f"<mailto:{from_addr}?subject=STOP%20{payload['to_alias']}>")
    msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    msg.set_content(payload["body"])
    return msg


def send_email(payload: dict, ctx: dict) -> dict:
    """Provider fn for kind 'email_send'.
    ctx keys: contact_book (required), smtp (dict|None),
              outbox (dir for dry-run), private_dir (send_guard note).
    """
    book = ctx.get("contact_book")
    if book is None:
        raise ValueError("send_email needs ctx['contact_book']")
    alias = payload["to_alias"]
    to_email = book.resolve_email(alias)
    if to_email is None:
        return {"status": "failed", "reason": "alias not in book",
                "to_alias": alias}
    elig = book.eligibility(alias)
    if not elig["ok"]:
        return {"status": "failed",
                "reason": f"suppressed/ineligible: {elig['reason']}",
                "to_alias": alias}
    smtp = ctx.get("smtp")
    domain = to_email.rpartition("@")[2].lower().rstrip(".")
    if smtp is not None and (
        domain.split(".")[-1] in {"example", "test", "invalid", "localhost"}
        or ".".join(domain.split(".")[-2:]) in {
            "example.com", "example.net", "example.org"
        }
    ):
        return {"status": "failed",
                "reason": "recipient uses a reserved test domain",
                "to_alias": alias, "sent": False}
    from_addr = (smtp or {}).get("from_addr") or \
        os.environ.get("AEAN_FROM") or "aean-beta@localhost"
    msg = _build_message(payload, to_email, from_addr)
    if smtp is None:
        outbox = ctx.get("outbox") or os.path.join(
            ctx.get("private_dir", "data/private"), "outbox")
        os.makedirs(outbox, exist_ok=True)
        path = os.path.join(
            outbox,
            f"{int(time.time())}-{alias}.eml")
        with open(path, "wb") as f:
            f.write(bytes(msg))
        return {"status": "completed", "dry_run": True, "eml": path,
                "to_alias": alias, "to_sha": payload.get("to_sha"),
                "cost": 0.0}
    try:
        with smtplib.SMTP(smtp["host"], smtp["port"],
                          timeout=smtp.get("timeout", 30.0)) as s:
            s.ehlo()
            s.starttls(context=ssl.create_default_context())
            s.ehlo()
            if smtp.get("user"):
                s.login(smtp["user"], smtp.get("password", ""))
            s.send_message(msg)
        sent = True
    except smtplib.SMTPResponseException as e:
        # post-DATA server-side ambiguity is possible at any response
        # stage >= DATA; refuse to guess
        return {"status": "unknown",
                "reason": f"smtp response {e.smtp_code}: "
                          f"{e.smtp_error!r} — reconcile before retry",
                "to_alias": alias}
    except (OSError, smtplib.SMTPException) as e:
        return {"status": "unknown",
                "reason": f"transport error {e!r} — reconcile "
                          "before retry", "to_alias": alias}
    finally:
        from . import send_guard
        if ctx.get("private_dir"):
            send_guard.note_send(ctx["private_dir"])
    return {"status": "completed", "dry_run": False,
            "message_id": msg["Message-ID"], "to_alias": alias,
            "to_sha": payload.get("to_sha"), "cost": 0.0,
            "sent": sent}
