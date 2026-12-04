"""Regenerate the in-tree release manifest at candidate-freeze time.

REL-01 structure: frozen documentation carries canonical in-tree pins;
mutable process evidence is declared as attestation-bound and pinned ONLY in
the detached attestation. The manifest never pretends to identify the commit
that contains it — `revision` records the generation-time parent source, and
exact candidate identity lives in the detached attestation.
"""
import json
import subprocess
import time

from scripts.release_manifest_lib import canonical_hash

FROZEN_DOCUMENTS = [
    "release/CODEX_REVIEW_HANDOFF_INDEX_V1.md",
    "release/INSTALL_AND_STARTUP_V1.md",
    "release/M1_RECONCILIATION_REPORT.md",
    "release/OPERATOR_HANDBOOK_V1.md",
    "release/SECURITY_AND_LIMITATION_REGISTER_V1.md",
    "release/data01_str01_scoped_limitations.md",
    "release/rel04_regression_scope_classification.md",
    "release/release_criteria_matrix.md",
    "release/requirements-v1.txt",
    "release/t4_regression_scope_inventory.md",
    "release/v11_provider_options_comparison.md",
    "release/v12_generation_evidence_and_limits.md",
    "release/v14_controlled_learning_readiness.md",
    "release/v1_acceptance_assessment_draft.md",
    "release/w104_lifecycle_contract_disposition.md",
    "release/w201_capability_audit.md",
    "release/w201_workflow_audit.md",
    "release/w2_remote_provider_authorization_checklist.md",
    "release/w301_semantic_capability_contract_v1.md",
    "release/w302_smollm135_qualification.md",
    "release/w303_qwen05_qualification.md",
    "release/w7_pilot_protocol_v1.md",
    "release/mandatory_release_inventory_v1.json",
    "release/optional_research_exclusions_v1.json",
]

# Mutable process evidence: pinned only in the detached attestation.
ATTESTATION_BOUND = [
    "release/remediation_register_v1.json",
    "release/v1_release_backlog.json",
    "release/w102_file_reconciliation_register.json",
]


def main():
    revision = subprocess.check_output(
        ["git", "rev-parse", "--short", "HEAD"]).decode().strip()
    manifest = {
        "schema": "aean-release-manifest-v2",
        "candidate": "devin/integration-v1",
        "revision": revision,
        "revision_semantics": "generation-time parent source; exact candidate "
                              "identity is bound ONLY by the detached attestation "
                              "(a commit cannot contain its own hash)",
        "generated": time.strftime("%Y-%m-%d"),
        "generated_by": "devin (implementation owner) — NOT independent verification",
        "hash_method": "canonical-text-lf/binary-exact",
        "hash_method_note": "text documents are hashed on LF-normalized UTF-8 "
                            "content (platform-independent); binary artifacts "
                            "on exact bytes",
        "coverage_classes": {
            "frozen": "pinned in-tree; any staleness fails verification",
            "attestation-bound": "mutable process evidence; declared here, "
                                 "pinned only in the detached attestation",
        },
        "document_hashes": {p: canonical_hash(p) for p in FROZEN_DOCUMENTS},
        "attestation_bound_evidence": {p: {"class": "attestation-bound"}
                                       for p in ATTESTATION_BOUND},
        "artifact_inventory_required_before_qualification": True,
        "frozen_source_revision_required": True,
        "operating_mode": {
            "decision_baseline": "rules + ridge statistical",
            "neural_planning": "SUSPENDED (research artifacts only)",
            "semantic_provider": "deterministic rules fallback",
            "autonomy_ceiling": "L1 drafts/recommendations; zero external actions",
        },
        "open_items": [
            "independent release verification [EXTERNAL — required before any GO verdict]",
            "W6-01 Gate A real-world pilot [EXTERNAL — operator inputs]",
        ],
    }
    json.dump(manifest, open("release/release_manifest_v1.json", "w",
                             encoding="utf-8"), indent=1)
    print(f"manifest v2 regenerated at parent {revision}: "
          f"{len(FROZEN_DOCUMENTS)} frozen, {len(ATTESTATION_BOUND)} attestation-bound")


if __name__ == "__main__":
    main()
