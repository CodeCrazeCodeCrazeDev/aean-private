"""Validate a newline-delimited real decision/outcome corpus.

Input rows must already contain explicitly documented evidence. The validator
normalizes field layout but never invents missing decision content.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from ops.decision_corpus import validate_jsonl_stream, write_jsonl_atomic
from ops.research_resources import atomic_write_json, resource_snapshot


def registry_source_ids(path: str | None) -> set[str] | None:
    if not path:
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    ids = set()
    for row in data.get("sources", []):
        if row.get("source_id"):
            ids.add(row["source_id"])
        for alias in row.get("source_id_aliases", []) or []:
            ids.add(alias)
    return ids


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="JSONL corpus rows")
    ap.add_argument("--out", required=True, help="validation report JSON")
    ap.add_argument("--ledger-out", default=None, help="qualification ledger JSONL")
    ap.add_argument("--registry", default="NEURAL_ARCHITECTURE_RESEARCH/REAL_WORLD_EVIDENCE_REGISTRY.json")
    ap.add_argument("--allow-unknown-sources", action="store_true")
    ap.add_argument("--strict-exit", action="store_true",
                    help="exit 1 when any row is rejected or pending")
    args = ap.parse_args(argv)
    started = time.perf_counter()
    sources = None if args.allow_unknown_sources else registry_source_ids(args.registry)
    report, ledger = validate_jsonl_stream(args.input, registry_sources=sources)
    report["input"] = str(args.input)
    report["runtime_wall_seconds"] = round(time.perf_counter() - started, 3)
    report["resource_snapshot_after"] = resource_snapshot()
    digest = atomic_write_json(args.out, report)
    ledger_digest = None
    if args.ledger_out:
        ledger_digest = write_jsonl_atomic(args.ledger_out, ledger)
    summary = {"out": args.out, "sha256": digest,
               "ledger_out": args.ledger_out, "ledger_sha256": ledger_digest,
               "row_counts": report["row_counts"],
               "venture_counts": report["venture_counts"],
               "total_rows": report["total_rows"]}
    print(json.dumps(summary, indent=2, sort_keys=True))
    if args.strict_exit and (report["row_counts"]["rejected"] or report["row_counts"]["pending"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
