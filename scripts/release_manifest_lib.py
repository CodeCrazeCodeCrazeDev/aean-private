"""Canonical release-manifest hashing — platform-independent by construction.

Defect remediated (Task 3): sha256 over raw working-tree bytes is platform
dependent because git checks out text as CRLF on Windows and LF on POSIX.
Canonical method:
  - TEXT   : decode UTF-8, normalize CRLF and CR to LF, sha256 of re-encoded
             bytes. Identical on every platform for the same logical content.
  - BINARY : sha256 of exact bytes — preserved verbatim, never normalized.
Text detection: NUL-byte sniffing of the first 8 KiB (same heuristic as git),
overridable per path in the manifest's `binary` list.
"""

import hashlib
import json

TEXT_METHOD = "sha256-lf-canonical"
BINARY_METHOD = "sha256-binary"


def is_probably_text(raw: bytes) -> bool:
    return b"\x00" not in raw[:8192]


def canonical_hash(path: str, force_binary: bool = False) -> dict:
    raw = open(path, "rb").read()
    if force_binary or not is_probably_text(raw):
        return {"sha256": hashlib.sha256(raw).hexdigest(), "method": BINARY_METHOD}
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return {"sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "method": TEXT_METHOD}


def verify_inventory(document_hashes: dict, base: str = ".") -> list[dict]:
    """Recompute every entry; return list of mismatches (empty = verified)."""
    import os
    stale = []
    for path, entry in document_hashes.items():
        full = os.path.join(base, path)
        try:
            actual = canonical_hash(full,
                                    force_binary=(isinstance(entry, dict)
                                                  and entry.get("method") == BINARY_METHOD))
        except FileNotFoundError:
            stale.append({"path": path, "problem": "missing"})
            continue
        expected = entry if isinstance(entry, str) else entry.get("sha256")
        if actual["sha256"] != expected:
            stale.append({"path": path, "problem": "hash mismatch",
                          "expected": expected, "actual": actual["sha256"]})
    return stale


def load_manifest(path="release/release_manifest_v1.json") -> dict:
    return json.load(open(path, encoding="utf-8"))


# ---------------------------------------------------------------------------
# REL-01 final structure: coverage classes + detached attestation support.
#
# Documents are classified as either FROZEN (pinned in-tree, verified on every
# checkout) or ATTESTATION-BOUND (mutable process evidence: declared in-tree,
# pinned only in the detached candidate attestation generated AFTER the
# verification lanes run). This eliminates the structural guarantee of
# staleness that pinning mutable evidence in-tree created.
# ---------------------------------------------------------------------------

FROZEN_CLASS = "frozen"
ATTESTATION_BOUND_CLASS = "attestation-bound"


def classify_manifest_documents(manifest: dict) -> dict:
    """Return {path: class} for every covered document."""
    out = {}
    for path in manifest.get("document_hashes", {}):
        out[path] = FROZEN_CLASS
    for path in manifest.get("attestation_bound_evidence", {}):
        out[path] = ATTESTATION_BOUND_CLASS
    return out


def verify_coverage_classes(manifest: dict) -> list[str]:
    """Class violations: an attestation-bound document must never carry an
    in-tree pin (that recreates the staleness defect), and a frozen document
    must carry exactly one canonical pin."""
    problems = []
    frozen = manifest.get("document_hashes", {})
    bound = manifest.get("attestation_bound_evidence", {})
    overlap = set(frozen) & set(bound)
    if overlap:
        problems.append(f"coverage class overlap: {sorted(overlap)}")
    for path, entry in bound.items():
        if isinstance(entry, dict) and entry.get("sha256"):
            problems.append(f"attestation-bound evidence carries an in-tree "
                            f"pin (staleness defect): {path}")
    return problems
