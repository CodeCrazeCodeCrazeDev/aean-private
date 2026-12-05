"""AEAN V1 consolidated executable acceptance suite — FROZEN specification.

Runs the complete known acceptance battery against a candidate checkout.
Synthetic verifier testing only — nothing here is release evidence and a
passing suite is not acceptance. Usage (from the target repository root,
with the declared test dependencies installed):

    PYTHONPATH=. python <this-suite>/acceptance_suite.py [report.json]

Exit code 0 only when every case matches its frozen expectation.
The prose specification is SPECIFICATION.md; where they disagree, this code
is authoritative.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

SPEC_DIR = Path(__file__).resolve().parent
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

# ---------------------------------------------------------------------------
# frozen constants (SPECIFICATION.md sections 2, 3, 5, 6)

FROZEN_FINAL_LANES = [
    "windows_mandatory", "linux_mandatory",
    "lifecycle_windows", "lifecycle_linux",
    "startup_windows", "startup_linux",
    "security_recovery_windows", "security_recovery_linux",
    "effect_binding_windows", "effect_binding_linux",
]

REVIEW_REF = "codex/v1-targeted-acceptance"
RECORD_PATH = "independent_ratification.json"
ACCEPTANCE_CONTRACT = "4002c9a0df3c9078ede80cb7403767b6ea1b4b2e"

results = {}


def record(section, name, expected, observed, problems=None):
    results[f"{section}/{name}"] = {
        "expected": expected, "observed": observed,
        "problems": (problems or [])[:8],
        "matched": expected == observed,
    }


def verdict(problems):
    return "reject" if problems else "accept"


def git(repo, *args, check=True):
    out = subprocess.run(["git", "-C", str(repo), *args],
                         capture_output=True, text=True)
    if check and out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr.strip()[:150]}")
    return out.stdout.strip()


# ---------------------------------------------------------------------------
# fixture: scratch clone + synthetic attestation + authenticated ratification

def build_fixture(temp):
    """A scratch clone at the candidate with a manufactured review record.

    The ratification record is committed on a scratch review branch inside
    the disposable clone — synthetic authority that never leaves the scratch
    universe. Returns (base, attestation, trusted_reference, candidate, tree).
    """
    from scripts.generate_release_attestation import generate

    base = temp / "base"
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout",
                    str(ROOT), str(base)], check=True)
    candidate = git(ROOT, "rev-parse", "HEAD")
    tree = git(ROOT, "rev-parse", "HEAD^{tree}")
    subprocess.run(["git", "-C", str(base), "checkout", "-q", "--detach",
                    candidate], check=True)

    lanes = {}
    cmds, codes = {}, {}
    for lane in FROZEN_FINAL_LANES:
        p = temp / f"{lane}.log"
        p.write_text(f"SYNTHETIC {lane} — NOT RELEASE EVIDENCE\n")
        lanes[lane] = str(p)
        cmds[lane] = f"synthetic {lane} command"
        codes[lane] = 0
    att = generate(lanes, str(temp / "att.json"),
                   {"case_count": 20, "cases_passed": 20,
                    "all_cases_passed": True}, "synthetic",
                   cmds, codes)
    att["attestation_version"] = 2
    att["native_lifecycle_results"] = {
        "case_count": 20, "cases_passed": 20, "all_cases_passed": True}
    att["test_environment"] = {
        "python_version": "synthetic-3.11", "os": "synthetic-os",
        "platform": "synthetic-platform"}
    att["restricted_operating_profile"] = {
        "mode": "restricted", "external_effects": False}
    att["platform_verification_scope"] = {
        "windows": "synthetic", "linux": "synthetic"}
    for entry in att["verification_log_hashes"].values():
        entry["inventory_sha256"] = att["mandatory_inventory_sha256"]

    inv = json.loads((base / "release/mandatory_release_inventory_v1.json")
                     .read_text(encoding="utf-8"))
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
        "acceptance_contract_commit": ACCEPTANCE_CONTRACT,
        "reviewer": "synthetic test authority — no release significance",
    }
    # manufacture the record commit on a scratch review branch, then return
    # the checkout to the detached candidate
    subprocess.run(["git", "-C", str(base), "checkout", "-q", "-b",
                    "scratch-review", candidate], check=True)
    (base / RECORD_PATH).write_text(json.dumps(record_doc, indent=2),
                                    encoding="utf-8")
    subprocess.run(["git", "-C", str(base), "add", RECORD_PATH], check=True)
    subprocess.run(["git", "-C", str(base), "-c", "user.name=synthetic",
                    "-c", "user.email=synthetic@test", "commit", "-q", "-m",
                    "synthetic ratification record"], check=True)
    source_commit = git(base, "rev-parse", "HEAD")
    subprocess.run(["git", "-C", str(base), "checkout", "-q", "--detach",
                    candidate], check=True)

    trusted = {"source_commit": source_commit, "record_path": RECORD_PATH,
               "review_ref": "scratch-review"}
    att["ratification"] = dict(record_doc, source_commit=source_commit)
    return base, att, trusted, candidate, tree


def verify(att, base, trusted=None, candidate=None, mode="FINAL_RELEASE_ATTESTATION",
           **kwargs):
    from scripts.verify_release_attestation import verify_attestation
    return verify_attestation(att, base=str(base), mode=mode,
                              trusted_candidate=candidate,
                              trusted_ratification=trusted, **kwargs)


# ---------------------------------------------------------------------------
# section A — original 28-case probe, preserved byte-exact, run as subprocess

def section_a(temp):
    probe = SPEC_DIR / "original_probe.py"
    out = subprocess.run([sys.executable, str(probe)],
                         capture_output=True, text=True, cwd=str(ROOT),
                         env={**os.environ, "PYTHONPATH": str(ROOT)})
    try:
        data = json.loads(out.stdout)
    except Exception:
        record("A", "probe_execution", "clean-json", "failed",
               [out.stderr[-300:]])
        return
    matched = sum(1 for v in data.values()
                  if isinstance(v, dict) and v.get("expected") == v.get("observed"))
    total = sum(1 for v in data.values()
                if isinstance(v, dict) and "expected" in v)
    record("A", "original_probe_28_cases", f"{total}/{total}",
           f"{matched}/{total}",
           [k for k, v in data.items() if isinstance(v, dict)
            and "expected" in v and v["expected"] != v.get("observed")])


# ---------------------------------------------------------------------------
# section B — mode separation

def section_b(temp, base, att, trusted, candidate):
    bare = copy.deepcopy(att)
    bare["verification_log_hashes"] = {}
    bare.pop("ratification", None)
    p = verify(bare, base, mode="INVENTORY_PREFLIGHT", candidate=candidate)
    record("B", "preflight_without_measurements", "accept", verdict(p), p)

    p = verify(copy.deepcopy(att), base, mode="INVENTORY_PREFLIGHT",
               candidate=candidate)
    record("B", "preflight_with_full_package", "accept", verdict(p), p)

    p = verify(copy.deepcopy(att), base, mode="FINAL_RELEASE_ATTESTATION",
               trusted=trusted, candidate=candidate)
    record("B", "final_complete_authenticated", "accept", verdict(p), p)

    prelim = copy.deepcopy(att)
    prelim.pop("ratification", None)
    p = verify(prelim, base, mode="FINAL_RELEASE_ATTESTATION",
               trusted=trusted, candidate=candidate)
    record("B", "preliminary_fails_final", "reject", verdict(p), p)


# ---------------------------------------------------------------------------
# section C — final conformance: the consolidated defect classes

def section_c(temp, base, att, trusted, candidate, tree):
    def check(name, mutation=lambda b: None, trusted_in=trusted,
              candidate_in=candidate, expected="reject", **kwargs):
        b = copy.deepcopy(att)
        mutation(b)
        try:
            problems = verify(b, base, trusted=trusted_in,
                              candidate=candidate_in, **kwargs)
            obs = verdict(problems)
        except Exception as exc:
            # fail-closed: a raised exception is acceptable rejection behavior
            # for malformed input (including interface tightening such as the
            # removal of caller-selectable lane coverage) — but never counts
            # as acceptance; the positive controls guard against verifiers
            # that raise unconditionally
            problems = [f"fail-closed via {type(exc).__name__}: {exc}"]
            obs = "reject" if expected == "reject" else "exception"
        record("C", name, expected, obs, problems)

    check("synthetic_valid_control", expected="accept")

    lane = lambda b: b["verification_log_hashes"]["windows_mandatory"]
    check("wrong_lane_tree", lambda b: lane(b).update(candidate_tree_sha1="unrelated"))
    check("wrong_lane_candidate", lambda b: lane(b).update(candidate_commit="unrelated"))
    check("wrong_lane_inventory", lambda b: lane(b).update(inventory_sha256="unrelated"))
    for name in ("lifecycle_linux", "startup_linux",
                 "security_recovery_linux", "effect_binding_linux"):
        check("missing_" + name,
              lambda b, n=name: b["verification_log_hashes"].pop(n, None))
    for field in ("frozen_document_hashes", "attestation_bound_evidence_hashes"):
        check("single_" + field,
              lambda b, f=field: b.update(
                  {f: dict([next(iter(b[f].items()))])}))

        def unfamiliar(b, f=field):
            victim = Path(temp) / "unrecognized.bin"
            victim.write_bytes(b"unrecognized")
            b[f] = {str(victim): {"method": "sha256-binary",
                                  "sha256": hashlib.sha256(
                                      victim.read_bytes()).hexdigest()}}
        check("unrecognized_" + field, unfamiliar)
    for field in ("native_lifecycle_results", "test_environment",
                  "restricted_operating_profile"):
        check("empty_" + field, lambda b, f=field: b.update({f: {}}))
    check("caller_overrides_lane_coverage", lambda b: b.update(
        verification_log_hashes={"windows_mandatory": lane(b)}),
        required_lanes=["windows_mandatory"])
    check("candidate_from_attestation_only", candidate_in=None)
    check("no_trusted_review", trusted_in=None)
    for field in ("tree_sha1", "artifact_inventory_sha256",
                  "acceptance_contract_commit", "source_commit"):
        check("ratification_missing_" + field,
              lambda b, f=field: b["ratification"].pop(f, None))
        check("ratification_wrong_" + field,
              lambda b, f=field: b["ratification"].update({f: "unrelated"}))
    # self-generated authority: correct fields, but a bare mapping whose
    # source does not resolve in the review history — must never authenticate
    fake = {"source_commit": "1" * 40, "record_path": RECORD_PATH,
            "review_ref": "scratch-review"}
    check("self_generated_trusted_record", trusted_in=fake)
    # containment enforcement: the record commit is a child of the candidate,
    # so pointing the review ref at the candidate excludes it — verification
    # must require the source commit inside the trusted review history
    fake2 = dict(trusted, review_ref=candidate)
    check("record_outside_review_history", trusted_in=fake2)


# ---------------------------------------------------------------------------
# section D — preflight source integrity

def section_d(temp, base, att, candidate):
    # positive control: pristine preflight accepts without measurements
    bare = copy.deepcopy(att)
    bare["verification_log_hashes"] = {}
    bare.pop("ratification", None)
    try:
        p = verify(bare, base, mode="INVENTORY_PREFLIGHT", candidate=candidate)
        record("D", "preflight_pristine_positive", "accept", verdict(p), p)
    except Exception as exc:
        record("D", "preflight_pristine_positive", "accept", "exception",
               [str(exc)])

    # negative: edit a mandatory test file in a scratch copy — must reject
    clone = temp / "test-copy"
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout",
                    str(base), str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "checkout", "-q", "--detach",
                    candidate], check=True)
    victim = clone / "tests/test_objective_pipeline.py"
    victim.write_bytes(victim.read_bytes() + b"\n# synthetic changed fixture\n")
    try:
        p = verify(copy.deepcopy(bare), clone, mode="INVENTORY_PREFLIGHT",
                   candidate=candidate)
        record("D", "changed_mandatory_test_preflight", "reject", verdict(p), p)
    except Exception as exc:
        record("D", "changed_mandatory_test_preflight", "reject", "reject",
               [f"fail-closed via {type(exc).__name__}: {exc}"])

    # negative: committed inventory unavailability must fail closed —
    # unconditional source authority, not incidental rejection through
    # downstream missing-key effects
    from unittest.mock import patch
    from scripts import verify_release_attestation as v
    actual = v.committed_bytes

    def unavailable(repo_base, commit, path):
        if path == v.INV:
            raise FileNotFoundError(path)
        return actual(repo_base, commit, path)

    try:
        with patch.object(v, "committed_bytes", unavailable):
            p = verify(copy.deepcopy(bare), base, mode="INVENTORY_PREFLIGHT",
                       candidate=candidate)
        record("D", "committed_inventory_unavailable", "reject", verdict(p), p)
    except Exception as exc:
        record("D", "committed_inventory_unavailable", "reject", "reject",
               [f"fail-closed via {type(exc).__name__}: {exc}"])

    # negative: missing git objects entirely must fail closed
    empty = temp / "empty-repo"
    subprocess.run(["git", "init", "-q", str(empty)], check=True)
    try:
        p = verify(copy.deepcopy(bare), empty, mode="INVENTORY_PREFLIGHT",
                   candidate=candidate)
        record("D", "missing_git_objects_fail_closed", "reject", verdict(p), p)
    except Exception as exc:
        record("D", "missing_git_objects_fail_closed", "reject", "reject",
               [f"fail-closed via {type(exc).__name__}: {exc}"])


# ---------------------------------------------------------------------------
# section E — production CLI integration

def section_e(temp, base, att, trusted, candidate):
    full = temp / "full.json"
    full.write_text(json.dumps(att), encoding="utf-8")
    ref = temp / "trusted.json"
    ref.write_text(json.dumps(trusted), encoding="utf-8")

    def cli(fixture, mode, *extra):
        return subprocess.run(
            [sys.executable, "scripts/verify_release_attestation.py",
             str(fixture), mode, "--base", str(base), *extra],
            capture_output=True, text=True, cwd=str(base))

    # preflight CLI accepts pre-measurement data
    pre = copy.deepcopy(att)
    pre["verification_log_hashes"] = {}
    pre.pop("ratification", None)
    pf = temp / "preflight.json"
    pf.write_text(json.dumps(pre), encoding="utf-8")
    q = cli(pf, "INVENTORY_PREFLIGHT", "--trusted-candidate", candidate)
    record("E", "cli_preflight_accepts_pre_measurement", 0, q.returncode,
           [(q.stdout + q.stderr)[-200:]] if q.returncode else [])

    # final CLI rejects incomplete data
    q = cli(pf, "FINAL_RELEASE_ATTESTATION", "--trusted-candidate", candidate)
    record("E", "cli_final_rejects_incomplete", "nonzero",
           q.returncode if q.returncode else 0,
           [(q.stdout + q.stderr)[-200:]])

    # final CLI accepts the complete fixture only with separate trusted inputs
    q = cli(full, "FINAL_RELEASE_ATTESTATION",
            "--trusted-candidate", candidate,
            "--trusted-ratification", str(ref),
            "--review-ref", "scratch-review")
    record("E", "cli_final_complete_with_trusted_inputs", 0, q.returncode,
           [(q.stdout + q.stderr)[-200:]] if q.returncode else [])

    # the complete fixture without trusted inputs must fail
    q = cli(full, "FINAL_RELEASE_ATTESTATION")
    record("E", "cli_final_without_trusted_inputs", "nonzero",
           q.returncode if q.returncode else 0,
           [(q.stdout + q.stderr)[-200:]])

    # documented generation entry point exists and is executable
    entry = ROOT / "scripts/final_freeze_and_attest.py"
    if not entry.is_file():
        record("E", "generation_entry_point_exists", "present", "absent",
               ["scripts/final_freeze_and_attest.py does not exist"])
    else:
        q = subprocess.run([sys.executable, str(entry), "--help"],
                           capture_output=True, text=True, cwd=str(ROOT))
        record("E", "generation_entry_point_exists", 0, q.returncode,
               [(q.stdout + q.stderr)[-200:]] if q.returncode else [])


# ---------------------------------------------------------------------------

def normalize_expectations():
    """Map section-E numeric expectations onto comparability."""
    for key, val in results.items():
        exp, obs = val["expected"], val["observed"]
        if exp == "nonzero":
            val["matched"] = isinstance(obs, int) and obs != 0
        elif isinstance(exp, int):
            val["matched"] = obs == exp
        else:
            val["matched"] = exp == obs


def main():
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        Path("acceptance_results.json")
    with tempfile.TemporaryDirectory() as d:
        temp = Path(d)
        section_a(temp)
        try:
            base, att, trusted, candidate, tree = build_fixture(temp)
        except Exception as exc:
            for section in "BCDE":
                record(section, "fixture_construction", "built", "failed",
                       [f"{type(exc).__name__}: {exc}"])
        else:
            section_b(temp, base, att, trusted, candidate)
            section_c(temp, base, att, trusted, candidate, tree)
            section_d(temp, base, att, candidate)
            section_e(temp, base, att, trusted, candidate)
    normalize_expectations()
    matched = sum(1 for v in results.values() if v["matched"])
    total = len(results)
    report = {
        "specification": "acceptance-spec-v1",
        "candidate": subprocess.run(["git", "rev-parse", "HEAD"],
                                    capture_output=True, text=True,
                                    cwd=str(ROOT)).stdout.strip(),
        "matched": matched, "total": total,
        "all_matched": matched == total,
        "cases": results,
        "notice": "synthetic verifier testing only — no release authority",
    }
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"acceptance suite: {matched}/{total} cases matched "
          f"(report: {out_path})")
    for k, v in sorted(results.items()):
        if not v["matched"]:
            print(f"  UNMATCHED {k}: expected={v['expected']} "
                  f"observed={v['observed']}")
    return 0 if matched == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
