"""validation-reply-ingest-v1 -- operator-coded aean-beta reply evidence.

Turns de-identified reply summaries into append-only venture-ledger
evidence compatible with data/ventures/aean-beta-metrics.json. The
operator, not the model, codes problem confirmation, pilot interest,
interview completion and commitment strength. This script records no
payment, sends no message, closes no metric and grants no authority.

Input is a pipe-delimited private file, one reply per line:

    r001 | deidentified summary | contact=c01 | problem=yes | pilot=unclear | interview=no | commitment=none

problem/pilot/interview accept yes, no or unclear. commitment accepts
none, verbal_interest, scheduled_paid_start, deposit_commitment,
payment_commitment or unclear. Optional key=value fields: amount=29,
currency=USD, workaround=..., cost_time=..., notes=...,
observed_at=YYYY-MM-DD. A row-level observed_at is the operator-coded
reply date and overrides the batch --observed-at for that row. Text
fields must be de-identified and are capped before they enter the
committed ledger. A first-time contact alias must already have a sent
send_completed receipt; dry-run or superseded sends do not qualify, and
a row observed before the contact's first active send is rejected. Use
a fresh source-id and --correct to supersede an earlier coding for the
same contact.

    python scripts/ingest_validation_replies.py --venture aean-beta \
        --replies data/private/validation-replies.txt --dry-run
"""

import argparse
import json
import math
import os
import re
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from aean.memory import VentureWorkspace  # noqa: E402
from ops import metrics  # noqa: E402

PROTOCOL_ID = "validation-reply-ingest-v1"
CODE_VALUES = {"yes": True, "no": False, "unclear": "unclear"}
COMMITMENTS = {"none", "verbal_interest", "scheduled_paid_start",
               "deposit_commitment", "payment_commitment", "unclear"}
TEXT_KEYS = {"workaround": 160, "cost_time": 160, "notes": 280}
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)(?!\d)")
ALIAS_RE = re.compile(r"^[A-Za-z0-9_-]{2,40}$")


class ReplyInputError(ValueError):
    pass


def _clean_text(value: str, key: str, limit: int) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    if len(value) > limit:
        raise ReplyInputError(f"{key} exceeds {limit} characters")
    if EMAIL_RE.search(value):
        raise ReplyInputError(f"{key} contains an email address")
    if PHONE_RE.search(value):
        raise ReplyInputError(f"{key} contains a phone-like number")
    return value


def _code(value: str, key: str, line_no: int):
    value = value.strip().lower()
    if value not in CODE_VALUES:
        raise ReplyInputError(
            f"line {line_no}: {key} must be yes|no|unclear")
    return CODE_VALUES[value]


