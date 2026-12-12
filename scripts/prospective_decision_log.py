"""Draft-only interface for prospective decision/outcome evidence.

This tool prepares templates and validates completed local drafts. It does not
recruit participants, collect personal data, contact anyone or activate a study.
A prospective protocol requires explicit operator/ethics/independent approvals
before real evidence collection.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ops.decision_corpus import validate_jsonl_stream, validate_rows
from ops.prospective_evidence_system import (
    append_event,
    init_workspace,
    validate_workspace,
)
from ops.prospective_export import audit_export, export_workspace
from ops.research_resources import atomic_write_json

DRAFT_SCHEMA = "prospective-decision-record-draft-v1"


def draft_template() -> dict:
    return {
        "schema": DRAFT_SCHEMA,
        "status": "template_only_not_evidence",
        "instructions": {
            "activation": "do not use for real participants until operator, ethics/privacy and independent-review approvals are documented",
            "no_fabrication": "leave unavailable timestamps, alternatives, constraints, motivations and causal relations empty; never infer them",
            "basis_values": "use only observed or reported_by_source for evidence fields",
        },
        "record_id": None,
        "source_id": "aean-prospective-operator-ledger",
        "source_version": "protocol-not-approved-v1",
        "source_row_id": None,
        "venture_id": None,
        "decision_id": None,
        "decision_timestamp": None,
        "decision_interval": {"start": None, "end": None},
        "pre_decision_state": [
            {"name": None, "value": None, "unit": None,
             "observed_at": None, "known_at": None, "basis": None,
             "source_ref": None}
        ],
        "decision_actor": None,
        "assignment_type": "observational",
        "action": {
            "description": None, "type": None, "parameters": None,
            "alternatives": None, "constraints": None, "basis": None,
            "source_ref": None,
        },
        "outcome_timestamp": None,
        "outcome_interval": {"start": None, "end": None},
        "outcome": {
            "description": None,
            "metrics": [
                {"name": None, "value": None, "unit": None,
                 "measurement_method": None, "basis": None,
                 "source_ref": None}
            ],
            "measurement_method": None,
            "basis": None,
        },
        "missing_data": ["template incomplete"],
        "evidence_provenance": {"document_refs": [], "evidence_urls": [], "collector": None},
        "license": {"license_id": None, "restrictions": []},
        "privacy_status": None,
        "independent_review_status": "not_started",
        "approvals": {
            "operator_protocol_approval": False,
            "ethics_privacy_review": False,
            "independent_schema_review": False,
        },
    }


def load_rows(path: str):
    text = Path(path).read_text(encoding="utf-8")
    try:
        payload = json.loads(text)
        if isinstance(payload, dict) and isinstance(payload.get("rows"), list):
            return payload["rows"]
        if isinstance(payload, dict):
            return [payload]
        if isinstance(payload, list):
            return payload
    except json.JSONDecodeError:
        pass
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    tp = sub.add_parser("template", help="write a blank draft template")
    tp.add_argument("--out", required=True)
    vp = sub.add_parser("validate-draft", help="validate local completed draft rows")
    vp.add_argument("--input", required=True)
    vp.add_argument("--out", required=True)
    vp.add_argument("--allow-unknown-sources", action="store_true")
    iw = sub.add_parser("init-validation-workspace",
                        help="create a software-validation-only evidence workspace")
    iw.add_argument("--workspace", required=True)
    iw.add_argument("--study-id", required=True)
    av = sub.add_parser("append-validation-event",
                        help="append a synthetic validation event")
    av.add_argument("--workspace", required=True)
    av.add_argument("--event", required=True)
    vw = sub.add_parser("validate-workspace",
                        help="validate a local prospective evidence workspace")
    vw.add_argument("--workspace", required=True)
    vw.add_argument("--out")
    ex = sub.add_parser("export-canonical",
                        help="export canonical rows and a reproducible manifest")
    ex.add_argument("--workspace", required=True)
    ex.add_argument("--rows-out", required=True)
    ex.add_argument("--manifest-out", required=True)
    ex.add_argument("--allow-synthetic-fixtures", action="store_true")
    ex.add_argument("--reviewer-registry")
    ex.add_argument("--authorization")
    ax = sub.add_parser("audit-export",
                        help="audit a canonical export against current workspace state")
    ax.add_argument("--workspace", required=True)
    ax.add_argument("--rows", required=True)
    ax.add_argument("--manifest", required=True)
    ax.add_argument("--out")
    args = ap.parse_args(argv)
    if args.command == "template":
        digest = atomic_write_json(args.out, draft_template())
        print(json.dumps({"out": args.out, "sha256": digest,
                          "status": "template_only_not_evidence"}, indent=2))
        return 0
    if args.command == "init-validation-workspace":
        state = init_workspace(args.workspace, args.study_id,
                               mode="software_validation_only")
        print(json.dumps({"workspace": args.workspace,
                          "mode": state["mode"],
                          "activation": state["activation"]}, indent=2, sort_keys=True))
        return 0
    if args.command == "append-validation-event":
        event = json.loads(Path(args.event).read_text(encoding="utf-8"))
        stored = append_event(args.workspace, event)
        print(json.dumps({"event_id": stored["event_id"],
                          "event_hash": stored["event_hash"],
                          "sequence": stored["sequence"]}, indent=2, sort_keys=True))
        return 0
    if args.command == "validate-workspace":
        report = validate_workspace(args.workspace)
        if args.out:
            digest = atomic_write_json(args.out, report)
            report = {"out": args.out, "sha256": digest, "valid": report["valid"],
                      "errors": report["errors"], "warnings": report["warnings"]}
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report.get("valid") else 1
    if args.command == "export-canonical":
        manifest = export_workspace(
            args.workspace, args.rows_out, args.manifest_out,
            allow_synthetic=args.allow_synthetic_fixtures,
            reviewer_registry_path=args.reviewer_registry,
            authorization_path=args.authorization)
        print(json.dumps({
            "rows_out": args.rows_out,
            "manifest_out": args.manifest_out,
            "rows": manifest["row_count"],
            "rows_sha256": manifest["rows_sha256"],
            "dataset_eligibility_classification": manifest["dataset_eligibility_classification"],
            "counts_toward_frozen_gate": manifest["counts_toward_frozen_gate"],
        }, indent=2, sort_keys=True))
        return 0
    if args.command == "audit-export":
        report = audit_export(args.workspace, args.rows, args.manifest)
        if args.out:
            digest = atomic_write_json(args.out, report)
            report = {"out": args.out, "sha256": digest, "valid": report["valid"],
                      "stale": report["stale"],
                      "withdrawal_after_export": report["withdrawal_after_export"],
                      "errors": report["errors"], "warnings": report["warnings"]}
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report.get("valid") and not report.get("withdrawal_after_export") else 1
    rows = load_rows(args.input)
    report = validate_rows(rows, registry_sources=None if args.allow_unknown_sources else {"aean-prospective-operator-ledger"})
    report["interface"] = DRAFT_SCHEMA
    report["collection_activation"] = "not_activated_by_this_tool"
    digest = atomic_write_json(args.out, report)
    print(json.dumps({"out": args.out, "sha256": digest,
                      "row_counts": report["row_counts"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
