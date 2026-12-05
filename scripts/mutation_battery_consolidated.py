"""Consolidated supplementary battery: mode separation + final-mode controls.

Complements Codex's authoritative probe.py (which exercises default structural
verification). This battery covers what the probe cannot:
  - INVENTORY_PREFLIGHT accepts valid pre-measurement evidence
  - the same preliminary evidence FAILS in FINAL_RELEASE_ATTESTATION
  - complete synthetic final evidence with a trusted test ratification passes
  - final-mode ratification authority attacks all fail

All controls are synthetic; nothing here confers release authority.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.generate_release_attestation import generate
from scripts.verify_release_attestation import (
    verify_attestation, REQUIRED_FINAL_FIELDS, ATTESTATION_SCHEMA_VERSION)

results = {}


def record(name, expected, problems):
    observed = "accept" if not problems else "reject"
    results[name] = {"expected": expected, "observed": observed,
                     "problems": problems[:8]}
    return observed == expected


def git(*args, cwd=None):
    return subprocess.check_output(["git"] + list(args), cwd=cwd).decode().strip()


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmp = tempfile.mkdtemp(prefix="modebat-")
    clone = os.path.join(tmp, "clone")
    subprocess.check_call(["git", "clone", "--shared", root, clone],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    candidate = git("rev-parse", "HEAD", cwd=clone)

    # synthetic lane logs inside the clone (untracked — outside covered tree)
    lanes = {}
    for lane in ("windows_mandatory", "linux_mandatory"):
        p = os.path.join(clone, f"log_{lane}.txt")
        open(p, "wb").write(f"synthetic {lane} log\n".encode())
        lanes[lane] = p
    cmds = {x: f"python -m pytest --lane {x}" for x in lanes}
    codes = {x: 0 for x in lanes}
    out = os.path.join(tmp, "att.json")
    att = generate(lanes, out, {"cases": 20, "passed": 20}, "synthetic",
                   cmds, codes)
    att["independent_inventory_ratification"] = {
        "synthetic": True, "candidate": candidate}

    ok = True

    # --- positive control: structural (default preflight) accepts
    ok &= record("preflight_valid_pre_measurement_accept", "accept",
                 verify_attestation(copy.deepcopy(att), base=clone,
                                    mode="INVENTORY_PREFLIGHT"))

    # --- preflight must not require future measurement lanes
    bare = copy.deepcopy(att)
    bare["verification_log_hashes"] = {}
    probs = verify_attestation(bare, base=clone, mode="INVENTORY_PREFLIGHT")
    ok &= record("preflight_empty_logs_accept", "accept", probs)

    # --- same preliminary evidence must FAIL final verification
    ok &= record("preliminary_fails_final", "reject",
                 verify_attestation(copy.deepcopy(att), base=clone,
                                    mode="FINAL_RELEASE_ATTESTATION"))

    # --- build a complete synthetic final attestation + trusted ratification
    final = copy.deepcopy(att)
    final["attestation_version"] = ATTESTATION_SCHEMA_VERSION
    inv = json.load(open(os.path.join(
        clone, "release/mandatory_release_inventory_v1.json"), encoding="utf-8"))
    import hashlib as _hl
    artifact_identity = _hl.sha256(json.dumps(
        inv["mandatory_artifacts"], sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    tree = git("rev-parse", "HEAD^{tree}", cwd=clone)
    record_doc = {
        "decision": "INVENTORY_RATIFIED",
        "candidate": candidate,
        "tree_sha1": tree,
        "inventory_sha256": final["mandatory_inventory_sha256"],
        "node_list_sha256": inv["node_ids_sha256"],
        "artifact_inventory_sha256": artifact_identity,
        "acceptance_contract_commit": "4002c9a0df3c9078ede80cb7403767b6ea1b4b2e",
        "reviewer": "synthetic test authority — no release significance",
    }
    # manufacture the record commit on a scratch review branch — synthetic
    # authority confined to the disposable clone, then restore detached HEAD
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
    trusted_rat = {"source_commit": source_commit,
                   "record_path": "independent_ratification.json",
                   "review_ref": "scratch-review"}
    final["ratification"] = dict(record_doc, source_commit=source_commit)
    final["independent_review_status"] = "RATIFIED — synthetic test authority"
    for lane in ("lifecycle_windows", "startup_windows",
                 "security_recovery_windows", "effect_binding_windows",
                 "lifecycle_linux", "startup_linux",
                 "security_recovery_linux", "effect_binding_linux"):
        p = os.path.join(clone, f"log_{lane}.txt")
        open(p, "wb").write(f"synthetic {lane}\n".encode())
        import hashlib
        final["verification_log_hashes"][lane] = {
            "path": p,
            "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(),
            "command": f"synthetic {lane} command",
            "exit_code": 0,
            "candidate_commit": candidate,
            "candidate_tree_sha1": final["candidate_tree_sha1"],
            "inventory_sha256": final["mandatory_inventory_sha256"],
        }
    for field in ("test_environment", "platform_verification_scope",
                  "restricted_operating_profile"):
        final.setdefault(field, {"synthetic": True})
    final["native_lifecycle_results"] = {
        "case_count": 20, "cases_passed": 20, "all_cases_passed": True}
    final["platform_verification_scope"] = {
        "windows": "synthetic", "linux": "synthetic"}

    ok &= record("final_complete_synthetic_accept", "accept",
                 verify_attestation(copy.deepcopy(final), base=clone,
                                    mode="FINAL_RELEASE_ATTESTATION",
                                    trusted_candidate=candidate,
                                    trusted_ratification=trusted_rat))

    # --- final-mode ratification authority attacks
    _UNSET = object()

    def mutated(name, fn, trusted=_UNSET):
        m = copy.deepcopy(final)
        fn(m)
        ok2 = record(name, "reject",
                     verify_attestation(m, base=clone,
                                        mode="FINAL_RELEASE_ATTESTATION",
                                        trusted_candidate=candidate,
                                        trusted_ratification=trusted_rat if trusted is _UNSET else trusted))
        return ok2

    ok &= mutated("final_no_trusted_ratification", lambda m: None, trusted=None)
    ok &= mutated("final_ratification_wrong_source",
                  lambda m: m["ratification"].update(source_commit="0" * 40))
    ok &= mutated("final_ratification_wrong_candidate",
                  lambda m: m["ratification"].update(candidate="f" * 40))
    ok &= mutated("final_ratification_wrong_inventory",
                  lambda m: m["ratification"].update(inventory_sha256="e" * 64))
    ok &= mutated("final_ratification_removed",
                  lambda m: m.pop("ratification"))
    ok &= mutated("final_schema_version_wrong",
                  lambda m: m.update(attestation_version=1))
    ok &= mutated("final_windows_lane_removed",
                  lambda m: m["verification_log_hashes"].pop("windows_mandatory"))
    ok &= mutated("final_lifecycle_lane_removed",
                  lambda m: m["verification_log_hashes"].pop("lifecycle_windows"))
    ok &= mutated("final_lane_exit_nonzero",
                  lambda m: m["verification_log_hashes"]
                  ["windows_mandatory"].update(exit_code=1))
    ok &= mutated("final_lane_command_removed",
                  lambda m: m["verification_log_hashes"]
                  ["linux_mandatory"].pop("command"))
    ok &= mutated("final_lane_provenance_wrong",
                  lambda m: m["verification_log_hashes"]
                  ["linux_mandatory"].update(candidate_commit="0" * 40))
    ok &= mutated("final_missing_environment",
                  lambda m: m.pop("test_environment"))
    ok &= mutated("final_missing_operating_profile",
                  lambda m: m.pop("restricted_operating_profile"))

    # the report lives outside the covered tree — writing it into audit/
    # would trip the generator's own dirty-guard on the next run; evidence
    # packaging copies it into the tree explicitly afterwards
    stable = os.path.join(tempfile.gettempdir(), "mode_battery_latest.json")
    json.dump(results, open(stable, "w"), indent=2)

    n_pass = sum(1 for v in results.values() if v["expected"] == v["observed"])
    print(f"mode battery: {n_pass}/{len(results)} matched")
    for k, v in sorted(results.items()):
        if v["expected"] != v["observed"]:
            print(f"  MISMATCH {k}: expected={v['expected']} "
                  f"observed={v['observed']}")
            for p in v["problems"][:4]:
                print(f"    problem: {p[:110]}")
    print(f"report: {stable}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
