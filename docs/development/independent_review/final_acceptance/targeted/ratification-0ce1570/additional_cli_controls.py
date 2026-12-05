"""Independent production CLI controls in disposable synthetic repositories."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from acceptance_suite import build_fixture

with tempfile.TemporaryDirectory() as folder:
    temp = Path(folder)
    base, att, trusted, candidate, tree = build_fixture(temp)
    claim_file = temp / "cli-claim.json"
    trust_file = temp / "cli-trust.json"
    verifier = Path.cwd() / "scripts/verify_release_attestation.py"

    def git(*args):
        return subprocess.check_output(["git", "-C", str(base), *args], text=True).strip()

    results = {}
    def check(name, claim=None, reference=None, claim_raw=None, reference_raw=None, options=()):
        claim_file.write_text(claim_raw if claim_raw is not None else json.dumps(att if claim is None else claim), encoding="utf-8")
        trust_file.write_text(reference_raw if reference_raw is not None else json.dumps(trusted if reference is None else reference), encoding="utf-8")
        outcomes = {}
        for mode in ([], ["-O"]):
            command = [sys.executable, *mode, str(verifier), str(claim_file),
                       "FINAL_RELEASE_ATTESTATION", "--base", str(base),
                       "--trusted-candidate", candidate, "--trusted-ratification",
                       str(trust_file), *options]
            proc = subprocess.run(command, capture_output=True, text=True)
            outcomes["optimized" if mode else "normal"] = dict(exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)
        results[name] = outcomes

    pinned = dict(trusted, review_anchor_commit=trusted["source_commit"])
    check("valid_immutable_anchor", reference=pinned)
    claim_text = json.dumps(att)
    check("duplicate_attestation_decision", reference=pinned, claim_raw=claim_text.replace(
          '"decision": "INVENTORY_RATIFIED"', '"decision": "NO_GO", "decision": "INVENTORY_RATIFIED"', 1))
    check("duplicate_attestation_candidate", reference=pinned, claim_raw='{"candidate_commit": "unrelated", ' + claim_text[1:])
    check("duplicate_trusted_source", reference_raw='{"source_commit": "unrelated", ' + json.dumps(pinned)[1:])
    check("review_ref_override_refused", reference=pinned, options=("--review-ref", "implementation-controlled"))

    values = [None, False, 0, 0.0, "", " ", {}, [], "INVENTORY_REJECTED", "NO_GO", "UNKNOWN"]
    for value in values:
        claim = copy.deepcopy(att)
        claim["ratification"]["decision"] = value
        check("decision_" + repr(value), claim, pinned)
    claim = copy.deepcopy(att)
    del claim["ratification"]["decision"]
    check("decision_missing", claim, pinned)

    for name, field, value in (
        ("cross_platform_scope_contradiction", "platform_verification_scope", {"windows": "not run", "linux": "not run"}),
        ("extra_enabled_profile", "restricted_operating_profile", {"mode": "restricted", "external_effects": False, "REM-01": {"enabled": True}}),
        ("float_counts", "native_lifecycle_results", {"case_count": 20.0, "cases_passed": 20.0, "all_cases_passed": True}),
        ("whitespace_environment", "test_environment", {"python_version": " ", "os": "synthetic", "platform": "test"}),
    ):
        claim = copy.deepcopy(att)
        claim[field] = value
        check(name, claim, pinned)

    for name, key, value in (
        ("float_exit", "exit_code", 0.0), ("null_exit", "exit_code", None),
        ("boolean_exit", "exit_code", False), ("empty_command", "command", " "),
        ("wrong_lane_tree", "candidate_tree_sha1", "1" * 40),
    ):
        claim = copy.deepcopy(att)
        claim["verification_log_hashes"]["linux_mandatory"][key] = value
        check(name, claim, pinned)

    # Every synthetic commit below is confined to the fixture clone.
    def write_record(record_text, branch, parent):
        git("checkout", "-qb", branch, parent)
        (base / trusted["record_path"]).write_text(record_text, encoding="utf-8")
        git("add", trusted["record_path"])
        git("-c", "user.name=synthetic", "-c", "user.email=synthetic@test",
            "commit", "-qm", "Independent synthetic test record")
        source = git("rev-parse", "HEAD")
        git("checkout", "-q", "--detach", candidate)
        return source

    record = json.loads(git("show", trusted["source_commit"] + ":" + trusted["record_path"]))
    duplicate_source = write_record('{"decision": "NO_GO", ' + json.dumps(record)[1:],
                                    "duplicate-record", trusted["source_commit"])
    claim = copy.deepcopy(att)
    claim["ratification"]["source_commit"] = duplicate_source
    check("duplicate_committed_decision", claim, dict(trusted, source_commit=duplicate_source,
          review_ref="duplicate-record", review_anchor_commit=duplicate_source))

    unauthorized = dict(record, acceptance_contract_commit=candidate)
    source = write_record(json.dumps(unauthorized), "wrong-contract", trusted["source_commit"])
    claim = copy.deepcopy(att)
    claim["ratification"] = dict(unauthorized, source_commit=source)
    check("matching_existing_unauthorized_contract", claim, dict(trusted, source_commit=source,
          review_ref="wrong-contract", review_anchor_commit=source))

    untrusted_source = write_record(json.dumps(record), "implementation-controlled", candidate)
    claim = copy.deepcopy(att)
    claim["ratification"]["source_commit"] = untrusted_source
    check("implementation_ref_as_trust_input_without_pin", claim, dict(trusted,
          source_commit=untrusted_source, review_ref="implementation-controlled"))
    git("branch", "-f", "scratch-review", untrusted_source)
    check("mutable_ref_repointed_without_pin", claim, dict(trusted, source_commit=untrusted_source))
    check("mutable_ref_repointed_with_original_pin", claim, dict(pinned, source_commit=untrusted_source))
    print(json.dumps(results, indent=2))
