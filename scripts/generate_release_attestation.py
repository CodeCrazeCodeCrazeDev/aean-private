"""Detached candidate-bound release attestation (REL-01 final step).

Generated AFTER the candidate is frozen and the verification lanes have run.
The attestation is deliberately NOT part of the candidate tree it covers —
it binds the exact candidate commit externally, avoiding self-referential
git hashes. After generation, editing any covered source or evidence
invalidates the attestation; a change requires a new candidate or
regeneration under the coverage rules.
"""
import hashlib
import json
import os
import subprocess
import sys
import time

from scripts.release_manifest_lib import canonical_hash, load_manifest

ATTESTATION_VERSION = 2


def sha256_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def git(*args):
    return subprocess.check_output(["git"] + list(args)).decode().strip()


def generate(log_files: dict, out_path: str,
             lifecycle_summary: dict, platform_note: str,
             lane_commands: dict | None = None,
             lane_exit_codes: dict | None = None) -> dict:
    candidate = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}")
    # the working tree must BE the candidate — any modification of covered
    # files invalidates the attestation at generation time
    dirty = git("status", "--porcelain", "--", "release/", "ops/", "aean/",
                "scripts/", "tests/", "docs/", "evaluation/", "audit/")
    if dirty:
        raise SystemExit("covered tree is dirty — freeze the candidate before "
                         f"attestation:\n{dirty}")
    manifest = load_manifest()
    inventory = json.load(open("release/mandatory_release_inventory_v1.json",
                               encoding="utf-8"))
    frozen_docs = {}
    for path in sorted(manifest.get("document_hashes", {})):
        frozen_docs[path] = canonical_hash(path)
    evidence_docs = {}
    for path in sorted(manifest.get("attestation_bound_evidence", {})):
        if not os.path.isfile(path):
            raise SystemExit(f"declared evidence missing at attestation: {path}")
        evidence_docs[path] = canonical_hash(path)
    deferred = {}
    for art in inventory.get("mandatory_artifacts", []):
        if art.get("hash_binding") == "detached-attestation":
            if not os.path.isfile(art["path"]):
                raise SystemExit(f"deferred artifact missing at generation: "
                                 f"{art['path']}")
            pin = canonical_hash(art["path"])
            deferred[art["path"]] = {
                "blob": git("rev-parse", "HEAD:" + art["path"]),
                "sha256": pin["sha256"],
                "method": pin["method"],
                "binding_reason": art.get("pin_omission_reason",
                                          "circular or freeze-time-mutable entry"),
            }
    log_hashes = {}
    for lane, path in sorted(log_files.items()):
        if not os.path.isfile(path):
            raise SystemExit(f"verification log missing for lane {lane}: {path}")
        entry = {"path": path, "sha256": sha256_file(path),
                 "candidate_commit": candidate,
                 "candidate_tree_sha1": tree,
                 "inventory_sha256": canonical_hash(
                     "release/mandatory_release_inventory_v1.json")["sha256"]}
        if lane_commands and lane in lane_commands:
            entry["command"] = lane_commands[lane]
        if lane_exit_codes and lane in lane_exit_codes:
            entry["exit_code"] = lane_exit_codes[lane]
        log_hashes[lane] = entry
    attestation = {
        "attestation_version": ATTESTATION_VERSION,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "generated_by": "implementation owner — NOT independent verification",
        "candidate_commit": candidate,
        "candidate_tree_sha1": tree,
        "detached": True,
        "coverage_note": "this attestation is not part of the candidate tree; "
                         "it must be verified externally against a checkout of "
                         "the exact candidate commit",
        "mandatory_inventory_sha256": canonical_hash(
            "release/mandatory_release_inventory_v1.json")["sha256"],
        "mandatory_inventory_hash_method": "sha256-lf-canonical",
        "mandatory_node_ids_sha256": inventory.get("node_ids_sha256"),
        "mandatory_node_count": inventory.get("test_node_count"),
        "dependency_inventory_sha256": inventory["dependency_identity"]
            ["requirements_sha256"],
        "deferred_artifact_bindings": deferred,
        "frozen_document_hashes": frozen_docs,
        "attestation_bound_evidence_hashes": evidence_docs,
        "verification_log_hashes": log_hashes,
        "test_environment": {
            "python_version": sys.version.split()[0],
            "os": os.name,
            "platform": platform_note or os.name,
            "pytest": inventory["dependency_identity"]["test_runner"],
        },
        "platform_verification_scope": {
            "windows": "implementation owner lane — this attestation",
            "linux": "independent reviewer lane — pending; the cross-platform "
                     "attestation is completed by the reviewer binding both "
                     "platform results without modifying the frozen executable "
                     "source",
        },
        "native_lifecycle_results": lifecycle_summary,
        "restricted_operating_profile": {
            "mode": "restricted",
            "external_effects": False,
            "remote_inference": "disabled — activation blocker REM-01",
            "live_autonomous_research": "disabled — activation blocker RES-01",
            "adaptation_promotion": "disabled — activation blocker ADP-01",
            "neural_planning": "suspended — DCA-01 closed",
            "continual_neural_learning": "disabled",
            "external_execution": "no unauthorized external effects; "
                                  "synthetic measurement only",
        },
        "explicit_limitations": [
            "DATA-01 scoped limitation: split stores reconcile by detection, "
            "not shared commit",
            "STR-01 scoped limitation: strategy output is structural drafts "
            "with assumed priors, no measured economic utility",
            "optional research failures remain visible in "
            "release/optional_research_exclusions_v1.json",
            "synthetic lifecycle evidence is wiring evidence, never "
            "real-world validation",
        ],
        "independent_review_status": "PENDING — implementation attestation "
                                     "only; NO_GO stands until an independent "
                                     "reviewer changes it",
    }
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    json.dump(attestation, open(out_path, "w", encoding="utf-8"), indent=1)
    print(f"attestation written: {out_path}")
    print(f"candidate: {candidate}")
    print(f"tree: {tree}")
    return attestation


if __name__ == "__main__":
    print("use scripts/final_freeze_and_attest.py — direct invocation is not "
          "the release procedure", file=sys.stderr)
    sys.exit(2)
