"""Find possible public interview contacts and write a private review CSV."""
import argparse
import csv
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ops.contacts import ContactBook
from ops.kernel import Operator
from ops.outreach import discover
from ops.public_web import PublicWebClient, WebPolicy
from ops.tenant_contacts import TenantContactBridge


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--venture", required=True)
    parser.add_argument("--query", help="optional public Bing RSS search")
    parser.add_argument("--url", action="append", default=[], help="first-party interview page")
    parser.add_argument("--limit", type=int, default=10, choices=range(1, 21))
    parser.add_argument("--db", default="data/kernel-beta.sqlite")
    parser.add_argument("--private", default="data/private")
    parser.add_argument("--actor", default="operator")
    args = parser.parse_args(argv)
    if not args.url and not args.query:
        parser.error("provide --query or one or more --url options")
    if not Path(args.db).is_file():
        parser.error("use the existing venture kernel database")
    private = Path(args.private)
    private.mkdir(parents=True, exist_ok=True, mode=0o700)
    op = Operator(args.db)
    raw_book = None
    try:
        row = op.db.execute("SELECT id FROM ventures WHERE name=?", (args.venture,)).fetchone()
        if row is None:
            parser.error("venture not found")
        raw_book = ContactBook(str(private / "contacts.sqlite"))
        book = TenantContactBridge(op, raw_book).scoped_or_legacy(
            row["id"], args.actor, expected_label=args.venture)
        client = PublicWebClient(WebPolicy(max_sources=20, max_requests=50, max_seconds=90.0))
        candidates, deferred = discover(client, book, args.url, args.query, args.limit)
        path = None
        if candidates:
            with NamedTemporaryFile(mode="w", dir=private, prefix="outreach-candidates-",
                                    suffix=".csv", newline="", encoding="utf-8", delete=False) as f:
                writer = csv.DictWriter(f, fieldnames=list(candidates[0]))
                writer.writeheader()
                writer.writerows(candidates)
                path = f.name
        print(json.dumps({"candidates": len(candidates), "review_csv": path,
                          "deferred": deferred}, indent=2))
    finally:
        if raw_book is not None:
            raw_book.close()
        op.db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
