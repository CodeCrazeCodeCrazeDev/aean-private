"""Ingest real outreach replies into a venture ledger.

Gate-1 exit needs preregistered predictions compared to real
observations. The operator sends the drafts by hand; this script turns
the pasted results into typed evidence + outcome records, then prints
predicted-vs-realized per preregistered metric. Nothing here contacts
anyone -- the replies already exist; this only records them.

Reply file format (one reply per line, '#' comments skipped):

    source_id | verbatim or summary | lost_work=yes|no|unclear

source_id defaults to outreach-<n>; lost_work defaults to unclear.
'sends' is declared by the operator (the ledger cannot know how many
messages actually left their account). Replies already ingested
(same source_id) are skipped, so a re-run only appends new ones.

    PYTHONPATH=. python scripts/ingest_replies.py \
        --venture reply-time --dir data/ventures \
        --sends 20 --replies replies.txt \
        --observed-at 2026-11-08 --known-at 2026-11-08
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

# preregistered outreach metrics and their proposal ids in the ledger;
# auto-detected below rather than hardcoded
REPLY_METRIC = "reply_rate"
LOST_METRIC = "lost_work_self_report_rate"


def parse_replies(path):
    out = []
    for i, line in enumerate(open(path, encoding="utf-8"), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        rec = {"source_id": parts[0] if len(parts) > 1 else
               f"outreach-{i}",
               "claim": parts[0] if len(parts) == 1 else parts[1],
               "lost_work": "unclear"}
        for p in parts:
            if p.startswith("lost_work="):
                rec["lost_work"] = p.split("=", 1)[1]
        if rec["lost_work"] not in ("yes", "no", "unclear"):
            raise ValueError(f"line {i}: lost_work must be "
                             "yes|no|unclear")
        out.append(rec)
    return out


def proposals(ws):
    return [e for e in ws.events if e["kind"] == "proposal"]


def latest_metric_proposal(ws, metric):
    cand = [p for p in proposals(ws) if p.get("metric") == metric]
    return cand[-1] if cand else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--venture", required=True)
    ap.add_argument("--dir", default="data/ventures")
    ap.add_argument("--sends", type=int, required=True,
                    help="messages the operator actually sent")
    ap.add_argument("--replies", required=True)
    ap.add_argument("--observed-at", required=True, help="YYYY-MM-DD")
    ap.add_argument("--known-at", required=True, help="YYYY-MM-DD")
    ap.add_argument("--basis", default="reported_by_source",
                    choices=["observed", "reported_by_source",
                             "inferred"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    from aean.memory import VentureWorkspace
    from ops.ledger_read import VID_RE
    if not VID_RE.match(args.venture or ""):
        raise SystemExit(f"invalid venture id: {args.venture!r}")
    ws = VentureWorkspace(
        os.path.join(args.dir, f"{args.venture}.jsonl"),
        venture_id=args.venture)

    replies = parse_replies(args.replies)
    already = {e.get("source_id") for e in ws.events
               if e["kind"] == "evidence"}
    new = [r for r in replies if r["source_id"] not in already]
    skipped = len(replies) - len(new)

    if args.sends < 1 or len(replies) > args.sends:
        raise SystemExit(f"sends={args.sends} inconsistent with "
                         f"{len(replies)} replies")

    appended = []
    if not args.dry_run:
        for r in new:
            appended.append(ws.add_evidence(
                f"{r['source_id']} replied: {r['claim']}",
                r["source_id"], args.observed_at, args.known_at,
                args.basis))

    coded_yes = sum(r["lost_work"] == "yes" for r in replies)
    coded_no = sum(r["lost_work"] == "no" for r in replies)
    coded_unclear = sum(r["lost_work"] == "unclear" for r in replies)
    denom = coded_yes + coded_no
    realized = {
        REPLY_METRIC: round(len(replies) / args.sends, 4),
        LOST_METRIC: (round(coded_yes / denom, 4)
                      if denom else None),
    }

    rows = []
    for metric, value in realized.items():
        prop = latest_metric_proposal(ws, metric)
        if prop is None:
            rows.append({"metric": metric, "realized": value,
                         "predicted": None,
                         "note": "no preregistered proposal found"})
            continue
        delta = (round(value - prop["predicted_value"], 4)
                 if value is not None else None)
        row = {"metric": metric, "proposal_id": prop["id"],
               "predicted": prop["predicted_value"],
               "realized": value, "delta": delta}
        if value is not None and not args.dry_run:
            sid = f"{args.venture}-ingest-{args.observed_at}"
            dupe = any(
                e.get("kind") == "outcomes"
                and e.get("proposal_id") == prop["id"]
                and e.get("source_id") == sid
                and metric in (e.get("metrics") or {})
                for e in ws.events)
            if dupe:
                row["note"] = "outcome already recorded for this source"
            else:
                try:
                    out = ws.record_outcomes(
                        prop["id"], {metric: value}, sid,
                        args.observed_at, args.known_at)
                    row["outcome_event"] = out["id"]
                except ValueError as e:
                    row["outcome_error"] = str(e)
        rows.append(row)

    report = {
        "venture": args.venture, "sends_declared": args.sends,
        "replies_total": len(replies), "replies_new": len(new),
        "replies_already_ingested": skipped,
        "lost_work_coded": {"yes": coded_yes, "no": coded_no,
                            "unclear": coded_unclear},
        "metrics": rows, "dry_run": args.dry_run,
        "note": "outcome rows without outcome_event were compared "
                "but not recorded (see outcome_error)",
    }
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    main()
