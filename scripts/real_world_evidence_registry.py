"""CLI for real-world economic evidence registry/corpus validation."""
import argparse
import json
import sys

from ops.real_world_evidence import load_registry, validate_corpus_file, \
    validate_registry


def summarize(registry):
    statuses = {}
    for src in registry.get("sources", []):
        key = src.get("gate_assessment", "unknown")
        statuses[key] = statuses.get(key, 0) + 1
    return {
        "registry_id": registry.get("registry_id"),
        "sources": len(registry.get("sources", [])),
        "gate_assessments": statuses,
        "any_source_currently_counts": registry.get("audit_result", {}).get(
            "any_source_currently_counts_toward_frozen_gate"),
        "strongest_public_candidates": registry.get("audit_result", {}).get(
            "strongest_public_candidates"),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("validate")
    sub.add_parser("summary")
    vc = sub.add_parser("validate-corpus")
    vc.add_argument("path")
    args = ap.parse_args(argv)
    if args.command == "validate-corpus":
        out = validate_corpus_file(args.path)
        print(json.dumps(out, indent=2, sort_keys=True))
        return 0 if out["rows_valid"] else 1
    registry = load_registry()
    if args.command == "summary":
        print(json.dumps(summarize(registry), indent=2, sort_keys=True))
        return 0
    errors = validate_registry(registry)
    print(json.dumps({"valid": not errors, "errors": errors}, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
