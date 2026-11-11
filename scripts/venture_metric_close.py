"""venture-metric-close-v1 -- close a preregistered outreach metric.

When the operator has logged sends and replies per the venture
checklist, the metric is pure arithmetic over the ledger. This script
computes it, and appends a hash-chained `result` record via
VentureWorkspace.record_result -- the same path `venture_cycle result`
uses, with provenance naming the counted evidence ids.

Classification stays with the operator: `reply_rate` is mechanical
(send/reply counts); `lost_work_self_report_rate` requires the operator
to name which reply ids self-report lost work (--yes). The agent never
codes reply content.

Usage:
    PYTHONPATH=. python scripts/venture_metric_close.py \
        --venture reply-time --metric reply_rate \
        --observed-at YYYY-MM-DD --known-at YYYY-MM-DD

    PYTHONPATH=. python scripts/venture_metric_close.py \
        --venture reply-time --metric lost_work_self_report_rate \
        --yes outreach-3 outreach-7 --observed-at ... --known-at ...
"""

import argparse
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aean.memory import VentureWorkspace  # noqa: E402
from ops.metrics import record_close  # noqa: E402

SEND_RE = re.compile(r"^outreach-(\d+)-send$")
REPLY_RE = re.compile(r"^outreach-(\d+)(?:-reply)?$")


def outreach_events(recs):
    sends, replies = {}, {}
    for r in recs:
        if r["kind"] != "evidence":
            continue
        sid = r.get("source_id", "")
        m = SEND_RE.match(sid)
        if m:
            sends[m.group(1)] = r
        else:
            m = REPLY_RE.match(sid)
            if m:
                replies[m.group(1)] = r
    return sends, replies


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--metric", required=True,
                    choices=["reply_rate", "lost_work_self_report_rate"])
    ap.add_argument("--yes", nargs="*", default=[],
                    help="reply ids (outreach-N) the operator codes as "
                         "self-reporting lost work")
    ap.add_argument("--observed-at", default=str(date.today()))
    ap.add_argument("--known-at", default=str(date.today()))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    path = f"data/ventures/{args.venture}.jsonl"
    ws = VentureWorkspace(path, venture_id=args.venture)
    recs = [json.loads(l) for l in open(path, encoding="utf-8")
            if l.strip()]

    prop = next((r for r in recs
                 if r["kind"] == "proposal"
                 and r["metric"] == args.metric), None)
    if not prop:
        sys.exit(f"no proposal with metric {args.metric}")
    if any(r["kind"] == "result" and r["proposal_id"] == prop["id"]
           for r in recs):
        sys.exit(f"result already recorded for {prop['id']}")

    sends, replies = outreach_events(recs)
    if args.metric == "reply_rate":
        if not sends:
            sys.exit("no outreach-N-send evidence records found")
        k, n = len(replies), len(sends)
        provenance = (f"{k} replies / {n} sends from ledger "
                      f"outreach-* records: sends "
                      f"{sorted(sends, key=int)}, replies "
                      f"{sorted(replies, key=int)}")
    else:
        if not replies:
            sys.exit("no outreach-N reply records found")
        yes = set(i.split("-", 1)[-1] for i in args.yes)
        bad = yes - set(replies)
        if bad:
            sys.exit(f"--yes ids not found among replies: {sorted(bad)}")
        k, n = len(yes), len(replies)
        provenance = (f"operator-coded {k}/{n} replies as "
                      f"lost-work self-reports: yes "
                      f"{sorted(yes, key=int)} of replies "
                      f"{sorted(replies, key=int)}")

    value = k / n
    pred = prop.get("predicted_value")
    print(json.dumps({
        "proposal": prop["id"], "metric": args.metric,
        "k": k, "n": n, "value": value,
        "preregistered_prediction": pred,
        "abs_error": abs(value - pred) if pred is not None else None,
        "provenance": provenance,
        "dry_run": args.dry_run}, indent=1))
    if args.dry_run:
        return
    out = record_close(ws, prop["id"], value,
                       source_id="metric-close:" + provenance[:180],
                       observed_at=args.observed_at,
                       known_at=args.known_at)
    if out["status"] != "closed":
        sys.exit(f"close blocked: {out.get('reason')}")
    print(f"[result] {out['result_id']} -> proposal {prop['id']} "
          f"(hash-chained)")


if __name__ == "__main__":
    main()
