"""Cross-platform release-manifest verifier.

Recomputes canonical document hashes and validates the frozen-revision
requirement. Exit nonzero on any mismatch — a stale manifest is a release
defect, never a warning. Usage: PYTHONPATH=. python scripts/verify_release_manifest.py
"""

import json
import subprocess
import sys

from scripts.release_manifest_lib import verify_inventory, load_manifest


def main() -> int:
    manifest = load_manifest()
    problems = []

    revision = manifest.get("revision")
    if not revision or len(str(revision)) < 7:
        problems.append("manifest revision is missing or not a commit reference")
    else:
        try:
            subprocess.check_output(["git", "cat-file", "-t", revision],
                                    stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            problems.append(f"revision {revision} does not resolve to a commit object")

    if manifest.get("hash_method") != "canonical-text-lf/binary-exact":
        problems.append("hash_method declaration missing — platform-dependent "
                        "hashing is not reproducible")

    stale = verify_inventory(manifest.get("document_hashes", {}))
    problems.extend(f"document stale: {s['path']} ({s['problem']})" for s in stale)

    from scripts.release_manifest_lib import verify_coverage_classes
    problems.extend(verify_coverage_classes(manifest))

    # every attestation-bound evidence file must at least EXIST and be
    # declared — silent disappearance is a substitution defect
    import os
    for path in manifest.get("attestation_bound_evidence", {}):
        if not os.path.isfile(path):
            problems.append(f"attestation-bound evidence missing: {path}")

    if not manifest.get("artifact_inventory_required_before_qualification"):
        problems.append("frozen source revision + reproducible inventory requirement undeclared")

    if problems:
        print("MANIFEST VERIFICATION FAILED")
        for p in problems:
            print(" -", p)
        return 1
    print(f"MANIFEST VERIFIED: {len(manifest['document_hashes'])} documents, "
          f"revision {revision}, canonical hashing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
