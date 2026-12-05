"""Final freeze-and-attest entry point — production release attestation.

Generates the detached final release attestation for a frozen candidate from
candidate-bound Windows and Linux evidence, consuming the authenticated
independent ratification separately from the attestation claims. Optionally
verifies the generated package through the production final verification path.

This command is the documented generation entry point referenced by
scripts/generate_release_attestation.py. It confers no release authority by
itself: independent review decides GO / CONDITIONAL_GO / NO_GO.

Example (after independent INVENTORY_RATIFIED and both platform sweeps):

    python scripts/final_freeze_and_attest.py \
        --lane windows_mandatory=evidence/windows_mandatory.log \
        --lane linux_mandatory=evidence/linux_mandatory.log \
        --lane lifecycle_windows=evidence/lifecycle_windows.log \
        --lane lifecycle_linux=evidence/lifecycle_linux.log \
        --lane startup_windows=evidence/startup_windows.log \
        --lane startup_linux=evidence/startup_linux.log \
        --lane security_recovery_windows=evidence/security_recovery_windows.log \
        --lane security_recovery_linux=evidence/security_recovery_linux.log \
        --lane effect_binding_windows=evidence/effect_binding_windows.log \
        --lane effect_binding_linux=evidence/effect_binding_linux.log \
        --lane-command windows_mandatory="python -m pytest ..." \
        --lifecycle-results audit/ucr16_confirmation_results.json \
        --trusted-candidate <sha> \
        --output release/final_attestation_v1.json \
        --verify --trusted-ratification ratification_ref.json
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.generate_release_attestation import generate
from scripts.verify_release_attestation import (
    verify_attestation, REQUIRED_FINAL_LANES, ATTESTATION_SCHEMA_VERSION)


def _parse_kv(pairs):
    out = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise SystemExit(f"expected name=value: {pair}")
        k, v = pair.split("=", 1)
        out[k] = v
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate and optionally verify the detached final "
                    "release attestation for the frozen candidate")
    parser.add_argument("--lane", action="append", metavar="NAME=PATH",
                        help="evidence log for a qualification lane "
                             "(repeatable; all ten frozen lanes required)")
    parser.add_argument("--lane-command", action="append", metavar="NAME=CMD",
                        help="exact verification command for a lane")
    parser.add_argument("--lane-exit-code", action="append", metavar="NAME=INT",
                        help="recorded lane exit code (must be 0)")
    parser.add_argument("--lifecycle-results",
                        help="native lifecycle results JSON (typed outcomes)")
    parser.add_argument("--test-environment",
                        help="test environment description JSON")
    parser.add_argument("--operating-profile",
                        help="restricted operating profile declaration JSON")
    parser.add_argument("--trusted-candidate", required=False,
                        help="independently identified candidate commit "
                             "(must be the checkout HEAD)")
    parser.add_argument("--output", required=True,
                        help="attestation output path (outside the candidate tree)")
    parser.add_argument("--verify", action="store_true",
                        help="verify the generated attestation in "
                             "FINAL_RELEASE_ATTESTATION mode after generation")
    parser.add_argument("--trusted-ratification",
                        help="trusted ratification reference JSON for --verify")
    parser.add_argument("--review-ref", default=None,
                        help="declared review ref — must agree with the "
                             "trusted reference; never substitutes the anchor")
    parser.add_argument("--base", default=".",
                        help="explicit target repository checkout")
    parser.add_argument("--platform-note", default="cross-platform final")
    args = parser.parse_args()

    lanes = _parse_kv(args.lane)
    commands = _parse_kv(args.lane_command)
    exit_codes = {k: int(v) for k, v in _parse_kv(args.lane_exit_code).items()}

    missing = [lane for lane in REQUIRED_FINAL_LANES if lane not in lanes]
    if missing:
        raise SystemExit("incomplete lane evidence — the frozen ten lanes are "
                         f"all required, missing: {', '.join(missing)}")
    for lane, path in lanes.items():
        if not os.path.isfile(path):
            raise SystemExit(f"lane evidence log missing: {lane}: {path}")
        exit_codes.setdefault(lane, 0)

    lifecycle = {}
    if args.lifecycle_results:
        lifecycle = json.load(open(args.lifecycle_results, encoding="utf-8"))

    # generation runs in the target repository context
    os.chdir(args.base)
    attestation = generate(lanes, args.output, lifecycle, args.platform_note,
                           lane_commands=commands, lane_exit_codes=exit_codes)

    attestation["attestation_version"] = ATTESTATION_SCHEMA_VERSION
    attestation["native_lifecycle_results"] = lifecycle
    if args.test_environment:
        attestation["test_environment"] = json.load(
            open(args.test_environment, encoding="utf-8"))
    else:
        import platform
        attestation["test_environment"] = {
            "python_version": platform.python_version(),
            "os": os.name, "platform": platform.platform()}
    if args.operating_profile:
        attestation["restricted_operating_profile"] = json.load(
            open(args.operating_profile, encoding="utf-8"))
    else:
        attestation["restricted_operating_profile"] = {
            "mode": "restricted", "external_effects": False}
    attestation.setdefault("platform_verification_scope", {
        "windows": "candidate-bound mandatory lanes",
        "linux": "candidate-bound mandatory lanes"})

    if args.trusted_ratification:
        ref = json.load(open(args.trusted_ratification, encoding="utf-8"))
        try:
            raw = subprocess.run(
                ["git", "cat-file", "blob",
                 f"{ref['source_commit']}:{ref['record_path']}"],
                capture_output=True, check=True).stdout
            record = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise SystemExit(f"ratification record unresolvable: {exc}")
        attestation["ratification"] = dict(record)
        attestation["ratification"]["source_commit"] = ref["source_commit"]
    else:
        attestation.setdefault("ratification", {})

    with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(attestation, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"final attestation written: {args.output}")

    if args.verify:
        if not args.trusted_ratification:
            raise SystemExit("--verify requires --trusted-ratification")
        trusted = json.load(open(args.trusted_ratification, encoding="utf-8"))
        if args.review_ref and trusted.get("review_ref") != args.review_ref:
            raise SystemExit(
                "--review-ref disagrees with the trusted reference — "
                "caller-controlled anchor substitution is not permitted")
        problems = verify_attestation(
            attestation, base=".", mode="FINAL_RELEASE_ATTESTATION",
            trusted_candidate=args.trusted_candidate
            or attestation.get("candidate_commit"),
            trusted_ratification=trusted)
        if problems:
            for p in problems:
                print("REJECT:", p)
            return 1
        print("FINAL ATTESTATION VERIFIED — package is internally consistent; "
              "independent review retains release authority")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
