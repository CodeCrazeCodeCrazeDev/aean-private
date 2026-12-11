"""Build the compact real-world access/licensing/eligibility matrix.

The matrix integrates the metadata-only audit with the aggregate CAUSEE public
schema audit.  It is a governance/evidence summary, not a legal determination.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from ops.research_resources import atomic_write_json, resource_snapshot

MATRIX_SCHEMA = "real-world-access-license-matrix-v1"


def sha256_file(path: str | Path) -> str | None:
    p = Path(path)
    if not p.exists():
        return None
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            h.update(chunk)
    return h.hexdigest()


def load(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_matrix(metadata_path: str | Path, causee_path: str | Path) -> dict:
    metadata = load(metadata_path)
    causee = load(causee_path)
    src = metadata.get("sources", {})
    kenya = src.get("worldbank_kenya_get_ahead_1985", {})
    togo = src.get("worldbank_togo_personal_initiative_2860", {})
    psed = src.get("psed_five_cohort_icpsr38154", {})
    nascent = causee["nascent_action_audit"]
    linkage = causee["temporal_action_outcome_linkage"]
    return {
        "schema": MATRIX_SCHEMA,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "input_artifacts": {
            "metadata_audit": {"path": str(metadata_path), "sha256": sha256_file(metadata_path)},
            "causee_public_schema_audit": {"path": str(causee_path), "sha256": sha256_file(causee_path)},
        },
        "rows": [
            {
                "source_id": "psed-five-cohort-icpsr38154",
                "priority": 1,
                "access_status": "operator_account_or_institutional_access_required; no terms accepted; direct public documentation host resolved to unreachable private address in this environment",
                "scale_metadata": {"records": 3910, "variables": 584, "ventures_with_outcome_data": 2541, "startup_activity_types": 18, "countries": 4},
                "license_terms": psed.get("license_assessment", {}),
                "privacy_confidentiality": "ICPSR confidentiality terms; no subject identification or redistribution",
                "schema_status": "file index verified, but variable-level schema unavailable locally because public codebook download failed and microdata access is gated",
                "decision_action_evidence": "18 harmonized startup activities are documented at metadata level; activities are not automatically documented decisions",
                "outcome_evidence": "initial profits or disengagement outcomes documented at metadata level",
                "entity_temporal_linkage": "not row-verified",
                "overlap_duplicates": "includes the Australian cohort; exact overlap with CAUSEE must be deduplicated",
                "microdata_acquired": False,
                "verified_eligible_decisions": 0,
                "verified_eligible_ventures": 0,
                "operator_actions_required": [
                    "provide authorized ICPSR account/member access or lawfully obtained public documentation",
                    "review and accept terms personally or through an authorized institutional representative",
                    "supply files for read-only schema extraction",
                    "commission license/privacy/schema/independent reviews",
                ],
            },
            {
                "source_id": "worldbank-kenya-get-ahead-1985",
                "priority": 2,
                "access_status": "metadata and access page reachable; login/registration text present; no microdata downloaded",
                "scale_metadata": {"baseline_cases": 3537, "baseline_variables": 959, "round2_round3_rows": 7114, "round4_round5_rows": 7074, "markets_reported": 157},
                "license_terms": kenya.get("license_terms_extracted", {}),
                "neural_training_permission": kenya.get("neural_training_permission"),
                "commercial_downstream_use": kenya.get("commercial_downstream_use"),
                "privacy_confidentiality": "identifying information removed; no attempt may be made to identify participants",
                "schema_status": "2,393 metadata variables scanned; row-level schema not extracted",
                "decision_action_evidence": "business-practice/event variables exist, but treatment assignment is randomized and explicit dated operator decision records with alternatives are unverified",
                "outcome_evidence": "sales, profits, employees and business-operation variables identified in metadata",
                "entity_temporal_linkage": "entity/round candidates identified but not row-verified",
                "overlap_duplicates": "possible conceptual/file overlap with AEA/ICPSR replication corpus; hash-match before any merge",
                "microdata_acquired": False,
                "verified_eligible_decisions": 0,
                "verified_eligible_ventures": 0,
                "operator_actions_required": [
                    "register/login and accept World Bank terms through an authorized account",
                    "confirm whether research-only terms permit the intended neural research use",
                    "perform row-level schema, privacy, leakage and independent reviews",
                ],
            },
            {
                "source_id": "worldbank-togo-personal-initiative-2860",
                "priority": 3,
                "access_status": "metadata and access page reachable; no microdata downloaded; terms acceptance not attempted",
                "scale_metadata": {"baseline_cases": 1500, "baseline_variables": 725, "followup_files": 6, "longitudinal_coverage": "2013-2021"},
                "license_terms": togo.get("license_terms_extracted", {}),
                "neural_training_permission": togo.get("neural_training_permission"),
                "commercial_downstream_use": togo.get("commercial_downstream_use"),
                "privacy_confidentiality": "business personal identifying information anonymized according to metadata",
                "schema_status": "metadata variables scanned; row-level schema not extracted",
                "decision_action_evidence": "major-decision approval and financing/practice variables exist, but randomized treatment assignment is not a venture-operator decision and explicit dated decision records are unverified",
                "outcome_evidence": "profit/sales/employment-style outcomes identified in metadata across longitudinal followups",
                "entity_temporal_linkage": "entity/treatment candidates identified but not row-verified",
                "overlap_duplicates": "no established overlap with PSED/CAUSEE; still requires entity/file dedupe if merged",
                "microdata_acquired": False,
                "verified_eligible_decisions": 0,
                "verified_eligible_ventures": 0,
                "operator_actions_required": [
                    "complete authorized World Bank access/terms process",
                    "confirm research-only neural-use permission",
                    "perform row-level schema, privacy, leakage and independent reviews",
                ],
            },
            {
                "source_id": "causee-qut-2012",
                "priority": 4,
                "access_status": "QUT ePrints landing and direct public CSV accessible without login in this environment; access previously intermittent and must not be treated as reuse permission",
                "scale_metadata": {
                    "csv_rows_total": causee["file_structure"]["rows_total"],
                    "csv_columns_total": causee["file_structure"]["columns_total"],
                    "nascent_firms_wave1": causee["sample_filters"].get("Filter_NFW1"),
                    "young_firms_wave1": causee["sample_filters"].get("Filter_YFW1"),
                    "control_group_rows": causee["sample_filters"].get("Filter_CG"),
                    "unique_ids": causee["file_structure"]["unique_ids"],
                    "duplicate_id_rows": causee["file_structure"]["duplicate_id_rows"],
                },
                "license_terms": {
                    "eprints_rights_metadata": ["free_to_read", "Copyright 2012 Australian Centre for Entrepreneurship Research"],
                    "handbook_evidence": "public-release/open-access wording and deidentification are documented, but exact reuse license text was not found",
                    "neural_training_permission": "unresolved_not_explicit",
                    "commercial_downstream_use": "unresolved_not_granted",
                    "redistribution_permission": "not_granted_in_accessible_metadata",
                },
                "privacy_confidentiality": "public file documented as deidentified; effectuation/bricolage variables omitted due intellectual-property agreements",
                "schema_status": "exact wide-schema audit completed from public CSV and handbook appendices; no row-level artifact published",
                "decision_action_evidence": {
                    "nascent_action_types_mapped": len(nascent["per_action"]),
                    "unique_timed_nascent_venture_action_instances": nascent["unique_venture_action_instances_with_timing"],
                    "ventures_with_any_valid_timed_action": nascent["ventures_with_any_valid_timed_action"],
                    "critical_boundary": "these are dated activity/action occurrences, not documented decision timestamps or documented decision alternatives",
                },
                "outcome_evidence": causee["outcome_availability"],
                "entity_temporal_linkage": linkage,
                "overlap_duplicates": "CAUSEE is the Australian cohort represented in the PSED harmonized corpus; never count both independently",
                "microdata_acquired": True,
                "microdata_use_scope": "local read-only schema/aggregate audit only; no training, redistribution or row-level publication",
                "input_csv_sha256": causee["input"]["sha256"],
                "verified_eligible_decisions": 0,
                "verified_eligible_ventures": 0,
                "operator_actions_required": [
                    "obtain legal/license determination for neural training and downstream use",
                    "complete independent privacy/schema/qualification review",
                    "decide whether observed activity timing can ever satisfy the frozen decision-time requirement; absent explicit decision timestamps, it cannot",
                    "deduplicate against PSED before any future use",
                ],
            },
        ],
        "overall": {
            "verified_eligible_decisions_toward_frozen_gate": 0,
            "verified_eligible_ventures_toward_frozen_gate": 0,
            "any_source_currently_counts": False,
            "key_result": "CAUSEE numerically contains thousands of timed venture activity instances across hundreds of ventures, but the frozen gate remains at zero because these are not documented decision records with decision timestamps, alternatives, license clearance and independent review.",
            "nearest_potential_path": "operator license/access review of CAUSEE and PSED plus explicit schema review; if decision-time evidence is absent, prospective collection is required",
        },
        "resource_snapshot_after": resource_snapshot(),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--metadata-audit", default="data/real_world_metadata_audit.json")
    ap.add_argument("--causee-audit", default="NEURAL_ARCHITECTURE_RESEARCH/CAUSEE_PUBLIC_SCHEMA_AUDIT.json")
    ap.add_argument("--out", default="NEURAL_ARCHITECTURE_RESEARCH/REAL_WORLD_ACCESS_LICENSE_MATRIX.json")
    args = ap.parse_args(argv)
    matrix = build_matrix(args.metadata_audit, args.causee_audit)
    digest = atomic_write_json(args.out, matrix)
    print(json.dumps({"out": args.out, "sha256": digest,
                      "rows": len(matrix["rows"]),
                      "verified_eligible_decisions": matrix["overall"]["verified_eligible_decisions_toward_frozen_gate"]},
                     indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
