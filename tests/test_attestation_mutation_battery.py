"""Comprehensive attestation mutation battery — REL-01 final integrity.

Positive control: a valid candidate-bound synthetic attestation. Every
security-relevant field is independently mutated; every mutation must be
rejected. Non-mandatory supporting preflight tests (ratification-gated for
mandatory inclusion)."""
import copy
import hashlib
import json
import os

import pytest

from scripts.generate_release_attestation import generate
from scripts.verify_release_attestation import verify_attestation

DEF_MAN = "release/release_manifest_v1.json"
DEF_REG = "release/remediation_register_v1.json"


def lanes(tmp_path):
    logs = {}
    cmds, codes = {}, {}
    # lane names aligned with the consolidated acceptance contract: both
    # platform mandatory lanes are required in structural verification
    for lane in ("windows_mandatory", "linux_mandatory",
                 "lifecycle", "startup", "focused_adversarial"):
        p = tmp_path / f"{lane}.log"
        p.write_text(f"{lane} log\n", encoding="utf-8")
        rel = os.path.relpath(str(p), ".").replace("\\", "/")
        logs[lane] = rel
        cmds[lane] = f"python -m pytest {lane}"
        codes[lane] = 0
    return logs, cmds, codes


def valid_attestation(tmp_path):
    logs, cmds, codes = lanes(tmp_path)
    out = tmp_path / "att.json"
    generate(logs, str(out), {"cases": 20, "qualified": True},
             "windows-test", lane_commands=cmds, lane_exit_codes=codes)
    att = json.loads(open(out, encoding="utf-8").read())
    # structural verification requires an internally consistent ratification
    # block — synthetic test authority, no release significance
    att["independent_inventory_ratification"] = {
        "synthetic": True, "candidate": att["candidate_commit"]}
    return att


def problems_for(att, tmp_path):
    return verify_attestation(att, base=".")


def test_positive_control_passes(tmp_path):
    att = valid_attestation(tmp_path)
    assert problems_for(att, tmp_path) == []


MUTATIONS = [
    ("candidate_identity", lambda a: a.update(candidate_commit="0" * 40)),
    ("tree_identity", lambda a: a.update(candidate_tree_sha1="0" * 40)),
    ("inventory_identity", lambda a: a.update(mandatory_inventory_sha256="0" * 64)),
    ("inventory_hash_method", lambda a: a.update(mandatory_inventory_hash_method="sha256-binary")),
    ("inventory_method_missing", lambda a: a.pop("mandatory_inventory_hash_method", None)),
    ("node_list_identity", lambda a: a.update(mandatory_node_ids_sha256="0" * 64)),
    ("dependency_identity", lambda a: a.update(dependency_inventory_sha256="0" * 64)),
    ("deferred_manifest_blob", lambda a: a["deferred_artifact_bindings"][DEF_MAN].update(blob="0" * 40)),
    ("deferred_register_blob", lambda a: a["deferred_artifact_bindings"][DEF_REG].update(blob="0" * 40)),
    ("deferred_blob_missing", lambda a: a["deferred_artifact_bindings"][DEF_MAN].pop("blob", None)),
    ("deferred_blob_malformed", lambda a: a["deferred_artifact_bindings"][DEF_MAN].update(blob="xyz")),
    ("deferred_manifest_digest", lambda a: a["deferred_artifact_bindings"][DEF_MAN].update(sha256="0" * 64)),
    ("deferred_hash_policy", lambda a: a["deferred_artifact_bindings"][DEF_MAN].update(method="md5")),
    ("deferred_binding_missing", lambda a: a["deferred_artifact_bindings"].pop(DEF_MAN)),
    ("deferred_binding_unexpected", lambda a: a["deferred_artifact_bindings"].update(
        {"release/evil.json": {"blob": "0" * 40, "sha256": "0" * 64, "method": "sha256-lf-canonical"}})),
    ("log_hash", lambda a: next(iter(a["verification_log_hashes"].values())).update(sha256="0" * 64)),
    ("log_missing_field_command", lambda a: next(iter(a["verification_log_hashes"].values())).pop("command", None)),
    ("log_exit_code_nonzero", lambda a: next(iter(a["verification_log_hashes"].values())).update(exit_code=1)),
    ("log_exit_code_missing", lambda a: next(iter(a["verification_log_hashes"].values())).pop("exit_code", None)),
    ("frozen_doc_digest", lambda a: next(iter(a["frozen_document_hashes"].values())).update(sha256="0" * 64)),
]


@pytest.mark.parametrize("name,mutate", MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_mutation_rejected(tmp_path, name, mutate):
    att = valid_attestation(tmp_path)
    mutate(att)
    assert problems_for(att, tmp_path) != [], f"mutation accepted: {name}"


def test_missing_declared_log_rejected(tmp_path):
    att = valid_attestation(tmp_path)
    victim = next(iter(att["verification_log_hashes"].values()))["path"]
    os.remove(victim)
    assert any("missing" in p for p in problems_for(att, tmp_path))


def test_crlf_inventory_representation_still_verifies(tmp_path):
    """Canonical LF policy: rewriting the inventory checkout to CRLF must not
    invalidate the attestation."""
    att = valid_attestation(tmp_path)
    raw = open("release/mandatory_release_inventory_v1.json", "rb").read()
    try:
        lf = raw.replace(b"\r\n", b"\n")
        open("release/mandatory_release_inventory_v1.json", "wb").write(
            lf.replace(b"\n", b"\r\n"))
        assert problems_for(att, tmp_path) == []
    finally:
        open("release/mandatory_release_inventory_v1.json", "wb").write(raw)


def test_mutation_matrix_machine_readable(tmp_path):
    matrix = {}
    for name, mutate in MUTATIONS:
        att = valid_attestation(tmp_path)
        mutate(att)
        observed = problems_for(att, tmp_path)
        matrix[name] = {"expected": "rejected",
                        "observed": "rejected" if observed else "accepted",
                        "pass": bool(observed)}
    assert all(v["pass"] for v in matrix.values())
    out = os.path.join("build", "mutation_matrix.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(matrix, open(out, "w", encoding="utf-8"), indent=1)
