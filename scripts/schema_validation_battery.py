"""Systematic strict-schema negative battery — supporting control.

For every required scalar and typed field of the final attestation contract,
exercise the full negative type matrix (missing, null, boolean, integer,
float, string, empty, whitespace, array, object) plus identity-field attacks
(wrong identity, malformed, nonexistent Git object, matching but
unauthorized). Exactly one defect per case on an otherwise valid synthetic
package; every case must reject. A representative subset is additionally
enforced through the actual production CLI, not only the internal function.

Synthetic authority is confined to the disposable scratch clone — this
battery establishes no release authority and is not release qualification.

Output: requirement-to-test matrix with individual outcomes, written to
a stable temp path (outside the covered tree).
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.generate_release_attestation import generate
from scripts.verify_release_attestation import (
    ATTESTATION_SCHEMA_VERSION, verify_attestation)

AUTHORIZED_CONTRACT = "4002c9a0df3c9078ede80cb7403767b6ea1b4b2e"
POP = object()  # sentinel: remove the field instead of assigning


def git(*args, cwd="."):
    return subprocess.check_output(["git", "-C", cwd, *args], text=True).strip()


def deep_get(doc, path):
    cur = doc
    for part in path:
        cur = cur[part]
    return cur


def deep_set(doc, path, value):
    cur = doc
    for part in path[:-1]:
        cur = cur[part]
    if value is POP:
        cur.pop(path[-1], None)
    else:
        cur[path[-1]] = value


# negative type matrix — for scalar fields. Values that would be valid for
# a particular field are excluded per-target below.
MATRIX = {
    "missing": POP,
    "null": None,
    "bool_true": True,
    "bool_false": False,
    "int": 7,
    "float": 1.5,
    "string": "x",
    "numeric_string": "0",
    "empty_string": "",
    "whitespace_string": "   ",
    "array": ["x"],
    "object": {"x": 1},
}


def build_fixture(tmp):
    """Scratch clone + complete valid synthetic final attestation +
    ratification record inside a disposable scratch review history."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    clone = os.path.join(tmp, "clone")
    subprocess.check_call(["git", "clone", "-q", "--shared", root, clone],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    candidate = git("rev-parse", "HEAD", cwd=clone)
    tree = git("rev-parse", "HEAD^{tree}", cwd=clone)

    lanes, cmds, codes = {}, {}, {}
    for lane in ("windows_mandatory", "linux_mandatory",
                 "lifecycle_windows", "lifecycle_linux",
                 "startup_windows", "startup_linux",
                 "security_recovery_windows", "security_recovery_linux",
                 "effect_binding_windows", "effect_binding_linux"):
        p = os.path.join(clone, f"log_{lane}.txt")
        open(p, "wb").write(f"synthetic {lane}\n".encode())
        lanes[lane] = p
        cmds[lane] = f"synthetic {lane} command"
        codes[lane] = 0
    att = generate({"windows_mandatory": lanes["windows_mandatory"],
                    "linux_mandatory": lanes["linux_mandatory"]},
                   os.path.join(tmp, "att.json"),
                   {"case_count": 20, "cases_passed": 20,
                    "all_cases_passed": True},
                   "synthetic", lane_commands=cmds, lane_exit_codes=codes)
    for lane in lanes:
        if lane in ("windows_mandatory", "linux_mandatory"):
            continue
        att["verification_log_hashes"][lane] = {
            "path": lanes[lane],
            "sha256": hashlib.sha256(open(lanes[lane], "rb").read()).hexdigest(),
            "command": cmds[lane], "exit_code": 0,
            "candidate_commit": candidate,
            "candidate_tree_sha1": att["candidate_tree_sha1"],
            "inventory_sha256": att["mandatory_inventory_sha256"],
        }
    att["attestation_version"] = ATTESTATION_SCHEMA_VERSION
    att["native_lifecycle_results"] = {
        "case_count": 20, "cases_passed": 20, "all_cases_passed": True}
    att["test_environment"] = {
        "python_version": "synthetic-3.11", "os": "synthetic-os",
        "platform": "synthetic-platform"}
    att["restricted_operating_profile"] = {
        "mode": "restricted", "external_effects": False}
    att["platform_verification_scope"] = {
        "windows": "synthetic", "linux": "synthetic"}
    inv = json.load(open(os.path.join(
        clone, "release/mandatory_release_inventory_v1.json"), encoding="utf-8"))
    artifact_identity = hashlib.sha256(json.dumps(
        inv["mandatory_artifacts"], sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    record_doc = {
        "decision": "INVENTORY_RATIFIED",
        "candidate": candidate,
        "tree_sha1": tree,
        "inventory_sha256": att["mandatory_inventory_sha256"],
        "node_list_sha256": inv["node_ids_sha256"],
        "artifact_inventory_sha256": artifact_identity,
        "acceptance_contract_commit": AUTHORIZED_CONTRACT,
        "reviewer": "synthetic test authority — no release significance",
    }
    subprocess.check_call(["git", "-C", clone, "checkout", "-q", "-b",
                           "scratch-review", candidate],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(os.path.join(clone, "independent_ratification.json"), "w") as fh:
        json.dump(record_doc, fh, indent=2)
    subprocess.check_call(["git", "-C", clone, "add",
                           "independent_ratification.json"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call(["git", "-C", clone, "-c", "user.name=synthetic",
                           "-c", "user.email=synthetic@test", "commit", "-q",
                           "-m", "synthetic ratification record"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    source_commit = git("rev-parse", "HEAD", cwd=clone)
    subprocess.check_call(["git", "-C", clone, "checkout", "-q", "--detach",
                           candidate],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    trusted = {"source_commit": source_commit,
               "record_path": "independent_ratification.json",
               "review_ref": "scratch-review"}
    att["ratification"] = dict(record_doc, source_commit=source_commit)
    return clone, att, trusted, candidate


def main():
    tmp = tempfile.mkdtemp(prefix="schemabat-")
    clone, att, trusted, candidate = build_fixture(tmp)
    results = {}

    def verify_fn(doc, trusted_in=trusted):
        return verify_attestation(doc, base=clone,
                                  mode="FINAL_RELEASE_ATTESTATION",
                                  trusted_candidate=candidate,
                                  trusted_ratification=trusted_in)

    def record(requirement, case, expected, problems):
        obs = "reject" if problems else "accept"
        results.setdefault(requirement, {})[case] = {
            "expected": expected, "observed": obs,
            "matched": expected == obs,
            "problems": (problems or [])[:3],
        }

    # positive control — the valid package must be accepted, proving
    # rejection below is caused by each individual defect
    record("positive_control", "valid_complete_package", "accept",
           verify_fn(copy.deepcopy(att)))

    def matrix_cases(requirement, path, exclude=()):
        for name, value in MATRIX.items():
            if name in exclude:
                continue
            doc = copy.deepcopy(att)
            deep_set(doc, path, value)
            record(requirement, f"{name}", "reject", verify_fn(doc))

    lane = ("verification_log_hashes", "linux_mandatory")

    # ---- lane command: must be a non-empty string. Valid-type strings are
    # excluded (they are not defects); empty/whitespace/non-string reject.
    matrix_cases("lane_command_nonempty_string", lane + ("command",),
                 exclude=("string", "numeric_string"))
    # ---- lane exit code: exact int 0. bool/float/string/zero-variants reject;
    # nonzero int rejects. 'int' mutation here is nonzero (7) — a defect.
    matrix_cases("lane_exit_code_exact_int_zero", lane + ("exit_code",),)
    # ---- lane provenance identities
    for field, requirement in (
            ("candidate_commit", "lane_candidate_provenance"),
            ("candidate_tree_sha1", "lane_tree_provenance"),
            ("inventory_sha256", "lane_inventory_provenance")):
        matrix_cases(requirement, lane + (field,),
                     exclude=("empty_string", "whitespace_string",
                              "numeric_string"))
    # ---- lane log hash
    matrix_cases("lane_log_digest", lane + ("sha256",),
                 exclude=("empty_string", "whitespace_string",
                          "numeric_string"))
    # well-formed but wrong digest (correct type/shape, wrong identity)
    doc = copy.deepcopy(att)
    deep_set(doc, lane + ("sha256",), "0" * 64)
    record("lane_log_digest", "wrong_identity_wellformed", "reject",
           verify_fn(doc))

    # ---- lifecycle outcomes: exact integers, exact boolean
    lc = ("native_lifecycle_results",)
    matrix_cases("lifecycle_case_count_exact_int", lc + ("case_count",),
                 exclude=("whitespace_string",))
    matrix_cases("lifecycle_cases_passed_exact_int", lc + ("cases_passed",),
                 exclude=("whitespace_string",))
    # int 20 would be valid for cases_passed; 'int' mutation is 7 — a defect
    matrix_cases("lifecycle_all_cases_passed_exact_bool",
                 lc + ("all_cases_passed",), exclude=("bool_true",))
    # valid relationship violation: counts disagree though both exact ints
    doc = copy.deepcopy(att)
    deep_set(doc, lc + ("cases_passed",), 19)
    record("lifecycle_cases_passed_exact_int", "count_relationship_violation",
           "reject", verify_fn(doc))

    # ---- test environment: named keys, non-empty strings
    matrix_cases("test_environment_shape", ("test_environment",))
    for key in ("python_version", "os", "platform"):
        matrix_cases(f"test_environment_{key}",
                     ("test_environment", key),
                     exclude=("string", "numeric_string"))
    # arbitrary non-empty dict is not a valid environment
    doc = copy.deepcopy(att)
    doc["test_environment"] = {"anything": "something"}
    record("test_environment_shape", "arbitrary_nonempty_mapping", "reject",
           verify_fn(doc))

    # ---- restricted operating profile
    matrix_cases("restricted_profile_shape", ("restricted_operating_profile",))
    matrix_cases("restricted_profile_mode", ("restricted_operating_profile", "mode"),
                 exclude=())
    doc = copy.deepcopy(att)
    deep_set(doc, ("restricted_operating_profile", "mode"), "unrestricted")
    record("restricted_profile_mode", "unrestricted_mode", "reject", verify_fn(doc))
    matrix_cases("restricted_profile_external_effects",
                 ("restricted_operating_profile", "external_effects",),
                 exclude=("bool_false",))
    doc = copy.deepcopy(att)
    doc["restricted_operating_profile"]["remote_inference"] = "enabled"
    record("restricted_profile_capability_activation", "enabled_string_value",
           "reject", verify_fn(doc))
    doc = copy.deepcopy(att)
    doc["restricted_operating_profile"]["live_autonomous_research"] = True
    record("restricted_profile_capability_activation", "true_bool_value",
           "reject", verify_fn(doc))
    doc = copy.deepcopy(att)
    doc["restricted_operating_profile"]["adaptation_promotion"] = ""
    record("restricted_profile_capability_activation", "empty_string_value",
           "reject", verify_fn(doc))

    # ---- platform verification scope
    matrix_cases("platform_scope_shape", ("platform_verification_scope",))
    for platform_name in ("windows", "linux"):
        matrix_cases(f"platform_scope_{platform_name}",
                     ("platform_verification_scope", platform_name),
                     exclude=("string", "numeric_string"))
    doc = copy.deepcopy(att)
    doc["platform_verification_scope"] = {"windows": "synthetic"}
    record("platform_scope_linux", "platform_missing", "reject", verify_fn(doc))

    # ---- ratification decision binding
    dec = ("ratification", "decision")
    matrix_cases("ratification_decision_binding", dec)
    for bad in ("INVENTORY_REJECTED", "NO_GO", "RATIFIED", "inventory_ratified"):
        doc = copy.deepcopy(att)
        deep_set(doc, dec, bad)
        record("ratification_decision_binding", f"wrong_string_{bad}", "reject",
               verify_fn(doc))

    # ---- acceptance contract authorization
    cc = ("ratification", "acceptance_contract_commit")
    matrix_cases("acceptance_contract_authorization", cc)
    for name, value in (
            ("malformed_short", "abc123"),
            ("nonexistent_git_object", "1" * 40),
            ("unauthorized_existing_commit", candidate),
            ("uppercase_hex", AUTHORIZED_CONTRACT.upper())):
        doc = copy.deepcopy(att)
        deep_set(doc, cc, value)
        record("acceptance_contract_authorization", name, "reject", verify_fn(doc))

    # ---- ratification identity fields
    for field, requirement in (
            ("candidate", "ratification_candidate_identity"),
            ("tree_sha1", "ratification_tree_identity"),
            ("inventory_sha256", "ratification_inventory_identity"),
            ("node_list_sha256", "ratification_node_list_identity"),
            ("artifact_inventory_sha256", "ratification_artifact_identity"),
            ("source_commit", "ratification_source_consistency")):
        doc = copy.deepcopy(att)
        deep_set(doc, ("ratification", field), "0" * 40)
        record(requirement, "wrong_identity", "reject", verify_fn(doc))
        doc = copy.deepcopy(att)
        deep_set(doc, ("ratification", field), POP)
        record(requirement, "missing", "reject", verify_fn(doc))
        doc = copy.deepcopy(att)
        deep_set(doc, ("ratification", field), None)
        record(requirement, "null", "reject", verify_fn(doc))

    # ---- trusted reference authority (mutate the trusted input, not the claim)
    def trusted_case(requirement, case, mutate):
        t = copy.deepcopy(trusted)
        mutate(t)
        record(requirement, case, "reject", verify_fn(copy.deepcopy(att), t))

    trusted_case("trusted_reference_integrity", "source_malformed",
                 lambda t: t.update(source_commit="xyz"))
    trusted_case("trusted_reference_integrity", "source_nonexistent",
                 lambda t: t.update(source_commit="2" * 40))
    trusted_case("trusted_reference_integrity", "source_not_hex",
                 lambda t: t.update(source_commit=123))
    trusted_case("trusted_reference_integrity", "record_path_missing",
                 lambda t: t.update(record_path="nonexistent_record.json"))
    trusted_case("trusted_reference_integrity", "record_path_traversal",
                 lambda t: t.update(record_path="../escape.json"))
    trusted_case("trusted_reference_integrity", "review_ref_unresolvable",
                 lambda t: t.update(review_ref="nonexistent-ref"))
    trusted_case("trusted_reference_integrity", "review_ref_empty",
                 lambda t: t.update(review_ref=""))
    trusted_case("trusted_reference_integrity", "review_ref_outside_history",
                 lambda t: t.update(review_ref=candidate))
    trusted_case("trusted_reference_integrity", "anchor_malformed",
                 lambda t: t.update(review_anchor_commit="xyz"))
    trusted_case("trusted_reference_integrity", "anchor_unresolvable",
                 lambda t: t.update(review_anchor_commit="3" * 40))
    trusted_case("trusted_reference_integrity", "anchor_ref_disagreement",
                 lambda t: t.update(review_anchor_commit=candidate))
    record("trusted_reference_integrity", "trusted_input_absent", "reject",
           verify_fn(copy.deepcopy(att), None))

    # immutable anchor agreeing with the ref must still accept (positive use)
    source = trusted["source_commit"]
    t_anchor = dict(trusted, review_anchor_commit=source)
    record("trusted_reference_integrity", "immutable_anchor_agreeing_accept",
           "accept", verify_fn(copy.deepcopy(att), t_anchor))

    # ---- production CLI enforcement: the same validation behavior through
    # the actual CLI, not only the internal function
    cli_dir = tempfile.mkdtemp(prefix="schemacli-")
    ref_file = os.path.join(cli_dir, "trusted.json")
    with open(ref_file, "w", encoding="utf-8") as fh:
        json.dump(trusted, fh)

    def cli_case(case, mutate, extra=(), expect_nonzero=True):
        doc = copy.deepcopy(att)
        mutate(doc)
        claim = os.path.join(cli_dir, f"claim_{case}.json")
        with open(claim, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        out = subprocess.run(
            [sys.executable, "scripts/verify_release_attestation.py",
             claim, "FINAL_RELEASE_ATTESTATION", "--base", clone,
             "--trusted-candidate", candidate,
             "--trusted-ratification", ref_file, *extra],
            capture_output=True, text=True, cwd=clone)
        observed = out.returncode != 0 if expect_nonzero else out.returncode == 0
        results.setdefault("production_cli_enforcement", {})[case] = {
            "expected": "nonzero" if expect_nonzero else "zero",
            "observed": out.returncode,
            "matched": observed,
            "problems": [(out.stdout + out.stderr)[-200:]],
        }

    cli_case("valid_package_accepted", lambda d: None, expect_nonzero=False)
    cli_case("decision_contradicted",
             lambda d: deep_set(d, dec, "INVENTORY_REJECTED"))
    cli_case("exit_code_boolean",
             lambda d: deep_set(d, lane + ("exit_code",), False))
    cli_case("command_array",
             lambda d: deep_set(d, lane + ("command",), ["not a string"]))
    cli_case("contract_nonexistent",
             lambda d: deep_set(d, cc, "1" * 40))
    cli_case("environment_keys_missing",
             lambda d: d.update(test_environment={"anything": "x"}))
    cli_case("scope_missing",
             lambda d: d.update(platform_verification_scope={"anything": "x"}))
    cli_case("profile_invalid",
             lambda d: d.update(restricted_operating_profile={"anything": ""}))
    cli_case("lifecycle_boolean_counts",
             lambda d: d.update(native_lifecycle_results={
                 "case_count": True, "cases_passed": True,
                 "all_cases_passed": True}))
    cli_case("review_ref_substitution_refused", lambda d: None,
             extra=("--review-ref", "implementation-controlled"))

    matched = sum(1 for req in results.values()
                  for case in req.values() if case["matched"])
    total = sum(len(req) for req in results.values())
    report = {
        "schema_validation_battery": "synthetic — no release significance",
        "candidate": candidate,
        "matched": matched, "total": total,
        "requirements": results,
    }
    stable = os.path.join(tempfile.gettempdir(), "schema_battery_latest.json")
    with open(stable, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"schema validation battery: {matched}/{total} matched")
    print(f"report: {stable}")
    return 0 if matched == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
