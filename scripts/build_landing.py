"""build_landing -- render the deterministic landing site for a
venture (landing-v1).

    PYTHONPATH=. python scripts/build_landing.py --venture aean-beta
    PYTHONPATH=. python scripts/build_landing.py --venture aean-beta \
        --prepare-payload SITE_ID

The first form writes site/ (index, thanks, privacy, manifest.json)
from the positioning artifact + the ledger's evidence ids, copy-linted
and byte-deterministic. The second prints the exact JSON payload to
paste into a page_deploy approval request (it binds site_id +
manifest_sha + zip_sha).
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops import landing  # noqa: E402
from ops.ledger_read import load_venture  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--positioning", default=None,
                    help="default data/ventures/<v>-positioning-v1.md")
    ap.add_argument("--out", default="site")
    ap.add_argument("--prepare-payload", metavar="SITE_ID",
                    default=None,
                    help="also print the page_deploy approval payload")
    ap.add_argument("--prev-deploy", default=None)
    args = ap.parse_args(argv)
    from ops.ledger_read import VID_RE
    if not VID_RE.match(args.venture or ""):
        ap.error(f"invalid venture id: {args.venture!r}")

    pos = args.positioning or os.path.join(
        args.ventures_dir, f"{args.venture}-positioning-v1.md")
    view = load_venture(args.ventures_dir, args.venture)
    if not view.ok:
        sys.exit(f"ledger chain broken at index "
                 f"{view.chain.get('bad_index')} — refusing to build "
                 "copy on an unverifiable ledger")
    evidence_ids = [e["id"] for e in view.by_kind("evidence")]
    result = landing.build(args.venture, pos, args.out, evidence_ids)
    print(json.dumps({"built": result["files"],
                      "out": result["out_dir"],
                      "manifest_sha":
                      result["manifest"]["content_hash"],
                      "evidence_ids": evidence_ids}, indent=1))
    if args.prepare_payload:
        from ops.providers.netlify_api import prepare_deploy_payload
        print(json.dumps(prepare_deploy_payload(
            args.out, args.prepare_payload,
            prev_deploy_id=args.prev_deploy), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
