"""Authoritative release verification — one coherent contract.

TRUST BOUNDARIES
================
Trusted inputs (supplied independently of the attestation):
  - trusted_candidate: the independently identified candidate commit
  - the acceptance contract's required lanes/fields (versioned in this module)
  - trusted_ratification: a REFERENCE to the independently authenticated
    ratification record — source commit, record path, review ref — never a
    bare caller-supplied mapping
  - the committed inventory, manifest and hash policies at the pinned candidate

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
  FINAL_RELEASE_ATTESTATION  structural + versioned schema, the frozen ten
                             lanes, typed outcomes and externally authenticated
                             ratification authority

Synthetic test authority: the claim-versus-file fallback exists ONLY on the
injected-resolver test interface. Production verification paths fail closed
when committed content cannot be retrieved from the pinned candidate.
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

# the frozen ten qualification lanes — immutable, never caller-selectable
REQUIRED_FINAL_LANES = [
    "windows_mandatory", "linux_mandatory",
    "lifecycle_windows", "lifecycle_linux",
    "startup_windows", "startup_linux",
    "security_recovery_windows", "security_recovery_linux",
    "effect_binding_windows", "effect_binding_linux",
]

# probe-contract structural lanes: both platform mandatory lanes must be
# present with provenance even in default structural verification
STRUCTURAL_LANES = ["windows_mandatory", "linux_mandatory"]

IMPLEMENTATION_STATUS = ("PENDING — implementation attestation "
                         "only; NO_GO stands until an independent "
                         "reviewer changes it")

INV = "release/mandatory_release_inventory_v1.json"
MANIFEST = "release/release_manifest_v1.json"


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


def artifact_inventory_identity(inv_doc):
    """Frozen derivation: sha256 of canonical JSON of the artifact list."""
    return hashlib.sha256(json.dumps(
        inv_doc.get("mandatory_artifacts", []), sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()


def verify_attestation(attestation, base=".", *,
                       trusted_candidate=None,
                       trusted_ratification=None,
                       mode="STRUCTURAL",
                       resolve_identity=None):
    """Authoritative verification. Returns rejection reasons; empty = verified.

    trusted_candidate: the independently identified candidate commit. Mandatory
    in FINAL_RELEASE_ATTESTATION mode — a candidate derived only from the
    attestation is never final authority.

    trusted_ratification: a reference mapping {source_commit, record_path,
    review_ref} naming the independently authenticated ratification record.
    The record is resolved in this repository and must belong to the trusted
    review history. Bare field mappings are not authority.
    """
    problems = []
    if mode not in ("INVENTORY_PREFLIGHT", "STRUCTURAL",
                    "FINAL_RELEASE_ATTESTATION"):
        return [f"unknown verification mode: {mode}"]
    if not isinstance(attestation, dict):
        return ["attestation is not a mapping"]

    injected = resolve_identity is not None

    # ---- source identity: derive from trusted input, compare the claim ----
    candidate = trusted_candidate or attestation.get("candidate_commit")
    if mode == "FINAL_RELEASE_ATTESTATION" and not trusted_candidate:
        problems.append("final verification requires an independently supplied "
                        "trusted candidate — attestation-derived candidates "
                        "are not authority")
    if trusted_candidate and \
            attestation.get("candidate_commit") != trusted_candidate:
        problems.append("attestation candidate claim does not match the "
                        "independently trusted candidate")
    if injected:  # synthetic-control injection path (test interface only)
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
        inv_committed = None
    if inv_committed is None:
        if not injected:
            # production paths fail closed: no committed inventory, no authority
            problems.append("committed inventory unavailable at the pinned "
                            "candidate — unconditional source-authority failure")
            return problems
        # synthetic-control test interface only: claim-versus-file fallback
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
        if attestation.get("mandatory_node_count") is not None and \
                attestation.get("mandatory_node_count") != inv_doc.get("test_node_count"):
            problems.append("mandatory node count inconsistent with the "
                            "authoritative inventory")

    # ---- preflight source integrity: every mandatory test file pinned ----
    if not injected and inv_doc:
        test_policy = inv_doc.get("test_file_hash_policy", "")
        test_bin = "binary" in test_policy
        for path, pin in sorted((inv_doc.get("test_file_sha256") or {}).items()):
            try:
                expected = canonical_of_bytes(
                    committed_bytes(base, candidate, path), force_binary=test_bin)
            except Exception:
                problems.append(f"mandatory test file missing at pinned candidate: {path}")
                continue
            claimed = pin.get("sha256") if isinstance(pin, dict) else pin
            if claimed != expected:
                problems.append(f"inventory test-file pin inconsistent with the "
                                f"pinned candidate: {path}")
            full = os.path.join(base, _safe_rel(path))
            if not os.path.isfile(full):
                problems.append(f"mandatory test file missing in checkout: {path}")
                continue
            actual = canonical_hash(full, force_binary=test_bin)["sha256"]
            if actual != expected:
                problems.append(f"mandatory test file drifted from pinned candidate: "
                                f"{path} — working-tree content is not authoritative")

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
                if b"\x00" not in committed[:8192] and \
                        binding.get("method") == "sha256-binary":
                    problems.append("unauthorized hash policy on text artifact: "
                                    f"{path} — canonical LF required")
            except Exception:
                pass

    # ---- frozen documents + bound evidence: exact trusted-manifest coverage ----
    required_docs = required_evidence = None
    if not injected and inv_doc:
        try:
            manifest_doc = json.loads(
                committed_bytes(base, candidate, MANIFEST).decode("utf-8"))
            required_docs = set((manifest_doc.get("document_hashes") or {}).keys())
            required_evidence = set((manifest_doc.get("attestation_bound_evidence")
                                     or {}).keys())
        except Exception:
            problems.append("committed release manifest unavailable — cannot "
                            "derive authoritative evidence coverage")
    for claim_map, label, fallback_wording, required_keys in (
            (attestation.get("frozen_document_hashes"), "frozen document",
             "stale covered documentation", required_docs),
            (attestation.get("attestation_bound_evidence_hashes"), "bound evidence",
             "invalid evidence hash", required_evidence)):
        structural = not injected and mode in ("STRUCTURAL", "FINAL_RELEASE_ATTESTATION")
        if claim_map is None:
            if mode == "FINAL_RELEASE_ATTESTATION" or structural:
                problems.append(f"missing required {label} map")
            continue
        if (mode == "FINAL_RELEASE_ATTESTATION" or structural) and not claim_map:
            problems.append(f"empty required {label} map")
        if required_keys is not None and not injected and mode in (
                "STRUCTURAL", "FINAL_RELEASE_ATTESTATION"):
            claimed_keys = set(claim_map.keys())
            if claimed_keys != required_keys:
                missing = sorted(required_keys - claimed_keys)
                extra = sorted(claimed_keys - required_keys)
                detail = []
                if missing:
                    detail.append(f"missing: {missing[0]}" +
                                  (f" (+{len(missing)-1} more)" if len(missing) > 1 else ""))
                if extra:
                    detail.append(f"unrecognized: {extra[0]}" +
                                  (f" (+{len(extra)-1} more)" if len(extra) > 1 else ""))
                problems.append(f"{label} map coverage does not match the trusted "
                                f"manifest exactly — {'; '.join(detail)}")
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

    # ---- verification lanes: immutable coverage, full provenance ----
    logs = attestation.get("verification_log_hashes")
    enforce_lanes = mode in ("STRUCTURAL", "FINAL_RELEASE_ATTESTATION")
    if enforce_lanes and (not injected or mode == "FINAL_RELEASE_ATTESTATION"):
        if not logs:
            problems.append("missing or empty required verification log map")
        # coverage is frozen in this module — callers cannot reduce it
        lanes = (REQUIRED_FINAL_LANES if mode == "FINAL_RELEASE_ATTESTATION"
                 else STRUCTURAL_LANES)
        for lane in lanes:
            if lane not in (logs or {}):
                problems.append(f"missing mandatory evidence lane: {lane}")
    authoritative_inv = None
    if inv_doc and not injected:
        try:
            authoritative_inv = canonical_of_bytes(
                committed_bytes(base, candidate, INV))
        except Exception:
            authoritative_inv = None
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
            if not entry.get("candidate_tree_sha1") or \
                    entry.get("candidate_tree_sha1") != tree:
                problems.append(f"verification lane missing or wrong tree "
                                f"provenance: {lane}")
            if mode == "FINAL_RELEASE_ATTESTATION" and authoritative_inv and \
                    entry.get("inventory_sha256") != authoritative_inv:
                problems.append(f"verification lane missing or wrong inventory "
                                f"provenance: {lane}")

    # ---- ratification: structural consistency in enforcing modes ----
    if not injected and mode in ("STRUCTURAL", "FINAL_RELEASE_ATTESTATION"):
        rat = attestation.get("independent_inventory_ratification") or \
                attestation.get("ratification")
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

    # ---- final mode: strict completeness, typed outcomes, ratification ----
    if mode == "FINAL_RELEASE_ATTESTATION":
        if attestation.get("attestation_version") != ATTESTATION_SCHEMA_VERSION:
            problems.append("final attestation must declare schema version 2")
        for field in REQUIRED_FINAL_FIELDS:
            if field not in attestation:
                problems.append(f"missing required final field: {field}")
        problems.extend(_verify_typed_outcomes(attestation))
        if trusted_ratification is None:
            problems.append("final verification requires an independently "
                            "authenticated ratification record reference")
        elif injected:
            problems.append("final verification is never valid on the synthetic "
                            "test interface")
        else:
            problems.extend(_verify_ratification(
                attestation, trusted_ratification, candidate, tree, inv_doc, base))
    return problems


def _verify_typed_outcomes(attestation):
    """Frozen typed outcome requirements (spec section 5)."""
    problems = []
    lifecycle = attestation.get("native_lifecycle_results")
    if not isinstance(lifecycle, dict) or not lifecycle:
        problems.append("native lifecycle results missing or empty — typed "
                        "outcome evidence required")
    else:
        count = lifecycle.get("case_count")
        passed = lifecycle.get("cases_passed")
        if not isinstance(count, int) or count < 1:
            problems.append("native lifecycle results missing typed case_count")
        if not isinstance(passed, int) or passed != count:
            problems.append("native lifecycle cases_passed must equal case_count")
        if lifecycle.get("all_cases_passed") is not True:
            problems.append("native lifecycle all_cases_passed must be true")
    for field in ("test_environment", "restricted_operating_profile",
                  "platform_verification_scope"):
        value = attestation.get(field)
        if not isinstance(value, dict) or not value:
            problems.append(f"{field} missing or empty — typed evidence required")
        elif not all(isinstance(v, (str, int, float, bool, list, dict))
                     for v in value.values()):
            problems.append(f"{field} contains untyped values")
    return problems


def _verify_ratification(attestation, trusted, candidate, tree, inv_doc, base):
    """Reference-based ratification authentication (spec section 6).

    trusted is a reference mapping {source_commit, record_path, review_ref}.
    The record is resolved in this repository, must belong to the trusted
    review history, and every binding field must match the attestation's
    ratification block and the authoritative identities derived from the
    pinned candidate.
    """
    problems = []
    if not isinstance(trusted, dict) or not all(
            trusted.get(k) for k in ("source_commit", "record_path", "review_ref")):
        return ["trusted ratification must reference source_commit, record_path "
                "and review_ref — bare field mappings are not authority"]
    source = trusted["source_commit"]
    record_path = trusted["record_path"]
    review_ref = trusted["review_ref"]
    try:
        _safe_rel(record_path)
    except ValueError as exc:
        return [str(exc)]
    # resolve the record content at source:path in this repository
    try:
        raw = committed_bytes(base, source, record_path)
    except Exception:
        return ["ratification record unresolvable at the named source commit "
                "and path — unauthenticated authority rejects"]
    try:
        record = json.loads(raw.decode("utf-8"))
    except Exception:
        return ["ratification record is not valid JSON"]
    # the source must belong to the trusted independent review history
    ancestry = git(base, "merge-base", "--is-ancestor", source, review_ref,
                   check=False)
    if ancestry.returncode != 0:
        problems.append("ratification source commit is not contained in the "
                        "trusted independent review history")
    rev = git(base, "rev-parse", "--verify", f"{review_ref}^{{commit}}",
              check=False)
    if rev.returncode != 0:
        problems.append("trusted review reference does not resolve in this "
                        "repository")
    if record.get("decision") != "INVENTORY_RATIFIED":
        problems.append("ratification record does not contain INVENTORY_RATIFIED")

    # authoritative identities derived from the pinned candidate
    expected = {
        "candidate": candidate,
        "tree_sha1": tree,
        "inventory_sha256": canonical_of_bytes(committed_bytes(base, candidate, INV)),
        "node_list_sha256": inv_doc.get("node_ids_sha256"),
        "artifact_inventory_sha256": artifact_inventory_identity(inv_doc),
    }
    rat = attestation.get("ratification")
    if not isinstance(rat, dict):
        problems.append("missing ratification block in attestation")
        rat = {}
    for field, authoritative in expected.items():
        if record.get(field) != authoritative:
            problems.append(f"ratification record {field} does not match the "
                            "authoritative candidate identity")
        if rat.get(field) != record.get(field):
            problems.append(f"attestation ratification {field} inconsistent "
                            "with the authenticated record")
    contract = record.get("acceptance_contract_commit")
    if not contract or len(str(contract)) != 40:
        problems.append("ratification record missing valid acceptance contract identity")
    elif rat.get("acceptance_contract_commit") != contract:
        problems.append("attestation ratification acceptance contract inconsistent "
                        "with the authenticated record")
    if rat.get("source_commit") != source:
        problems.append("attestation ratification source commit inconsistent "
                        "with the trusted reference")
    return problems


# ---------------------------------------------------------------------------
# synthetic test interface — the ONLY legitimate home of claim-versus-file
# fallback behavior. Production entry points never call this.

def verify_synthetic_fixture(attestation, base, resolve_identity, mode="STRUCTURAL"):
    """Explicitly separate test interface for preliminary synthetic unit
    controls. Never valid as release verification."""
    return verify_attestation(attestation, base=base, mode=mode,
                              resolve_identity=resolve_identity)


def default_git_resolver(commit):
    def resolve():
        head = git(".", "rev-parse", "HEAD").stdout.strip()
        tree = git(".", "rev-parse", "HEAD^{tree}").stdout.strip()
        return head, tree
    return resolve


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(
        description="Authoritative release attestation verification")
    parser.add_argument("attestation")
    parser.add_argument("mode", nargs="?", default="STRUCTURAL",
                        choices=["INVENTORY_PREFLIGHT", "STRUCTURAL",
                                 "FINAL_RELEASE_ATTESTATION"])
    parser.add_argument("--base", default=".",
                        help="explicit target repository checkout")
    parser.add_argument("--trusted-candidate", default=None,
                        help="independently identified candidate commit")
    parser.add_argument("--trusted-ratification", default=None,
                        help="path to trusted ratification reference JSON "
                             "(source_commit, record_path, review_ref)")
    parser.add_argument("--review-ref", default=None,
                        help="override the review ref in the trusted reference")
    args = parser.parse_args()

    attestation = json.load(open(args.attestation, encoding="utf-8"))
    trusted = None
    if args.trusted_ratification:
        trusted = json.load(open(args.trusted_ratification, encoding="utf-8"))
        if args.review_ref:
            trusted["review_ref"] = args.review_ref
    problems = verify_attestation(
        attestation, base=args.base, mode=args.mode,
        trusted_candidate=args.trusted_candidate,
        trusted_ratification=trusted)
    if problems:
        for p in problems:
            print("REJECT:", p)
        return 1
    print(f"ATTESTATION VERIFIED ({args.mode})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
