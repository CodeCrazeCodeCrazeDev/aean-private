"""Every frozen manifest's pinned files must hash-match the tree.

A source-code change to a pinned file without a re-pin breaks the
Gate-A receipt chain (tranche-103 miss: `ops/software_selection.py`
changed while `evaluation/software_selection_v1/manifest.json` still
held the old hash — 15 downstream gate_a tests failed). This test
turns that silent drift into a focused-run failure. Historical
superseded suites whose pinned files legitimately moved are exempted
by an explicit allowlist with a recorded reason.
"""
import glob
import hashlib
import json
import os

import pytest

# Suites superseded by a newer frozen run: the manifest documents the
# historical state and is not expected to match the live tree.
SUPERSEDED = {
    "evaluation/outcome_order_e2e_v1/manifest.json":
        "superseded by outcome_order_e2e_v2 — historical pin set",
}


def _manifests():
    for m in sorted(
            glob.glob("evaluation/*/manifest*.json")
            + glob.glob("evaluation/*/*/manifest*.json")):
        yield m.replace("\\", "/")


@pytest.mark.parametrize("manifest", list(_manifests()))
def test_manifest_files_hash_match(manifest):
    if manifest in SUPERSEDED:
        pytest.skip(SUPERSEDED[manifest])
    data = json.load(open(manifest, encoding="utf-8"))
    files = data.get("files", {})
    assert files, f"{manifest} pins no files"
    base = os.path.dirname(manifest)
    mismatches = []
    for path, want in files.items():
        full = path if os.path.exists(path) else os.path.join(base, path)
        if not os.path.exists(full):
            mismatches.append(f"{path} missing")
            continue
        got = hashlib.sha256(open(full, "rb").read()).hexdigest()
        if got != want:
            mismatches.append(path)
    assert not mismatches, (
        f"{manifest} drifted: {mismatches} — re-pin the frozen "
        "evidence or fix the source")
