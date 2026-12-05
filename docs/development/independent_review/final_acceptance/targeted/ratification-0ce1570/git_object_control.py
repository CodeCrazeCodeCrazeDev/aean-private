"""Check whether a pinned synthetic review object is read by its real identity."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from acceptance_suite import build_fixture

with tempfile.TemporaryDirectory() as directory:
    temp = Path(directory)
    base, att, trusted, candidate, _ = build_fixture(temp)

    def git(*args):
        return subprocess.check_output(["git", "-C", str(base), *args], text=True).strip()

    valid = trusted["source_commit"]
    git("checkout", "-qb", "pinned-review", candidate)
    record = dict(att["ratification"], decision="INVENTORY_REJECTED")
    target = base / trusted["record_path"]
    target.write_text(json.dumps(record), encoding="utf-8")
    git("add", trusted["record_path"])
    git("-c", "user.name=synthetic", "-c", "user.email=synthetic@test",
        "commit", "-qm", "Synthetic independent rejection")
    pinned = git("rev-parse", "HEAD")
    git("checkout", "-q", "--detach", candidate)

    trusted.update(source_commit=pinned, review_ref="pinned-review", review_anchor_commit=pinned)
    att["ratification"]["source_commit"] = pinned
    ref_path = temp / "trust.json"
    att_path = temp / "claim.json"
    ref_path.write_text(json.dumps(trusted), encoding="utf-8")
    att_path.write_text(json.dumps(att), encoding="utf-8")

    def verify(name, environment):
        outcomes = {}
        for mode in ([], ["-O"]):
            command = [sys.executable, *mode, "scripts/verify_release_attestation.py", str(att_path),
                       "FINAL_RELEASE_ATTESTATION", "--base", str(base), "--trusted-candidate",
                       candidate, "--trusted-ratification", str(ref_path)]
            child = subprocess.run(command, env=environment, text=True, capture_output=True)
            outcomes["optimized" if mode else "normal"] = [child.returncode, child.stdout, child.stderr]
        print(json.dumps({name: outcomes}))

    verify("original_pinned_rejection", os.environ)
    git("update-ref", f"refs/independent-review-fixture/{pinned}", valid)
    environment = dict(os.environ, GIT_REPLACE_REF_BASE="refs/independent-review-fixture/")
    verify("environment_selects_replacement_for_pinned_commit", environment)
    verify("replacement_disabled", dict(environment, GIT_NO_REPLACE_OBJECTS="1"))
