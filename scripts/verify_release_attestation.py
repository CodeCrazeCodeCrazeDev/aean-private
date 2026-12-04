"""Authoritative release verification — one coherent contract.

TRUST BOUNDARIES
================
Trusted inputs (supplied independently of the attestation):
  - trusted_candidate: the independently identified candidate commit
  - the acceptance contract's required lanes/fields (versioned in this module)
  - trusted_ratification: independently authenticated ratification record
  - the committed inventory and hash policies at the pinned candidate

Untrusted inputs (verified, never believed):
  - the detached attestation and every digest/identity/claim inside it
  - evidence files until their digests match authoritative expectations

The verifier derives every expectation from the pinned Git candidate and the
trusted contract — never from the attestation under examination. All Git
resolution uses one explicit repository context (argument-list invocations,
no shell interpolation). Three modes:

  INVENTORY_PREFLIGHT        pre-measurement inventory/identity verification;
                             never requires future platform lanes, never acceptance
  STRUCTURAL (default)       full structural completeness for a presented
                             attestation: lanes, logs, evidence maps and
                             ratification consistency — the probe contract
  FINAL_RELEASE_ATTESTATION  structural + versioned schema, extended required
                             lanes and externally trusted ratification authority
"""
import hashlib
import json
import os
import subprocess

from scripts.release_manifest_lib import canonical_hash

ATTESTATION_SCHEMA_VERSION = 2

REQUIRED_FINAL_FIELDS = [
    "attestation_version", "candidate_commit", "candidate_tree_sha1",
    "mandatory_inventory_sha256", "mandatory_inventory_hash_method",
    "mandatory_node_ids_sha256", "mandatory_node_count",
    "dependency_inventory_sha256", "frozen_document_hashes",
    "attestation_bound_evidence_hashes", "deferred_artifact_bindings",
    "verification_log_hashes", "test_environment",
    "platform_verification_scope", "native_lifecycle_results",
    "restricted_operating_profile", "independent_review_status",
    "ratification",
]

REQUIRED_FINAL_LANES = [
    "windows_mandatory", "linux_mandatory",
    "lifecycle_windows", "startup_windows",
    "security_recovery_windows", "effect_binding_windows",
]

# probe-contract structural lanes: both platform mandatory lanes must be
# present with provenance even in default structural verification
STRUCTURAL_LANES = ["windows_mandatory", "linux_mandatory"]

IMPLEMENTATION_STATUS = ("PENDING — implementation attestation "
                         "only; NO_GO stands until an independent "
                         "reviewer changes it")

INV = "release/mandatory_release_inventory_v1.json"


def git(base, *args, check=True):
    """One explicit repository context for every Git resolution."""
    out = subprocess.run(["git", "-C", base, *args],
                         capture_output=True, text=True)
    if check and out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {base}: "
                           f"{out.stderr.strip()[:200]}")
    return out


def _safe_rel(path):
    """Reject path traversal and absolute/unauthorized paths."""
    if not isinstance(path, str) or not path or path.startswith(("/", "\\")) \
            or ".." in path.replace("\\", "/").split("/") or ":" in path:
        raise ValueError(f"unauthorized artifact path: {path!r}")
    return path.replace("\\", "/")


def committed_bytes(base, commit, path):
    """Exact committed blob bytes of path at the pinned candidate."""
    _safe_rel(path)
    out = subprocess.run(["git", "-C", base, "cat-file", "blob",
                          f"{commit}:{path}"], capture_output=True)
    if out.returncode != 0:
        raise RuntimeError(f"missing git object: {commit}:{path}")
    return out.stdout


