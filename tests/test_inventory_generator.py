"""Regression coverage for the mandatory-inventory generator itself.

Non-mandatory: not part of the ratified 698-node selection — adding these to
the mandatory surface would require independent ratification. They guard the
canonical-pin policy, circular deferred binding and consumer audit that the
INVENTORY_REJECTED record at ratification-5e53fe6 demanded.
"""
import hashlib
import json
import subprocess

import pytest

from scripts.build_mandatory_inventory import canonical_pin

INV = "release/mandatory_release_inventory_v1.json"


def inventory():
    return json.load(open(INV, encoding="utf-8"))


def test_testfile_pins_equal_committed_blob_content():
    """Every test-file pin must be reproducible from the committed blob —
    the ratification-rejection defect was pins generated from a dirty or
    CRLF working tree."""
    inv = inventory()
    mismatches = []
    for path, pin in inv["test_file_sha256"].items():
        blob = subprocess.check_output(["git", "show", f"HEAD:{path}"])
        lf = blob.replace(b"\r\n", b"\n")
        if hashlib.sha256(lf).hexdigest() != pin:
            mismatches.append(path)
    assert not mismatches, f"pins not reproducible from committed blobs: {mismatches}"


def test_requirements_pin_is_canonical_lf():
    inv = inventory()
    blob = subprocess.check_output(["git", "show", "HEAD:release/requirements-v1.txt"])
    lf = blob.replace(b"\r\n", b"\n")
    assert inv["dependency_identity"]["requirements_sha256"] == \
        hashlib.sha256(lf).hexdigest()


def test_canonical_pin_rejects_working_tree_disagreement(tmp_path, monkeypatch):
    """A dirty working tree must fail the build rather than produce a stale
    pin — the objective_pipeline rejection root cause."""
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    (tmp_path / "f.txt").write_text("committed\n", encoding="utf-8")
    subprocess.run(["git", "add", "f.txt"], check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-q", "-m", "add"], check=True)
    (tmp_path / "f.txt").write_text("modified\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        canonical_pin("f.txt")


def test_circular_entries_omit_in_tree_pin_and_declare_attestation_binding():
    inv = inventory()
    for art in inv["mandatory_artifacts"]:
        if art["role"] in ("release-manifest", "process-evidence"):
            assert art.get("hash_binding") == "detached-attestation", art["path"]
            assert "producing_blob" not in art, f"circular pin embedded: {art['path']}"
            assert "sha256" not in art
            assert art.get("pin_omission_reason")
        else:
            assert art.get("producing_blob"), art["path"]
            assert art.get("sha256"), art["path"]


def test_artifact_blob_identities_match_head():
    inv = inventory()
    bad = []
    for art in inv["mandatory_artifacts"]:
        blob = art.get("producing_blob")
        if not blob:
            continue
        actual = subprocess.check_output(
            ["git", "rev-parse", f"HEAD:{art['path']}"], text=True).strip()
        if actual != blob:
            bad.append(art["path"])
    assert not bad, f"blob identity drift: {bad}"


def test_direct_read_fixtures_have_consumer_records():
    inv = inventory()
    direct = ["audit/gate_a_status_v1.json",
              "audit/minimum_viable_implementation_v1.json",
              "templates/gate_a_participant_pack_v1.json"]
    arts = {a["path"]: a for a in inv["mandatory_artifacts"]}
    for path in direct:
        assert path in arts, f"fixture not inventoried: {path}"
        assert arts[path].get("consumed_by"), f"no consumers recorded: {path}"


def test_startup_command_references_existing_script():
    import os
    inv = inventory()
    assert "scripts/startup_verification.py" in \
        inv["startup_and_lifecycle_checks"]["startup"]
    assert os.path.isfile("scripts/startup_verification.py")


def test_node_selection_unchanged_ratified_surface():
    inv = inventory()
    assert inv["test_node_count"] == 698
    assert len(set(inv["test_node_ids"])) == 698
    assert inv["node_ids_sha256"] == hashlib.sha256(
        "\n".join(inv["test_node_ids"]).encode()).hexdigest()
