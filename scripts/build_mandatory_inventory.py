"""Build the versioned mandatory release inventory (REL-04).

The inventory is machine-readable and reproducible: it freezes the exact
mandatory test selection (the independent reviewer's positive list plus the
REL-03 effect-envelope acceptance tests added under remediation), dependency
identity, fixture identity, startup/lifecycle checks, platform requirements
and the explicit optional research exclusions with their original failure
identities preserved. It is input to independent agreement — it does not
silently reduce the published mandatory selection.
"""
import hashlib
import json
import subprocess
import sys

INVENTORY_VERSION = 1

# Exact positive selection from the independent review evidence
# (final_acceptance/evidence/run_mandatory.sh), verbatim.
REVIEWER_SELECTION = [
    "tests/test_authorization.py", "tests/test_security_governance_compliance.py",
    "tests/test_recovery.py", "tests/test_tenant_access.py",
    "tests/test_tenant_contact_commands.py", "tests/test_tenant_contacts.py",
    "tests/test_tenant_control_access.py", "tests/test_tenant_data_access.py",
    "tests/test_tenant_research.py", "tests/test_cockpit.py",
    "tests/test_cockpit_gate_a_status.py", "tests/test_cockpit_lifecycle.py",
    "tests/test_cockpit_passphrase.py", "tests/test_cockpit_program.py",
    "tests/test_gate_a_intake_screen.py", "tests/test_gate_a_operator_intake.py",
    "tests/test_gate_a_participant_pack.py", "tests/test_gate_a_review_inputs.py",
    "tests/test_gate_a_review_packets.py", "tests/test_gate_a_status.py",
    "tests/test_gate_a_technical_evidence.py", "tests/test_gate_a_technical_review.py",
    "tests/test_cognitive_runtime.py", "tests/test_ucr16_contract.py",
    "tests/test_execution_binding.py", "tests/test_payload_substitution_adversarial.py",
    "tests/test_portable_memory.py", "tests/test_restricted_profile_isolation.py",
    "tests/test_jsonl_bridge.py", "tests/test_business_state.py",
    "tests/test_lifecycle_projection.py", "tests/test_objective_pipeline.py",
    "tests/test_objective_workflow_cli.py", "tests/test_strategy_eval.py",
    "tests/test_semantic_enhancement.py", "tests/test_brain_remote_controls.py",
    "tests/test_brain_fault_isolation.py", "tests/test_research_loop.py",
    "tests/test_adaptation_promotion.py", "tests/test_adaptation_verification.py",
    "tests/test_manifest_reproducibility.py", "tests/test_marketplace_brain_failure_drill.py",
    "tests/test_selection_pilot_protocol.py", "tests/test_decision_spine.py",
    "tests/test_executive_decision_envelope.py", "tests/test_decision_envelope.py",
    "tests/test_outcome_loop.py", "tests/test_outcome_to_decision.py",
    "tests/test_belief_summary.py", "tests/test_founder_tick.py",
    "tests/test_operator.py", "tests/test_operator_time.py",
    "tests/test_venture_lifecycle.py", "tests/test_venture_metric_close.py",
]

# Remediation amendment: REL-03 exact-effect acceptance tests demanded by the
# independent review. Additive only — nothing is removed from the published
# selection.
REMEDIATION_AMENDMENTS = ["tests/test_effect_envelope_binding.py",
                          "tests/test_release_attestation.py"]


def sha256_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def collect_node_ids(test_files):
    import os
    env = dict(os.environ)
    env.update({"PYTHONPATH": ".", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
                "OPENBLAS_NUM_THREADS": "1"})
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p",
         "pytest_timeout"] + test_files,
        capture_output=True, text=True, env=env)
    nodes = [ln.strip().replace("\\", "/") for ln in proc.stdout.splitlines()
             if ln.strip().replace("\\", "/").startswith("tests/") and "::" in ln]
    return sorted(nodes), proc.returncode


def main():
    import os
    missing = [f for f in REVIEWER_SELECTION + REMEDIATION_AMENDMENTS
               if not os.path.isfile(f)]
    if missing:
        raise SystemExit(f"selection references missing files: {missing}")
    nodes, rc = collect_node_ids(REVIEWER_SELECTION + REMEDIATION_AMENDMENTS)
    if not nodes:
        raise SystemExit("collection produced no node ids")
    inventory = {
        "inventory_version": INVENTORY_VERSION,
        "name": "aean-v1-mandatory-release-inventory",
        "selection_provenance": {
            "base": "independent review final_acceptance/evidence/run_mandatory.sh "
                    "at 8edd695b7b46943c0268f6947d5193f0c7afaabe — verbatim positive list",
            "amendments": {
                "tests/test_effect_envelope_binding.py":
                    "REL-03 exact-effect acceptance tests required by the review",
                "tests/test_release_attestation.py":
                    "REL-01 detached-attestation rejection tests required by the review",
            },
            "agreement_status": "PENDING_INDEPENDENT_AGREEMENT",
        },
        "test_files": REVIEWER_SELECTION + REMEDIATION_AMENDMENTS,
        "collection_rule": "python -m pytest --collect-only -q -p pytest_timeout "
                           "<test_files> with PYTHONPATH=. and plugin autoload disabled",
        "test_node_ids": nodes,
        "test_node_count": len(nodes),
        "node_ids_sha256": hashlib.sha256(
            "\n".join(nodes).encode()).hexdigest(),
        "dependency_identity": {
            "requirements_file": "release/requirements-v1.txt",
            "requirements_sha256": sha256_file("release/requirements-v1.txt"),
            "test_runner": {"pytest": "9.1.0", "pytest-timeout": "2.4.0"},
            "python": "3.11.x",
            "extra_index": "https://download.pytorch.org/whl/cpu",
        },
        "mandatory_fixtures": {
            "in_git_only": True,
            "external_artifacts_required": [],
            "evidence": "independent clean Linux restricted-profile sweep at the "
                        "frozen candidate passed 671/671 non-manifest tests with no "
                        "missing-artifact errors; every fixture the mandatory "
                        "selection reads is tracked in git",
        },
        "artifact_restoration": {
            "required": False,
            "procedure": None,
            "note": "no gitignored artifact is mandatory for the restricted "
                    "operating profile; research artifacts remain excluded and visible",
        },
        "startup_and_lifecycle_checks": {
            "startup": "python -m scripts.startup_verification (or pytest startup suite)",
            "lifecycle": "PYTHONPATH=. python scripts/ucr16_lifecycle_runner.py — "
                         "20/20 cases, zero evidence gaps",
        },
        "platform_verification": {
            "windows": "implementation owner — full mandatory sweep at the frozen tree",
            "linux": "independent reviewer — native lifecycle + mandatory sweep",
        },
        "optional_research_exclusions": json.load(open(
            "release/optional_research_exclusions_v1.json", encoding="utf-8"))
            if os.path.isfile("release/optional_research_exclusions_v1.json") else
            "see release/optional_research_exclusions_v1.json",
    }
    out = "release/mandatory_release_inventory_v1.json"
    json.dump(inventory, open(out, "w", encoding="utf-8"), indent=1)
    print(f"inventory written: {len(nodes)} mandatory nodes")
    print("node_ids_sha256:", inventory["node_ids_sha256"])


if __name__ == "__main__":
    main()