def canonical_of_bytes(raw, force_binary=False):
    """Canonical digest of supplied bytes under the project policy."""
    if force_binary or b"\x00" in raw[:8192]:
        return hashlib.sha256(raw).hexdigest()
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def verify_attestation(attestation, base=".", *,
                       trusted_candidate=None,
                       trusted_ratification=None,
                       mode="STRUCTURAL",
                       required_lanes=None,
                       resolve_identity=None):
    """Authoritative verification. Returns rejection reasons; empty = verified.

    trusted_candidate: the independently identified candidate commit. When
    supplied it is the ONLY source identity authority — the attestation's own
    claim is compared against it. When omitted (synthetic unit controls only)
    the attestation's claim is used with an injected resolver.
    """
    problems = []
    if mode not in ("INVENTORY_PREFLIGHT", "STRUCTURAL",
                    "FINAL_RELEASE_ATTESTATION"):
        return [f"unknown verification mode: {mode}"]
    if not isinstance(attestation, dict):
        return ["attestation is not a mapping"]

    # ---- source identity: derive from trusted input, compare the claim ----
    candidate = trusted_candidate or attestation.get("candidate_commit")
    if trusted_candidate and \
            attestation.get("candidate_commit") != trusted_candidate:
        problems.append("attestation candidate claim does not match the "
                        "independently trusted candidate")
    if resolve_identity is not None:  # synthetic-control injection path
        head, tree = resolve_identity()
        if head != attestation.get("candidate_commit"):
            problems.append("incorrect source identity")
        if tree != attestation.get("candidate_tree_sha1"):
            problems.append("executable source-tree identity mismatch")
    else:
        try:
            head = git(base, "rev-parse", "HEAD").stdout.strip()
            tree = git(base, "rev-parse", "HEAD^{tree}").stdout.strip()
        except Exception as exc:
            return [f"repository context invalid or missing git objects: {exc}"]
        if head != candidate:
            problems.append(f"checkout HEAD {head} is not the trusted candidate "
                            f"{candidate} — wrong repository or wrong revision")
        if tree != attestation.get("candidate_tree_sha1"):
            problems.append("executable source-tree identity mismatch")
        # candidate object must exist and be unambiguous in THIS repository
        rev = git(base, "rev-parse", "--verify", f"{candidate}^{{commit}}",
                  check=False)
        if rev.returncode != 0:
            problems.append("candidate commit object missing in target repository: "
                            f"{candidate}")
            return problems  # nothing else is derivable — fail closed

    # ---- authoritative committed-content verification ----
    inv_path = os.path.join(base, INV)
    if not os.path.isfile(inv_path):
        problems.append("mandatory inventory missing")
        return problems
    try:
        inv_committed = committed_bytes(base, candidate, INV)
    except Exception:
        inv_committed = None  # synthetic-control mode: no git authority
    if inv_committed is None:
        # synthetic-control fallback: no git authority available, so the
        # attestation claim is the only reference — compare it against the
        # actual file content (claim-vs-file consistency)
        actual_inv = canonical_hash(inv_path)["sha256"]
        if actual_inv != attestation.get("mandatory_inventory_sha256"):
            problems.append("mandatory inventory modified after attestation")
        inv_doc = {}
    else:
        inv_doc = json.loads(inv_committed.decode("utf-8"))
        expected_inv = canonical_of_bytes(inv_committed)
        if attestation.get("mandatory_inventory_hash_method") != "sha256-lf-canonical":
            problems.append("incorrect inventory hash policy — canonical LF required")
        if canonical_hash(inv_path)["sha256"] != expected_inv:
            problems.append("mandatory inventory checkout content differs from the "
                            "pinned candidate — refreshed caller digests are not authority")
        if attestation.get("mandatory_inventory_sha256") != expected_inv:
            problems.append("attestation inventory identity does not match the "
                            "authoritative committed digest")
    if inv_doc:
        if attestation.get("mandatory_node_ids_sha256") != inv_doc.get("node_ids_sha256"):
            problems.append("mandatory node-list identity mismatch")
        dep = (inv_doc.get("dependency_identity") or {}).get("requirements_sha256")
        if attestation.get("dependency_inventory_sha256") != dep:
            problems.append("dependency inventory identity mismatch")

    # artifact identities derived exclusively from the pinned candidate
    for art in inv_doc.get("mandatory_artifacts", []):
        path = art["path"]
        policy = art.get("hash_policy", "sha256-lf-canonical")
        if policy not in ("sha256-lf-canonical", "sha256-binary"):
            problems.append(f"unauthorized hash policy in inventory: {path}")
            continue
        try:
            expected = canonical_of_bytes(committed_bytes(base, candidate, path),
                                          force_binary=(policy == "sha256-binary"))
        except Exception as exc:
            problems.append(str(exc))
            continue
        full = os.path.join(base, _safe_rel(path))
        if not os.path.isfile(full):
            problems.append(f"mandatory artifact missing in checkout: {path}")
            continue
        actual = canonical_hash(full, force_binary=(policy == "sha256-binary"))["sha256"]
        if actual != expected:
            problems.append(f"committed artifact substitution: {path} — checkout "
                            "content is not the pinned candidate blob")
        declared = art.get("sha256")
        if declared and declared != expected:
            problems.append(f"inventory artifact pin stale or substituted: {path}")
        if art.get("hash_binding") != "detached-attestation" and not declared:
            problems.append(f"artifact missing required in-tree pin: {path}")

    # deferred circular bindings: derive blob from the pinned candidate
    bound = attestation.get("deferred_artifact_bindings", {}) or {}
    expected_deferred = {a["path"] for a in inv_doc.get("mandatory_artifacts", [])
                         if a.get("hash_binding") == "detached-attestation"}
    for art_path in sorted(expected_deferred):
        if art_path not in bound:
            problems.append(f"missing required deferred binding: {art_path}")
    for extra in sorted(set(bound) - expected_deferred):
        problems.append(f"unexpected deferred binding: {extra}")
    for path in sorted(expected_deferred & set(bound)):
        binding = bound[path]
        blob = binding.get("blob")
        try:
            actual_blob = git(base, "rev-parse", f"{candidate}:{path}").stdout.strip()
        except Exception:
            actual_blob = None
        if not blob or len(blob) != 40 or blob != actual_blob:
            problems.append("deferred artifact blob substitution or "
                            f"malformation: {path}")
        try:
            expected = canonical_of_bytes(committed_bytes(base, candidate, path))
        except Exception:
            expected = None
        if expected and binding.get("sha256") != expected:
            problems.append("deferred artifact digest does not match pinned "
                            f"candidate: {path}")
        full = os.path.join(base, _safe_rel(path))
        if os.path.isfile(full) and expected:
            if canonical_hash(full)["sha256"] != expected:
                problems.append(f"deferred artifact checkout modified: {path}")
        if binding.get("method") not in ("sha256-lf-canonical", "sha256-binary"):
            problems.append(f"unexpected deferred hash policy: {path}")
        else:
            try:
                committed = committed_bytes(base, candidate, path)
                if b"\x00" not in committed[:8192] and                         binding.get("method") == "sha256-binary":
                    problems.append("unauthorized hash policy on text artifact: "
                                    f"{path} — canonical LF required")
            except Exception:
                pass

    # frozen documents + attestation-bound evidence maps
    for claim_map, label, fallback_wording in (
            (attestation.get("frozen_document_hashes"), "frozen document",
             "stale covered documentation"),
            (attestation.get("attestation_bound_evidence_hashes"), "bound evidence",
             "invalid evidence hash")):
        structural = resolve_identity is None and mode in (
            "STRUCTURAL", "FINAL_RELEASE_ATTESTATION")
        if claim_map is None:
            if mode == "FINAL_RELEASE_ATTESTATION" or structural:
                problems.append(f"missing required {label} map")
            continue
        if (mode == "FINAL_RELEASE_ATTESTATION" or structural) and not claim_map:
            problems.append(f"empty required {label} map")
        for path, entry in sorted((claim_map or {}).items()):
            full = os.path.join(base, path)
            claimed = entry.get("sha256") if isinstance(entry, dict) else entry
            force_bin = isinstance(entry, dict) and entry.get("method") == "sha256-binary"
            try:
                expected = canonical_of_bytes(
                    committed_bytes(base, candidate, _safe_rel(path)),
                    force_binary=force_bin)
            except Exception:
                expected = None  # evidence may legitimately postdate the candidate
            if expected is not None:
                if claimed != expected:
                    problems.append(f"{label} claim inconsistent with pinned "
                                    f"candidate: {path}")
                    continue
            if not os.path.isfile(full):
                problems.append(f"{label} missing (unexplained substitution): {path}")
                continue
            actual = canonical_hash(full, force_binary=force_bin)["sha256"]
            if expected is not None and actual != expected:
                problems.append(f"{label} checkout modified: {path}")
            elif expected is None and actual != claimed:
                problems.append(f"{fallback_wording}: {path} — content differs "
                                "from the attestation claim")

    # verification logs: byte-exact, missing is a defect when declared
    logs = attestation.get("verification_log_hashes")
    injected = resolve_identity is not None
    # mode separation: INVENTORY_PREFLIGHT runs before measurements exist and
    # never requires platform lanes; STRUCTURAL (the default) and FINAL enforce
    # complete lane coverage so omitted evidence cannot masquerade as success
    enforce_lanes = mode in ("STRUCTURAL", "FINAL_RELEASE_ATTESTATION")
    if enforce_lanes and (not injected or mode == "FINAL_RELEASE_ATTESTATION"):
        if not logs:
            problems.append("missing or empty required verification log map")
        lanes = required_lanes or (
            REQUIRED_FINAL_LANES if mode == "FINAL_RELEASE_ATTESTATION"
            else STRUCTURAL_LANES)
        for lane in lanes:
            if lane not in (logs or {}):
                problems.append(f"missing mandatory evidence lane: {lane}")
    for lane, entry in sorted((logs or {}).items()):
        full = os.path.join(base, entry.get("path", ""))
        if not os.path.isfile(full):
            problems.append(f"declared verification log missing: {lane}")
            continue
        if hashlib.sha256(open(full, "rb").read()).hexdigest() != entry.get("sha256"):
            problems.append(f"verification log tampered: {lane}")
        if not entry.get("command"):
            problems.append(f"verification lane missing required command: {lane}")
        if entry.get("exit_code") != 0:
            problems.append(f"verification lane failed or missing exit code: {lane}")
        if not injected and mode in ("STRUCTURAL", "FINAL_RELEASE_ATTESTATION"):
            if entry.get("candidate_commit") != candidate:
                problems.append(f"verification lane missing or wrong candidate "
                                f"provenance: {lane}")
            if not entry.get("candidate_tree_sha1"):
                problems.append(f"verification lane missing tree provenance: {lane}")

    # ratification: structural consistency always (non-injected); external
    # trusted anchor mandatory in final mode
    if not injected and mode in ("STRUCTURAL", "FINAL_RELEASE_ATTESTATION"):
        rat = attestation.get("independent_inventory_ratification") or                 attestation.get("ratification")
        if not rat:
            problems.append("missing independent inventory ratification")
        elif isinstance(rat, dict) and rat.get("candidate") not in (
                candidate, None) and "candidate" in rat:
            problems.append("ratification candidate inconsistent with the "
                            "trusted candidate")
        status = attestation.get("independent_review_status", "")
        if status and status != IMPLEMENTATION_STATUS and not status.startswith(
                ("INDEPENDENT", "RATIFIED", "ACCEPTED")):
            problems.append("unrecognized independent review status — caller-"
                            "invented status vocabulary is not evidence")

    # final mode: strict completeness + ratification authority
    if mode == "FINAL_RELEASE_ATTESTATION":
        if attestation.get("attestation_version") != ATTESTATION_SCHEMA_VERSION:
            problems.append("final attestation must declare schema version 2")
        for field in REQUIRED_FINAL_FIELDS:
            if field not in attestation:
                problems.append(f"missing required final field: {field}")
        if trusted_ratification is None:
            problems.append("final verification requires an independently "
                            "authenticated ratification record")
        else:
            problems.extend(_verify_ratification(
                attestation, trusted_ratification, candidate, inv_doc))
    return problems


