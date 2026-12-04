"""Verify a detached release attestation against a checkout.

Rejects: incorrect source identity, modified mandatory artifacts, stale
covered documentation, invalid evidence hashes, unexplained artifact
substitution. Git access is injectable for testing.
"""
import json
import os
import subprocess

from scripts.release_manifest_lib import canonical_hash


def default_git_resolver(commit_ref):
    def resolve():
        head = subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"]).decode().strip()
        return head, tree
    return resolve


def verify_attestation(attestation: dict, base: str = ".",
                       resolve_identity=None) -> list[str]:
    """Return list of rejection reasons; empty means verified."""
    problems = []
    if resolve_identity is None:
        resolve_identity = default_git_resolver(attestation.get("candidate_commit"))
    head, tree = resolve_identity()
    if head != attestation.get("candidate_commit"):
        problems.append(f"incorrect source identity: checkout at {head}, "
                        f"attestation covers {attestation.get('candidate_commit')}")
    if tree != attestation.get("candidate_tree_sha1"):
        problems.append("executable source-tree identity mismatch — the tree "
                        "is not the attested candidate")
    for path, entry in sorted(attestation.get("frozen_document_hashes", {}).items()):
        full = os.path.join(base, path)
        if not os.path.isfile(full):
            problems.append(f"covered documentation missing: {path}")
            continue
        actual = canonical_hash(full, force_binary=(entry.get("method") == "sha256-binary"))
        if actual["sha256"] != entry["sha256"]:
            problems.append(f"stale covered documentation: {path}")
    for path, entry in sorted(attestation.get("attestation_bound_evidence_hashes", {}).items()):
        full = os.path.join(base, path)
        if not os.path.isfile(full):
            problems.append(f"evidence missing (unexplained substitution): {path}")
            continue
        actual = canonical_hash(full, force_binary=(entry.get("method") == "sha256-binary"))
        if actual["sha256"] != entry["sha256"]:
            problems.append(f"invalid evidence hash: {path} — evidence was "
                            "modified after attestation")
    inv_path = os.path.join(base, "release/mandatory_release_inventory_v1.json")
    if os.path.isfile(inv_path):
        import hashlib
        actual_inv = hashlib.sha256(open(inv_path, "rb").read()).hexdigest()
        if actual_inv != attestation.get("mandatory_inventory_sha256"):
            problems.append("mandatory inventory modified after attestation")
    else:
        problems.append("mandatory inventory missing")
    for lane, entry in sorted(attestation.get("verification_log_hashes", {}).items()):
        full = os.path.join(base, entry["path"])
        if os.path.isfile(full):
            import hashlib
            if hashlib.sha256(open(full, "rb").read()).hexdigest() != entry["sha256"]:
                problems.append(f"verification log tampered: {lane}")
    bound = attestation.get("deferred_artifact_bindings", {})
    for path, binding in sorted(bound.items()):
        full = os.path.join(base, path)
        if not os.path.isfile(full):
            problems.append(f"deferred circular artifact missing: {path}")
            continue
        actual = canonical_hash(full, force_binary=(binding.get("method") == "sha256-binary"))
        if actual["sha256"] != binding["sha256"]:
            problems.append(f"deferred circular artifact modified: {path}")
    if os.path.isfile(inv_path):
        inv_doc = json.load(open(inv_path, encoding="utf-8"))
        for art in inv_doc.get("mandatory_artifacts", []):
            if art.get("hash_binding") == "detached-attestation"                     and art["path"] not in bound:
                problems.append(f"unenforced deferred binding — in-tree omission "
                                f"treated as acceptance is forbidden: {art['path']}")
    if attestation.get("independent_review_status", "").startswith("PENDING"):
        pass  # informational — status is not a defect, just not acceptance
    return problems


def main() -> int:
    path = "release/attestation/aean_v1_attestation_v1.json"
    if not os.path.isfile(path):
        print("no attestation present — the candidate has not been attested")
        return 1
    attestation = json.load(open(path, encoding="utf-8"))
    problems = verify_attestation(attestation)
    if problems:
        print("ATTESTATION VERIFICATION FAILED")
        for p in problems:
            print(" -", p)
        return 1
    print(f"ATTESTATION VERIFIED: candidate {attestation['candidate_commit'][:12]}, "
          f"{len(attestation['frozen_document_hashes'])} frozen documents, "
          f"{len(attestation['attestation_bound_evidence_hashes'])} evidence records")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
