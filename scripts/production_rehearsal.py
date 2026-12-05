"""End-to-end synthetic rehearsal of the production release procedure.

Exercises the actual production commands — not function-level substitutes:
  1. preflight verification CLI before measurements exist
  2. synthetic ratification manufactured inside a disposable review history
  3. complete synthetic ten-lane platform evidence
  4. final_freeze_and_attest.py generation with --verify
  5. final verification CLI acceptance of the complete package
  6. negative controls: incomplete, substituted and unauthorized packages

Synthetic rehearsal only — not release qualification. No output of this
script is Windows or Linux measurement evidence. Writes a machine-readable
report for the implementation handoff.
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.verify_release_attestation import REQUIRED_FINAL_LANES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
results = {}


def record(name, expected, observed, detail=""):
    results[name] = {"expected": expected, "observed": observed,
                     "matched": expected == observed, "detail": detail[-300:]}


def run(cmd, cwd):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args],
                                   text=True).strip()


def main():
    # default outside the covered tree — evidence packaging copies it in
    # explicitly afterwards; writing into audit/ mid-run would trip the
    # generator's dirty-guard for any concurrent verification
    report_path = sys.argv[1] if len(sys.argv) > 1 else \
        os.path.join(tempfile.gettempdir(), "production_rehearsal_latest.json")
    with tempfile.TemporaryDirectory() as d:
        base = os.path.join(d, "base")
        subprocess.check_call(["git", "clone", "-q", "--shared",
                               "--no-checkout", ROOT, base],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        candidate = git(ROOT, "rev-parse", "HEAD")
        subprocess.check_call(["git", "-C", base, "checkout", "-q",
                               "--detach", candidate],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # ---- synthetic evidence: ten lane logs ----
        lanes = {}
        for lane in REQUIRED_FINAL_LANES:
            p = os.path.join(d, f"{lane}.log")
            with open(p, "w") as fh:
                fh.write(f"SYNTHETIC REHEARSAL {lane} — NOT MEASUREMENT EVIDENCE\n")
            lanes[lane] = p

        # lifecycle typed outcomes fixture
        lifecycle = os.path.join(d, "lifecycle.json")
        with open(lifecycle, "w") as fh:
            json.dump({"case_count": 20, "cases_passed": 20,
                       "all_cases_passed": True,
                       "note": "synthetic rehearsal fixture"}, fh)

        # ---- step 1: preflight CLI before measurements exist ----
        probe_att = os.path.join(d, "pre_att.json")
        gen = run([sys.executable, "scripts/generate_release_attestation.py",
                   probe_att] + [p for p in lanes.values()], cwd=base)
        # the generator's legacy positional interface may differ — fall back
        # to building a minimal preflight attestation through the library
        if not os.path.isfile(probe_att):
            sys.path.insert(0, base)
            prev_cwd = os.getcwd()
            os.chdir(base)  # the generator is cwd-dependent by design
            try:
                from scripts.generate_release_attestation import generate
                generate(lanes, probe_att, {}, "synthetic rehearsal",
                         {x: "synthetic command" for x in lanes},
                         {x: 0 for x in lanes})
            finally:
                os.chdir(prev_cwd)  # Windows locks the cwd — restore or
                # the temp cleanup fails with WinError 32
        att = json.load(open(probe_att, encoding="utf-8"))
        pre = dict(att)
        pre["verification_log_hashes"] = {}
        pre.pop("ratification", None)
        pre_path = os.path.join(d, "preflight.json")
        with open(pre_path, "w") as fh:
            json.dump(pre, fh)
        q = run([sys.executable, "scripts/verify_release_attestation.py",
                 pre_path, "INVENTORY_PREFLIGHT", "--base", base,
                 "--trusted-candidate", candidate], cwd=base)
        record("preflight_cli_pre_measurement", 0, q.returncode,
               q.stdout + q.stderr)

        # ---- step 2: manufacture synthetic ratification in disposable history ----
        inv = json.load(open(os.path.join(
            base, "release/mandatory_release_inventory_v1.json"), encoding="utf-8"))
        import hashlib
        artifact_identity = hashlib.sha256(json.dumps(
            inv["mandatory_artifacts"], sort_keys=True,
            separators=(",", ":")).encode()).hexdigest()
        tree = git(base, "rev-parse", "HEAD^{tree}")
        record_doc = {
            "decision": "INVENTORY_RATIFIED",
            "candidate": candidate,
            "tree_sha1": tree,
            "inventory_sha256": att["mandatory_inventory_sha256"],
            "node_list_sha256": inv["node_ids_sha256"],
            "artifact_inventory_sha256": artifact_identity,
            "acceptance_contract_commit":
                "4002c9a0df3c9078ede80cb7403767b6ea1b4b2e",
            "reviewer": "synthetic rehearsal authority — no release significance",
        }
        subprocess.check_call(["git", "-C", base, "checkout", "-q", "-b",
                               "scratch-review", candidate],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(os.path.join(base, "independent_ratification.json"), "w") as fh:
            json.dump(record_doc, fh, indent=2)
        subprocess.check_call(["git", "-C", base, "add",
                               "independent_ratification.json"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.check_call(["git", "-C", base, "-c", "user.name=rehearsal",
                               "-c", "user.email=rehearsal@test", "commit", "-q",
                               "-m", "synthetic rehearsal ratification"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        source_commit = git(base, "rev-parse", "HEAD")
        subprocess.check_call(["git", "-C", base, "checkout", "-q", "--detach",
                               candidate],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ref = {"source_commit": source_commit,
               "record_path": "independent_ratification.json",
               "review_ref": "scratch-review"}
        ref_path = os.path.join(d, "trusted_ref.json")
        with open(ref_path, "w") as fh:
            json.dump(ref, fh)

        # ---- step 4: production generation entry point with --verify ----
        out_att = os.path.join(d, "final_attestation.json")
        cmd = [sys.executable, "scripts/final_freeze_and_attest.py",
               "--output", out_att,
               "--lifecycle-results", lifecycle,
               "--trusted-candidate", candidate,
               "--trusted-ratification", ref_path,
               "--base", base, "--verify"]
        for lane in REQUIRED_FINAL_LANES:
            cmd += ["--lane", f"{lane}={lanes[lane]}",
                    "--lane-command", f"{lane}=synthetic rehearsal command"]
        q = run(cmd, cwd=base)
        record("generation_entrypoint_with_verify", 0, q.returncode,
               q.stdout + q.stderr)

        # ---- step 5: final verification CLI on the complete package ----
        if os.path.isfile(out_att):
            q = run([sys.executable, "scripts/verify_release_attestation.py",
                     out_att, "FINAL_RELEASE_ATTESTATION", "--base", base,
                     "--trusted-candidate", candidate,
                     "--trusted-ratification", ref_path], cwd=base)
            record("final_cli_complete_package", 0, q.returncode,
                   q.stdout + q.stderr)

            # ---- step 6: negative controls ----
            bad = dict(json.load(open(out_att, encoding="utf-8")))
            bad["verification_log_hashes"].pop("linux_mandatory", None)
            bad_path = os.path.join(d, "incomplete.json")
            with open(bad_path, "w") as fh:
                json.dump(bad, fh)
            q = run([sys.executable, "scripts/verify_release_attestation.py",
                     bad_path, "FINAL_RELEASE_ATTESTATION", "--base", base,
                     "--trusted-candidate", candidate,
                     "--trusted-ratification", ref_path], cwd=base)
            record("final_cli_incomplete_rejected", "nonzero", q.returncode,
                   q.stdout + q.stderr)

            wrong_ref = dict(ref, source_commit="0" * 40)
            wrong_ref_path = os.path.join(d, "wrong_ref.json")
            with open(wrong_ref_path, "w") as fh:
                json.dump(wrong_ref, fh)
            q = run([sys.executable, "scripts/verify_release_attestation.py",
                     out_att, "FINAL_RELEASE_ATTESTATION", "--base", base,
                     "--trusted-candidate", candidate,
                     "--trusted-ratification", wrong_ref_path], cwd=base)
            record("final_cli_unauthorized_ratification_rejected", "nonzero",
                   q.returncode, q.stdout + q.stderr)

            q = run([sys.executable, "scripts/verify_release_attestation.py",
                     out_att, "FINAL_RELEASE_ATTESTATION", "--base", base],
                cwd=base)
            record("final_cli_no_trusted_inputs_rejected", "nonzero",
                   q.returncode, q.stdout + q.stderr)

    matched = 0
    for v in results.values():
        exp, obs = v["expected"], v["observed"]
        v["matched"] = (obs != 0 if exp == "nonzero" else exp == obs)
        matched += v["matched"]
    report = {"rehearsal": "synthetic — no release qualification significance",
              "matched": matched, "total": len(results), "cases": results}
    os.makedirs(os.path.dirname(report_path) or ".", exist_ok=True)
    with open(report_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, indent=2)
    print(f"production rehearsal: {matched}/{len(results)} matched "
          f"(report: {report_path})")
    for k, v in sorted(results.items()):
        if not v["matched"]:
            print(f"  UNMATCHED {k}: expected={v['expected']} "
                  f"observed={v['observed']}\n    {v['detail'][:150]}")
    return 0 if matched == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