def parse_replies(path: str) -> list[dict]:
    out = []
    with open(path, encoding="utf-8-sig") as handle:
        for line_no, raw in enumerate(handle, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split("|")]
            if len(parts) < 2 or not parts[0] or not parts[1]:
                raise ReplyInputError(
                    f"line {line_no}: needs source-id | summary")
            source_id = _clean_text(parts[0], "source_id", 120)
            if not re.fullmatch(r"\S+", source_id):
                raise ReplyInputError(
                    f"line {line_no}: source_id must not contain whitespace")
            rec = {
                "line": line_no,
                "source_id": source_id,
                "summary": _clean_text(parts[1], "summary", 280),
                "contact_alias": None,
                "problem_confirmed": "unclear",
                "pilot_optin": "unclear",
                "interview_completed": "unclear",
                "commitment_type": "unclear",
                "amount": None,
                "currency": None,
                "workaround": "",
                "cost_time": "",
                "notes": "",
                "observed_at": None,
            }
            for part in parts[2:]:
                if "=" not in part:
                    raise ReplyInputError(
                        f"line {line_no}: expected key=value, got {part!r}")
                key, value = part.split("=", 1)
                key = key.strip().lower()
                value = value.strip()
                if key in ("contact", "alias", "to"):
                    if not ALIAS_RE.match(value) or EMAIL_RE.search(value):
                        raise ReplyInputError(
                            f"line {line_no}: contact must be an alias")
                    rec["contact_alias"] = value
                elif key in ("problem", "problem_confirmed"):
                    rec["problem_confirmed"] = _code(
                        value, "problem", line_no)
                elif key in ("pilot", "pilot_optin"):
                    rec["pilot_optin"] = _code(value, "pilot", line_no)
                elif key in ("interview", "interview_completed"):
                    rec["interview_completed"] = _code(
                        value, "interview", line_no)
                elif key in ("commitment", "commitment_type"):
                    value = value.lower()
                    if value not in COMMITMENTS:
                        raise ReplyInputError(
                            f"line {line_no}: unknown commitment {value!r}")
                    rec["commitment_type"] = value
                elif key == "amount":
                    try:
                        amount = float(value)
                    except ValueError as exc:
                        raise ReplyInputError(
                            f"line {line_no}: amount must be numeric") from exc
                    if amount < 0 or not math.isfinite(amount):
                        raise ReplyInputError(
                            f"line {line_no}: amount must be finite and non-negative")
                    rec["amount"] = amount
                elif key == "currency":
                    if not re.fullmatch(r"[A-Z]{3}", value):
                        raise ReplyInputError(
                            f"line {line_no}: currency must be a 3-letter code")
                    rec["currency"] = value
                elif key in ("observed", "observed_at", "reply_date"):
                    try:
                        date.fromisoformat(value)
                    except ValueError as exc:
                        raise ReplyInputError(
                            f"line {line_no}: observed_at must be an ISO date") from exc
                    rec["observed_at"] = value
                elif key in TEXT_KEYS:
                    rec[key] = _clean_text(value, key, TEXT_KEYS[key])
                elif key:
                    raise ReplyInputError(
                        f"line {line_no}: unknown key {key!r}")
            if rec["contact_alias"] is None:
                raise ReplyInputError(
                    f"line {line_no}: contact=<alias> is required")
            if (rec["amount"] is None) != (rec["currency"] is None):
                raise ReplyInputError(
                    f"line {line_no}: amount and currency must appear together")
            out.append(rec)
    return out


def _input_day(value, label: str):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ReplyInputError(f"{label} must be an ISO date") from exc


