"""Task 3 verification — cross-platform manifest reproducibility."""
import sys, os, subprocess
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.release_manifest_lib import canonical_hash, verify_inventory, load_manifest, TEXT_METHOD, BINARY_METHOD


def test_crlf_lf_canonical_equivalence(tmp_path):
    """The same logical document checked out with CRLF (Windows) or LF
    (POSIX) must hash identically — the core reproducibility defect."""
    lf = tmp_path / "lf.md"; crlf = tmp_path / "crlf.md"
    lf.write_bytes("line one\nline two\n".encode())
    crlf.write_bytes("line one\r\nline two\r\n".encode())
    assert canonical_hash(str(lf))["sha256"] == canonical_hash(str(crlf))["sha256"]
    assert canonical_hash(str(lf))["method"] == TEXT_METHOD


def test_binary_exactness_preserved(tmp_path):
    """Binary artifacts hash exact bytes — normalization must never apply."""
    blob = bytes(range(256)) + b"\x00\r\n\r\n"
    f = tmp_path / "bin.dat"
    f.write_bytes(blob)
    import hashlib
    assert canonical_hash(str(f))["sha256"] == hashlib.sha256(blob).hexdigest()
    assert canonical_hash(str(f))["method"] == BINARY_METHOD


def test_manifest_verifies_clean():
    from scripts.verify_release_manifest import main
    assert main() == 0


def test_stale_detection_fails_loud(tmp_path):
    doc = tmp_path / "d.md"
    doc.write_bytes("original\n".encode())
    inv = {"d.md": canonical_hash(str(doc))}
    assert verify_inventory(inv, base=str(tmp_path)) == []
    doc.write_bytes("tampered\n".encode())
    stale = verify_inventory(inv, base=str(tmp_path))
    assert len(stale) == 1 and stale[0]["problem"] == "hash mismatch"


def test_revision_resolves_to_commit():
    m = load_manifest()
    out = subprocess.check_output(["git", "cat-file", "-t", m["revision"]]).decode().strip()
    assert out == "commit"
    assert m["artifact_inventory_required_before_qualification"] is True
    assert m["hash_method"] == "canonical-text-lf/binary-exact"
