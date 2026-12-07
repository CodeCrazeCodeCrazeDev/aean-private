"""capability_map -- multidimensional measured capability map +
self-taught intake.

Default: read-only scan. For each declared founder capability
(ops/entrepreneur_capabilities), attribute real-basis venture-ledger
and kernel records via the frozen EVIDENCE_MAP and place it on the
evidence ladder (no_evidence -> outcome_measured). Prints the matrix.

--file: self-taught intake. For every capability below target the
system files its own capability_gaps row (mechanism diagnosed) and
drafts improvement_candidates (status 'proposed'). Draft-only:
candidates still need the SelfImproveLoop locked-contract ->
experiment -> decide -> promote path plus operator approval. Never
executes, never promotes.

    PYTHONPATH=. python scripts/capability_map.py \
        --ventures-dir data/ventures --kernel-db data/kernel-beta.sqlite
    PYTHONPATH=. python scripts/capability_map.py --json
    PYTHONPATH=. python scripts/capability_map.py --file \
        --ops-db data/kernel-beta.sqlite
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.capability_map import file_intake, format_text, scan  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--kernel-db", default="data/kernel-beta.sqlite")
    ap.add_argument("--ops-db", default=None,
                    help="db the intake writes to (defaults to kernel-db)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--file", action="store_true",
                    help="file gaps + draft candidates (still draft-only)")
    ap.add_argument("--venture-id", type=int, default=None)
    ap.add_argument("--principal", default=None,
                    help="executing principal id — required on "
                         "tenant-owned ventures")
    ap.add_argument("--max-candidates", type=int, default=8)
    args = ap.parse_args()

    doc = scan(args.ventures_dir, args.kernel_db)
    if args.json:
        print(json.dumps(doc, indent=2))
    else:
        print(format_text(doc))

    if args.file:
        from ops import Operator
        op = Operator(args.ops_db or args.kernel_db)
        try:
            out = file_intake(op, doc,
                              max_candidates=args.max_candidates,
                              vid=args.venture_id,
                              principal_id=args.principal)
            print("\nintake:", json.dumps(out, indent=2))
        finally:
            op.db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