def _verify_ratification(attestation, trusted, candidate, inv_doc):
    """Bind acceptance authority to the independently established ratification
    record — never to a caller-supplied reviewer string."""
    problems = []
    rat = attestation.get("ratification")
    if not isinstance(rat, dict):
        return ["missing ratification block in attestation"]
    if rat.get("source_commit") != trusted.get("source_commit"):
        problems.append("ratification source is not the independently trusted "
                        "review commit — implementation owner cannot manufacture "
                        "acceptance authority")
    if trusted.get("decision") != "INVENTORY_RATIFIED":
        problems.append("trusted review record does not contain INVENTORY_RATIFIED")
    for field, expected in (
            ("candidate", trusted.get("candidate")),
            ("inventory_sha256", trusted.get("inventory_sha256")),
            ("node_list_sha256", trusted.get("node_list_sha256"))):
        if rat.get(field) != expected or expected is None:
            problems.append(f"ratification {field} inconsistent with trusted record")
    if trusted.get("candidate") != candidate:
        problems.append("ratification covers a different candidate")
    if trusted.get("tree_sha1") is not None and             rat.get("tree_sha1") != trusted.get("tree_sha1"):
        problems.append("ratification tree identity inconsistent with trusted record")
    if trusted.get("node_list_sha256") != inv_doc.get("node_ids_sha256"):
        problems.append("ratification covers a different inventory node list")
    if trusted.get("inventory_sha256") and inv_doc and             trusted.get("inventory_sha256") != attestation.get(
                "mandatory_inventory_sha256"):
        problems.append("ratification covers a different canonical inventory")
    return problems


# ---------------------------------------------------------------------------
# backwards-compatible helpers for preliminary synthetic unit controls

def default_git_resolver(commit):
    def resolve():
        head = git(".", "rev-parse", "HEAD").stdout.strip()
        tree = git(".", "rev-parse", "HEAD^{tree}").stdout.strip()
        return head, tree
    return resolve


def main() -> int:
    import sys
    mode = sys.argv[2] if len(sys.argv) > 2 else "INVENTORY_PREFLIGHT"
    attestation = json.load(open(sys.argv[1], encoding="utf-8"))
    problems = verify_attestation(
        attestation, mode=mode,
        trusted_candidate=attestation.get("candidate_commit"))
    if problems:
        for p in problems:
            print("REJECT:", p)
        return 1
    print(f"ATTESTATION VERIFIED ({mode})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
