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

Cases execute in a small thread pool: verification cost is dominated by
subprocess-bound git resolution. Output: requirement-to-test matrix with
individual outcomes, written to a stable temp path (outside the covered tree).
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.generate_release_attestation import generate
from scripts.verify_release_attestation import (
    ATTESTATION_SCHEMA_VERSION, verify_attestation)

AUTHORIZED_CONTRACT = "4002c9a0df3c9078ede80cb7403767b6ea1b4b2e"
POP = object()  # sentinel: remove the field instead of assigning


def git(*args, cwd="."):
    return subprocess.check_output(["git", "-C", cwd, *args], text=True).strip()


def deep_set(doc, path, value):
    cur = doc
    for part in path[:-1]:
        cur = cur[part]
    if value is POP:
        cur.pop(path[-1], None)
    else:
        cur[path[-1]] = value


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
    lane = ("verification_log_hashes", "linux_mandatory")
    lc = ("native_lifecycle_results",)
    dec = ("ratification", "decision")
    cc = ("ratification", "acceptance_contract_commit")
    prof = ("restricted_operating_profile",)
    scope = ("platform_verification_scope",)
    envf = ("test_environment",)

    # ---- collect function-level cases: (requirement, case, expected, mutate)
    # mutate receives (doc, trusted) and returns (doc, trusted)
    cases = []

    def matrix(requirement, path, exclude=()):
        for name, value in MATRIX.items():
            if name in exclude:
                continue
            def mutate(doc, t, value=value, path=path):
                deep_set(doc, path, value)
                return doc, t
            cases.append((requirement, name, "reject", mutate))

    def add(requirement, case, mutate, expected="reject"):
        cases.append((requirement, case, expected, mutate))

    def claim(requirement, case, path, value, expected="reject"):
        def mutate(doc, t, path=path, value=value):
            deep_set(doc, path, value)
            return doc, t
        cases.append((requirement, case, expected, mutate))

    # positive control
    add("positive_control", "valid_complete_package",
        lambda doc, t: (doc, t), expected="accept")

    # lane command: non-empty string required — valid-type strings excluded
    matrix("lane_command_nonempty_string", lane + ("command",),
           exclude=("string", "numeric_string"))
    # lane exit code: exact int 0 — bool/float/string/nonzero reject
    matrix("lane_exit_code_exact_int_zero", lane + ("exit_code",))
    # lane provenance identities and log digest
    for field, requirement in (
            ("candidate_commit", "lane_candidate_provenance"),
            ("candidate_tree_sha1", "lane_tree_provenance"),
            ("inventory_sha256", "lane_inventory_provenance"),
            ("sha256", "lane_log_digest")):
        matrix(requirement, lane + (field,))
    claim("lane_log_digest", "wrong_identity_wellformed", lane + ("sha256",),
          "0" * 64)

    # lifecycle outcomes
    matrix("lifecycle_case_count_exact_int", lc + ("case_count",))
    matrix("lifecycle_cases_passed_exact_int", lc + ("cases_passed",))
    matrix("lifecycle_all_cases_passed_exact_bool", lc + ("all_cases_passed",),
           exclude=("bool_true",))
    claim("lifecycle_cases_passed_exact_int", "count_relationship_violation",
          lc + ("cases_passed",), 19)

    # test environment
    matrix("test_environment_shape", envf)
    for key in ("python_version", "os", "platform"):
        matrix(f"test_environment_{key}", envf + (key,),
               exclude=("string", "numeric_string"))
    def env_arbitrary(doc, t):
        doc["test_environment"] = {"anything": "something"}
        return doc, t
    add("test_environment_shape", "arbitrary_nonempty_mapping", env_arbitrary)

    # restricted operating profile
    matrix("restricted_profile_shape", prof)
    matrix("restricted_profile_mode", prof + ("mode",))
    claim("restricted_profile_mode", "unrestricted_mode", prof + ("mode",),
          "unrestricted")
    matrix("restricted_profile_external_effects", prof + ("external_effects",),
           exclude=("bool_false",))
    def cap_string(doc, t):
        doc["restricted_operating_profile"]["remote_inference"] = "enabled"
        return doc, t
    def cap_bool(doc, t):
        doc["restricted_operating_profile"]["live_autonomous_research"] = True
        return doc, t
    def cap_empty(doc, t):
        doc["restricted_operating_profile"]["adaptation_promotion"] = ""
        return doc, t
    add("restricted_profile_capability_activation", "enabled_string_value", cap_string)
    add("restricted_profile_capability_activation", "true_bool_value", cap_bool)
    add("restricted_profile_capability_activation", "empty_string_value", cap_empty)

    # platform verification scope
    matrix("platform_scope_shape", scope)
    for platform_name in ("windows", "linux"):
        matrix(f"platform_scope_{platform_name}", scope + (platform_name,),
               exclude=("string", "numeric_string"))
    def scope_one_platform(doc, t):
        doc["platform_verification_scope"] = {"windows": "synthetic"}
        return doc, t
    add("platform_scope_linux", "platform_missing", scope_one_platform)

    # ratification decision binding
    matrix("ratification_decision_binding", dec)
    for bad in ("INVENTORY_REJECTED", "NO_GO", "RATIFIED", "inventory_ratified"):
        claim("ratification_decision_binding", f"wrong_string_{bad}", dec, bad)

    # acceptance contract authorization
    matrix("acceptance_contract_authorization", cc)
    for name, value in (
            ("malformed_short", "abc123"),
            ("nonexistent_git_object", "1" * 40),
            ("unauthorized_existing_commit", candidate),
            ("uppercase_hex", AUTHORIZED_CONTRACT.upper())):
        claim("acceptance_contract_authorization", name, cc, value)

    # ratification identity fields
    for field, requirement in (
            ("candidate", "ratification_candidate_identity"),
            ("tree_sha1", "ratification_tree_identity"),
            ("inventory_sha256", "ratification_inventory_identity"),
            ("node_list_sha256", "ratification_node_list_identity"),
            ("artifact_inventory_sha256", "ratification_artifact_identity"),
            ("source_commit", "ratification_source_consistency")):
        claim(requirement, "wrong_identity", ("ratification", field), "0" * 40)
        claim(requirement, "missing", ("ratification", field), POP)
        claim(requirement, "null", ("ratification", field), None)

    # trusted reference authority (mutate the trusted input)
    def tcase(case, mutate_trusted):
        def mutate(doc, t, mutate_trusted=mutate_trusted):
            t2 = copy.deepcopy(t)
            mutate_trusted(t2)
            return doc, t2
        cases.append(("trusted_reference_integrity", case, "reject", mutate))

    tcase("source_malformed", lambda t: t.update(source_commit="xyz"))
    tcase("source_nonexistent", lambda t: t.update(source_commit="2" * 40))
    tcase("source_not_hex", lambda t: t.update(source_commit=123))
    tcase("record_path_missing",
          lambda t: t.update(record_path="nonexistent_record.json"))
    tcase("record_path_traversal", lambda t: t.update(record_path="../escape.json"))
    tcase("review_ref_unresolvable", lambda t: t.update(review_ref="nonexistent-ref"))
    tcase("review_ref_empty", lambda t: t.update(review_ref=""))
    tcase("review_ref_outside_history", lambda t: t.update(review_ref=candidate))
    tcase("anchor_malformed", lambda t: t.update(review_anchor_commit="xyz"))
    tcase("anchor_unresolvable", lambda t: t.update(review_anchor_commit="3" * 40))
    tcase("anchor_ref_disagreement", lambda t: t.update(review_anchor_commit=candidate))
    def t_absent(doc, t):
        return doc, None
    add("trusted_reference_integrity", "trusted_input_absent", t_absent)
    def t_anchor_ok(doc, t):
        return doc, dict(t, review_anchor_commit=t["source_commit"])
    add("trusted_reference_integrity", "immutable_anchor_agreeing_accept",
        t_anchor_ok, expected="accept")

    # ---- execute function-level cases in parallel
    results = {}

    def execute(item):
        requirement, case, expected, mutate = item
        doc = copy.deepcopy(att)
        t_in = copy.deepcopy(trusted)
        try:
            doc, t_in = mutate(doc, t_in)
            problems = verify_attestation(
                doc, base=clone, mode="FINAL_RELEASE_ATTESTATION",
                trusted_candidate=candidate, trusted_ratification=t_in)
        except Exception as exc:  # fail-closed exceptions count as rejection
            problems = [f"fail-closed via {type(exc).__name__}: {exc}"] \
                if expected == "reject" else [f"unexpected exception: {exc}"]
        return requirement, case, expected, problems

    with ThreadPoolExecutor(max_workers=5) as pool:
        for requirement, case, expected, problems in pool.map(execute, cases):
            obs = "reject" if problems else "accept"
            results.setdefault(requirement, {})[case] = {
                "expected": expected, "observed": obs,
                "matched": expected == obs,
                "problems": (problems or [])[:3],
            }

    # ---- production CLI enforcement: the same validation behavior through
    # the actual CLI, not only the internal function
    cli_dir = tempfile.mkdtemp(prefix="schemacli-")
    ref_file = os.path.join(cli_dir, "trusted.json")
    with open(ref_file, "w", encoding="utf-8") as fh:
        json.dump(trusted, fh)

    def cli_case(item):
        case, mutate, extra, expect_nonzero = item
        doc = copy.deepcopy(att)
        mutate(doc)
        claim_file = os.path.join(cli_dir, f"claim_{case}.json")
        with open(claim_file, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        out = subprocess.run(
            [sys.executable, "scripts/verify_release_attestation.py",
             claim_file, "FINAL_RELEASE_ATTESTATION", "--base", clone,
             "--trusted-candidate", candidate,
             "--trusted-ratification", ref_file, *extra],
            capture_output=True, text=True, cwd=clone)
        passed = (out.returncode != 0) if expect_nonzero else (out.returncode == 0)
        return case, {
            "expected": "nonzero" if expect_nonzero else "zero",
            "observed": out.returncode,
            "matched": passed,
            "problems": [(out.stdout + out.stderr)[-200:]],
        }

    cli_items = [
        ("valid_package_accepted", lambda d: None, (), False),
        ("decision_contradicted",
         lambda d: deep_set(d, dec, "INVENTORY_REJECTED"), (), True),
        ("exit_code_boolean",
         lambda d: deep_set(d, lane + ("exit_code",), False), (), True),
        ("command_array",
         lambda d: deep_set(d, lane + ("command",), ["not a string"]), (), True),
        ("contract_nonexistent",
         lambda d: deep_set(d, cc, "1" * 40), (), True),
        ("environment_keys_missing",
         lambda d: d.update(test_environment={"anything": "x"}), (), True),
        ("scope_missing",
         lambda d: d.update(platform_verification_scope={"anything": "x"}), (), True),
        ("profile_invalid",
         lambda d: d.update(restricted_operating_profile={"anything": ""}), (), True),
        ("lifecycle_boolean_counts",
         lambda d: d.update(native_lifecycle_results={
             "case_count": True, "cases_passed": True,
             "all_cases_passed": True}), (), True),
        ("review_ref_substitution_refused", lambda d: None,
         ("--review-ref", "implementation-controlled"), True),
    ]
    results["production_cli_enforcement"] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for case, outcome in pool.map(cli_case, cli_items):
            results["production_cli_enforcement"][case] = outcome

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
