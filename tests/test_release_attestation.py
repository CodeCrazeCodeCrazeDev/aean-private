"""REL-01 acceptance — the attestation verifier rejects every defect class."""
import sys, os, json, copy
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from scripts.verify_release_attestation import verify_attestation
from scripts.release_manifest_lib import canonical_hash


@pytest.fixture
def attested_tree(tmp_path):
    """A minimal attested tree: candidate commit 'abc123', one frozen doc,
    one evidence file, the inventory."""
    os.makedirs(tmp_path / "release")
    doc = tmp_path / "release" / "frozen_doc.md"
    doc.write_bytes(b"frozen content\n")
    ev = tmp_path / "release" / "evidence.json"
    ev.write_bytes(b'{"result": "final"}\n')
    inv = tmp_path / "release" / "mandatory_release_inventory_v1.json"
    inv.write_bytes(b'{"inventory": true}\n')
    import hashlib
    attestation = {
        "candidate_commit": "abc123",
        "candidate_tree_sha1": "tree456",
        "frozen_document_hashes": {
            "release/frozen_doc.md": canonical_hash(str(doc))},
        "attestation_bound_evidence_hashes": {
            "release/evidence.json": canonical_hash(str(ev))},
        "mandatory_inventory_sha256": canonical_hash(str(inv))["sha256"],
        "mandatory_inventory_hash_method": "sha256-lf-canonical",
        "verification_log_hashes": {},
        "independent_review_status": "PENDING",
    }
    resolver = lambda: ("abc123", "tree456")
    return attestation, str(tmp_path), resolver


def test_valid_attestation_verifies(attested_tree):
    att, base, resolver = attested_tree
    assert verify_attestation(att, base=base, resolve_identity=resolver) == []


def test_incorrect_source_identity_rejected(attested_tree):
    att, base, _ = attested_tree
    wrong = lambda: ("different-commit", "tree456")
    problems = verify_attestation(att, base=base, resolve_identity=wrong)
    assert any("incorrect source identity" in p for p in problems)


def test_tree_mismatch_rejected(attested_tree):
    att, base, _ = attested_tree
    wrong = lambda: ("abc123", "different-tree")
    problems = verify_attestation(att, base=base, resolve_identity=wrong)
    assert any("source-tree identity mismatch" in p for p in problems)


def test_modified_mandatory_artifact_rejected(attested_tree):
    att, base, resolver = attested_tree
    inv = os.path.join(base, "release", "mandatory_release_inventory_v1.json")
    open(inv, "wb").write(b'{"inventory": "tampered"}\n')
    problems = verify_attestation(att, base=base, resolve_identity=resolver)
    assert any("inventory modified" in p for p in problems)


def test_stale_covered_documentation_rejected(attested_tree):
    att, base, resolver = attested_tree
    doc = os.path.join(base, "release", "frozen_doc.md")
    open(doc, "wb").write(b"edited after attestation\n")
    problems = verify_attestation(att, base=base, resolve_identity=resolver)
    assert any("stale covered documentation" in p for p in problems)


def test_invalid_evidence_hash_rejected(attested_tree):
    att, base, resolver = attested_tree
    ev = os.path.join(base, "release", "evidence.json")
    open(ev, "wb").write(b'{"result": "modified post-hoc"}\n')
    problems = verify_attestation(att, base=base, resolve_identity=resolver)
    assert any("invalid evidence hash" in p for p in problems)


def test_unexplained_substitution_rejected(attested_tree):
    att, base, resolver = attested_tree
    os.remove(os.path.join(base, "release", "evidence.json"))
    problems = verify_attestation(att, base=base, resolve_identity=resolver)
    assert any("unexplained substitution" in p for p in problems)


def test_lf_crlf_equivalent_document_accepted(attested_tree):
    att, base, resolver = attested_tree
    doc = os.path.join(base, "release", "frozen_doc.md")
    open(doc, "wb").write(b"frozen content\r\n")  # CRLF checkout of same text
    assert verify_attestation(att, base=base, resolve_identity=resolver) == []
