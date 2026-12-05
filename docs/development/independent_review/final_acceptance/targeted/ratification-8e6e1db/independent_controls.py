"""Independent verifier controls; all records and logs are disposable fixtures."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from acceptance_suite import build_fixture, verify

with tempfile.TemporaryDirectory() as directory:
    temp = Path(directory)
    base, attestation, trusted, candidate, _ = build_fixture(temp)

    def git(*args):
        return subprocess.check_output(["git", "-C", str(base), *args], text=True).strip()

    results = {}
    results["missing_lane_controls"] = {}
    for lane in attestation["verification_log_hashes"]:
        claim = copy.deepcopy(attestation)
        del claim["verification_log_hashes"][lane]
        results["missing_lane_controls"][lane] = verify(
            claim, base, trusted=trusted, candidate=candidate)
    assert all(results["missing_lane_controls"].values())

    for mode in ("remove_claim_decision", "change_claim_decision"):
        claim = copy.deepcopy(attestation)
        if mode.startswith("remove"):
            claim["ratification"].pop("decision")
        else:
            claim["ratification"]["decision"] = "INVENTORY_REJECTED"
        results[mode] = verify(claim, base, trusted=trusted, candidate=candidate)

    git("checkout", "-qb", "implementation-controlled", candidate)
    record = json.loads(git("show", trusted["source_commit"] + ":" + trusted["record_path"]))
    record["acceptance_contract_commit"] = "1" * 40
    (base / trusted["record_path"]).write_text(json.dumps(record), encoding="utf-8")
    git("add", trusted["record_path"])
    git("-c", "user.name=synthetic", "-c", "user.email=synthetic@test",
        "commit", "-qm", "Synthetic wrong contract")
    untrusted = dict(trusted, source_commit=git("rev-parse", "HEAD"),
                     review_ref="implementation-controlled")
    git("checkout", "-q", "--detach", candidate)
    claim = copy.deepcopy(attestation)
    claim["ratification"] = dict(record, source_commit=untrusted["source_commit"])
    results["wrong_contract_and_arbitrary_ref"] = verify(
        claim, base, trusted=untrusted, candidate=candidate)
    results["wrong_contract_correct_pinned_ref"] = verify(
        claim, base, trusted=dict(untrusted, review_ref=trusted["review_ref"]), candidate=candidate)
    git("checkout", "-q", "scratch-review")
    (base / trusted["record_path"]).write_text(json.dumps(record), encoding="utf-8")
    git("add", trusted["record_path"])
    git("-c", "user.name=synthetic", "-c", "user.email=synthetic@test",
        "commit", "-qm", "Synthetic wrong contract inside trusted history")
    wrong_revision = dict(trusted, source_commit=git("rev-parse", "HEAD"))
    git("checkout", "-q", "--detach", candidate)
    claim["ratification"]["source_commit"] = wrong_revision["source_commit"]
    results["wrong_contract_inside_trusted_ref"] = verify(
        claim, base, trusted=wrong_revision, candidate=candidate)

    for name, mutations in {
        "malformed_typed_outcomes": {
            "test_environment": {"anything": ""},
            "restricted_operating_profile": {"anything": ""},
            "platform_verification_scope": {"anything": ""},
            "native_lifecycle_results": {"case_count": True, "cases_passed": True, "all_cases_passed": True},
        },
    }.items():
        proposal = copy.deepcopy(attestation)
        proposal.update(mutations)
        results[name] = verify(proposal, base, trusted=trusted, candidate=candidate)
    proposal = copy.deepcopy(attestation)
    proposal["verification_log_hashes"]["linux_mandatory"]["command"] = ["not a string"]
    proposal["verification_log_hashes"]["linux_mandatory"]["exit_code"] = False
    results["non_integer_exit_and_non_string_command"] = verify(
        proposal, base, trusted=trusted, candidate=candidate)
    trusted_file = temp / "trusted_reference.json"
    trusted_file.write_text(json.dumps(trusted), encoding="utf-8")
    claim_file = temp / "claim.json"
    claim = copy.deepcopy(attestation)
    claim["ratification"]["decision"] = "INVENTORY_REJECTED"
    claim_file.write_text(json.dumps(claim), encoding="utf-8")
    command = [
        __import__("sys").executable, "scripts/verify_release_attestation.py",
        str(claim_file), "FINAL_RELEASE_ATTESTATION", "--base", str(base),
        "--trusted-candidate", candidate, "--trusted-ratification", str(trusted_file),
    ]
    cli = subprocess.run(command, capture_output=True, text=True)
    results["cli_wrong_decision"] = {"exit_code": cli.returncode, "stdout": cli.stdout, "stderr": cli.stderr}

    victim = base / "tests/test_objective_pipeline.py"
    original = victim.read_bytes()
    def preflight(claim):
        return verify(claim, base, candidate=candidate, mode="INVENTORY_PREFLIGHT")

    victim.write_bytes(original.replace(b"\n", b"\r\n"))
    results["mandatory_source_crlf"] = preflight(attestation)
    victim.unlink()
    results["mandatory_source_missing"] = preflight(attestation)
    victim.write_bytes(original + b"\n# synthetic drift\n")
    inv_path = "release/mandatory_release_inventory_v1.json"
    inventory = json.loads((base / inv_path).read_bytes())
    inventory["test_file_sha256"][str(victim.relative_to(base))] = hashlib.sha256(victim.read_bytes()).hexdigest()
    changed = json.dumps(inventory).encode()
    (base / inv_path).write_bytes(changed)
    claim = copy.deepcopy(attestation)
    claim["mandatory_inventory_sha256"] = hashlib.sha256(changed).hexdigest()
    claim["frozen_document_hashes"][inv_path]["sha256"] = claim["mandatory_inventory_sha256"]
    results["mandatory_source_refreshed_digests"] = preflight(claim)
    print(json.dumps(results, indent=2))
