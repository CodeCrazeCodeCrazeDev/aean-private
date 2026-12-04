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


def default_blob_resolver(base: str = "."):
    def resolve(commit, path):
        out = subprocess.run(
            ["git", "-C", base, "rev-parse", f"{commit}:{path}"],
            capture_output=True, text=True)
        if out.returncode != 0:
            raise RuntimeError(f"git blob resolution failed: {commit}:{path}")
        return out.stdout.strip()
    return resolve


def verify_attestation(attestation: dict, base: str = ".",
                       resolve_identity=None, resolve_blob=None) -> list[str]:
    """Return list of rejection reasons; empty means verified."""
    problems = []
    if resolve_identity is None:
        resolve_identity = default_git_resolver(attestation.get("candidate_commit"))
    if resolve_blob is None:
        resolve_blob = default_blob_resolver(base)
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
        if attestation.get("mandatory_inventory_hash_method") != "sha256-lf-canonical":
            problems.append("incorrect inventory hash policy — canonical LF required")
        actual_inv = canonical_hash(inv_path)["sha256"]
        if actual_inv != attestation.get("mandatory_inventory_sha256"):
            problems.append("mandatory inventory modified after attestation")
        else:
            inv_check = json.load(open(inv_path, encoding="utf-8"))
            if inv_check.get("node_ids_sha256") != attestation.get(
                    "mandatory_node_ids_sha256"):
                problems.append("mandatory node-list identity mismatch")
            if (inv_check.get("dependency_identity") or {}).get(
                    "requirements_sha256") != attestation.get(
                    "dependency_inventory_sha256"):
                problems.append("dependency inventory identity mismatch")
    else:
        problems.append("mandatory inventory missing")
    for lane, entry in sorted(attestation.get("verification_log_hashes", {}).items()):
        full = os.path.join(base, entry["path"])
        if not os.path.isfile(full):
            problems.append(f"declared verification log missing: {lane}")
            continue
        import hashlib
        if hashlib.sha256(open(full, "rb").read()).hexdigest() != entry["sha256"]:
            problems.append(f"verification log tampered: {lane}")
        if not entry.get("command"):
            problems.append(f"verification lane missing required command: {lane}")
        if entry.get("exit_code") != 0:
            problems.append(f"verification lane failed or missing exit code: {lane}")
    bound = attestation.get("deferred_artifact_bindings", {})
    for path, binding in sorted(bound.items()):
        blob = binding.get("blob")
        if not blob or not isinstance(blob, str) or len(blob) != 40:
            problems.append(f"missing or malformed blob identity in deferred "
                            f"binding: {path}")
        else:
            try:
                actual_blob = resolve_blob(attestation.get("candidate_commit"), path)
            except Exception:
                actual_blob = None
                problems.append(f"git blob resolution failed closed: {path}")
            if actual_blob is not None and actual_blob != blob:
                problems.append(f"deferred artifact blob substitution: {path} — "
                                f"content digest cannot compensate for wrong "
                                f"git blob identity")
        if binding.get("method") not in ("sha256-lf-canonical", "sha256-binary"):
            problems.append(f"unexpected deferred hash policy: {path}")
        full = os.path.join(base, path)
        if not os.path.isfile(full):
            problems.append(f"deferred circular artifact missing: {path}")
            continue
        actual = canonical_hash(full, force_binary=(binding.get("method") == "sha256-binary"))
        if actual["sha256"] != binding["sha256"]:
            problems.append(f"deferred circular artifact modified: {path}")
    if os.path.isfile(inv_path):
        inv_doc = json.load(open(inv_path, encoding="utf-8"))
        expected_deferred = {a["path"] for a in inv_doc.get("mandatory_artifacts", [])
                             if a.get("hash_binding") == "detached-attestation"}
        for art_path in sorted(expected_deferred):
            if art_path not in bound:
                problems.append(f"unenforced deferred binding — in-tree omission "
                                f"treated as acceptance is forbidden: {art_path}")
        for extra in sorted(set(bound) - expected_deferred):
            problems.append(f"unexpected deferred binding not declared by the "
                            f"inventory: {extra}")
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