def _iso_day_or_none(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _entry(value, basis: str, known_at: str, source_id: str) -> dict:
    return {"value": value, "basis": basis, "known_at": known_at,
            "source_id": source_id}


def evidence_fields(rec: dict, known_at: str,
                    supersedes: str | None = None) -> dict:
    src = rec["source_id"]
    fields = {
        "reply_class": _entry("human", "observed", known_at, src),
        "to_alias": _entry(rec["contact_alias"], "observed", known_at, src),
        "problem_confirmed": _entry(
            rec["problem_confirmed"], "inferred", known_at, src),
        "pilot_optin": _entry(
            rec["pilot_optin"], "inferred", known_at, src),
        "interview_completed": _entry(
            rec["interview_completed"], "observed", known_at, src),
        "commitment_type": _entry(
            rec["commitment_type"], "inferred", known_at, src),
        "observed_time_basis": _entry(
            "row_observed_at" if rec.get("observed_at") else
            "batch_observed_at", "reported_by_source", known_at, src),
    }
    if rec["amount"] is not None:
        fields["commitment_amount"] = _entry(
            rec["amount"], "reported_by_source", known_at, src)
        fields["commitment_currency"] = _entry(
            rec["currency"], "reported_by_source", known_at, src)
    for key in TEXT_KEYS:
        if rec[key]:
            fields[key] = _entry(
                rec[key], "reported_by_source", known_at, src)
    if supersedes:
        fields["supersedes"] = _entry(
            supersedes, "observed", known_at, src)
    return fields


def _inside(path: str, root: str) -> bool:
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except ValueError:
        return False


def _reply_evidence(ws: VentureWorkspace) -> list[dict]:
    superseded = metrics.superseded_ids(ws.events)
    return [e for e in ws.events if e.get("kind") == "evidence"
            and e.get("id") not in superseded
            and ((e.get("fields") or {}).get("reply_class") or {})
            .get("value") == "human"]


def _sent_alias_days(ws: VentureWorkspace) -> dict[str, date]:
    """Earliest real-send date by alias; corrected sends do not qualify."""
    superseded = metrics.superseded_ids(ws.events)
    out = {}
    for event in ws.events:
        if (event.get("kind") != "evidence"
                or event.get("id") in superseded):
            continue
        fields = event.get("fields") or {}
        sent = (fields.get("send_completed") or {}).get("value")
        if sent != "sent":
            continue
        alias = (fields.get("to_alias") or {}).get("value")
        day = _iso_day_or_none(event.get("observed_at"))
        if not isinstance(alias, str) or day is None:
            continue
        out[alias] = min(day, out.get(alias, day))
    return out


def ingest(ws: VentureWorkspace, replies: list[dict], observed_at: str,
           known_at: str, correct: bool = False,
           dry_run: bool = False) -> dict:
    known_day = _input_day(known_at, "known_at")
    batch_observed_day = _input_day(observed_at, "observed_at")
    if batch_observed_day > known_day:
        raise ReplyInputError("observed_at cannot exceed known_at")
    if known_day > date.today():
        raise ReplyInputError("known_at cannot be in the future")
    existing_sources = {e.get("source_id") for e in ws.events
                        if e.get("kind") == "evidence"}
    replies_by_alias = {}
    for e in _reply_evidence(ws):
        alias = ((e.get("fields") or {}).get("to_alias") or {}).get("value")
        if alias:
            replies_by_alias.setdefault(alias, []).append(e)
    ambiguous_aliases = {alias for alias, evidence in replies_by_alias.items()
                         if len(evidence) > 1}
    existing_by_alias = {alias: evidence[-1]
                         for alias, evidence in replies_by_alias.items()
                         if len(evidence) == 1}
    sent_days = _sent_alias_days(ws)
    for rec in replies:
        row_day = _input_day(rec.get("observed_at") or observed_at,
                             "observed_at")
        if row_day > known_day:
            raise ReplyInputError(
                "row observed_at cannot exceed known_at")
        first_send_day = sent_days.get(rec["contact_alias"])
        if first_send_day is not None and row_day < first_send_day:
            raise ReplyInputError(
                "row observed_at cannot precede the contact's first "
                "sent evidence")
    appended, skipped, rows = [], [], []
    seen_sources, seen_aliases = set(), set()
    for rec in replies:
        alias = rec["contact_alias"]
        prior = existing_by_alias.get(alias)
        if alias in ambiguous_aliases:
            skipped.append({"source_id": rec["source_id"],
                            "contact_alias": alias,
                            "reason": "multiple active reply evidence rows; "
                                      "manual reconciliation required"})
            continue
        if alias not in sent_days and prior is None:
            skipped.append({"source_id": rec["source_id"],
                            "contact_alias": alias,
                            "reason": "contact has no sent send_completed "
                                      "evidence"})
            continue
        if rec["source_id"] in existing_sources or rec["source_id"] in seen_sources:
            skipped.append({"source_id": rec["source_id"],
                            "reason": "duplicate source_id"})
            continue
        if alias in seen_aliases or (prior is not None and not correct):
            skipped.append({"source_id": rec["source_id"],
                            "contact_alias": alias,
                            "reason": "contact already has reply evidence; "
                                      "use --correct with a fresh source_id"})
            continue
        supersedes = prior["id"] if prior is not None else None
        fields = evidence_fields(rec, known_at, supersedes=supersedes)
        row_observed_at = rec.get("observed_at") or observed_at
        claim = (f"Validation reply from {alias}: {rec['summary']}")
        event = None
        if not dry_run:
            event = ws.add_evidence(
                claim, rec["source_id"], row_observed_at, known_at,
                basis="reported_by_source", fields=fields)
            appended.append({"id": event["id"],
                             "source_id": rec["source_id"],
                             "contact_alias": alias,
                             "supersedes": supersedes})
            existing_sources.add(rec["source_id"])
            existing_by_alias[alias] = event
        seen_sources.add(rec["source_id"])
        seen_aliases.add(alias)
        rows.append(markdown_row(rec))
    return {"appended": appended, "skipped": skipped,
            "pack_rows": rows,
            "payment_recorded": False,
            "financial_receipt": False}


def markdown_row(rec: dict) -> str:
    def yn(value):
        return {True: "yes", False: "no"}.get(value, "unclear")
    amount = ""
    if rec["amount"] is not None:
        amount = f" {rec['currency']} {rec['amount']:g}"
    commitment = rec["commitment_type"] + amount
    notes = rec["notes"] or rec["summary"]
    cells = [rec["contact_alias"], "yes", yn(rec["interview_completed"]),
             yn(rec["problem_confirmed"]), rec["workaround"],
             rec["cost_time"], yn(rec["pilot_optin"]), commitment, notes]
    return "| " + " | ".join(cells) + " |"


def metric_preview(ws: VentureWorkspace, registry_path: str) -> list[dict]:
    if not os.path.exists(registry_path):
        return []
    out = []
    for spec in metrics.load_registry(registry_path):
        if spec.get("id") not in ("reply_rate", "problem_confirm_rate",
                                  "pilot_optin_rate"):
            continue
        comp = metrics.compute(ws.events, spec)
        out.append({"id": spec["id"], "k": comp["k"], "n": comp["n"],
                    "value": comp["value"],
                    "underpowered": comp["underpowered"],
                    "denominator_missing": comp["denominator_missing"]})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--venture", default="aean-beta")
    ap.add_argument("--dir", default="data/ventures")
    ap.add_argument("--private-dir", default="data/private")
    ap.add_argument("--replies", required=True)
    ap.add_argument("--observed-at", default=date.today().isoformat())
    ap.add_argument("--known-at", default=date.today().isoformat())
    ap.add_argument("--correct", action="store_true",
                    help="permit a fresh source_id to supersede the prior "
                         "reply evidence for the same contact alias")
    ap.add_argument("--allow-external-input", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    if not args.allow_external_input and not _inside(
            args.replies, args.private_dir):
        print(json.dumps({
            "error": "reply file must live under --private-dir by default",
            "replies": args.replies, "private_dir": args.private_dir},
            indent=1, sort_keys=True))
        return 2
    try:
        replies = parse_replies(args.replies)
    except (OSError, ReplyInputError) as exc:
        print(json.dumps({"error": str(exc)}, indent=1, sort_keys=True))
        return 2

    from ops.ledger_read import VID_RE
    if not VID_RE.match(args.venture or ""):
        print(json.dumps(
            {"error": f"invalid venture id: {args.venture!r}"},
            indent=1, sort_keys=True))
        return 2
    ledger = os.path.join(args.dir, f"{args.venture}.jsonl")
    if not os.path.exists(ledger):
        print(json.dumps({"error": f"venture ledger missing: {ledger}"},
                         indent=1, sort_keys=True))
        return 2
    tmp = None
    if args.dry_run:
        tmp = tempfile.TemporaryDirectory()
        preview_ledger = os.path.join(tmp.name, f"{args.venture}.jsonl")
        shutil.copyfile(ledger, preview_ledger)
        ws = VentureWorkspace(preview_ledger, venture_id=args.venture)
    else:
        ws = VentureWorkspace(ledger, venture_id=args.venture)
    result = ingest(ws, replies, args.observed_at, args.known_at,
                    correct=args.correct, dry_run=False)
    result.update({
        "protocol_id": PROTOCOL_ID,
        "venture": args.venture,
        "input_rows": len(replies),
        "dry_run": args.dry_run,
        "writes_enabled": not args.dry_run,
        "mutates_ledger": bool(result["appended"]) and not args.dry_run,
        "preview_events_are_hypothetical": args.dry_run,
        "authorizes": False,
        "metric_preview": metric_preview(
            ws, os.path.join(args.dir, f"{args.venture}-metrics.json")),
        "note": "operator-coded reply evidence only; commitment fields "
                "are not payment records",
    })
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
