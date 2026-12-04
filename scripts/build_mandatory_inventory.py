"""Build the versioned mandatory release inventory (REL-04).

The inventory is machine-readable and reproducible: it freezes the exact
mandatory test selection (the independent reviewer's positive list plus the
REL-03 effect-envelope acceptance tests added under remediation), dependency
identity, fixture identity, startup/lifecycle checks, platform requirements
and the explicit optional research exclusions with their original failure
identities preserved. It is input to independent agreement — it does not
silently reduce the published mandatory selection.
"""
import os
import hashlib
import json
import subprocess
import sys

INVENTORY_VERSION = 1

# Exact positive selection from the independent review evidence
# (final_acceptance/evidence/run_mandatory.sh), verbatim.
REVIEWER_SELECTION = [
    "tests/test_authorization.py", "tests/test_security_governance_compliance.py",
    "tests/test_recovery.py", "tests/test_tenant_access.py",
    "tests/test_tenant_contact_commands.py", "tests/test_tenant_contacts.py",
    "tests/test_tenant_control_access.py", "tests/test_tenant_data_access.py",
    "tests/test_tenant_research.py", "tests/test_cockpit.py",
    "tests/test_cockpit_gate_a_status.py", "tests/test_cockpit_lifecycle.py",
    "tests/test_cockpit_passphrase.py", "tests/test_cockpit_program.py",
    "tests/test_gate_a_intake_screen.py", "tests/test_gate_a_operator_intake.py",
    "tests/test_gate_a_participant_pack.py", "tests/test_gate_a_review_inputs.py",
    "tests/test_gate_a_review_packets.py", "tests/test_gate_a_status.py",
    "tests/test_gate_a_technical_evidence.py", "tests/test_gate_a_technical_review.py",
    "tests/test_cognitive_runtime.py", "tests/test_ucr16_contract.py",
    "tests/test_execution_binding.py", "tests/test_payload_substitution_adversarial.py",
    "tests/test_portable_memory.py", "tests/test_restricted_profile_isolation.py",
    "tests/test_jsonl_bridge.py", "tests/test_business_state.py",
    "tests/test_lifecycle_projection.py", "tests/test_objective_pipeline.py",
    "tests/test_objective_workflow_cli.py", "tests/test_strategy_eval.py",
    "tests/test_semantic_enhancement.py", "tests/test_brain_remote_controls.py",
    "tests/test_brain_fault_isolation.py", "tests/test_research_loop.py",
    "tests/test_adaptation_promotion.py", "tests/test_adaptation_verification.py",
    "tests/test_manifest_reproducibility.py", "tests/test_marketplace_brain_failure_drill.py",
    "tests/test_selection_pilot_protocol.py", "tests/test_decision_spine.py",
    "tests/test_executive_decision_envelope.py", "tests/test_decision_envelope.py",
    "tests/test_outcome_loop.py", "tests/test_outcome_to_decision.py",
    "tests/test_belief_summary.py", "tests/test_founder_tick.py",
    "tests/test_operator.py", "tests/test_operator_time.py",
    "tests/test_venture_lifecycle.py", "tests/test_venture_metric_close.py",
]

# Remediation amendment: REL-03 exact-effect acceptance tests demanded by the
# independent review. Additive only — nothing is removed from the published
# selection.
REMEDIATION_AMENDMENTS = ["tests/test_effect_envelope_binding.py",
                          "tests/test_release_attestation.py"]


def sha256_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def blob_bytes(path, ref="HEAD"):
    """Exact committed blob bytes — the candidate's authoritative content."""
    return subprocess.check_output(["git", "show", f"{ref}:{path}"])


def canonical_pin(path, ref="HEAD"):
    """Canonical sha256 of the committed blob: LF-normalized for text, exact
    bytes for binary — identical under Linux LF and Windows CRLF checkouts.
    Fails the build if the working tree disagrees with the committed blob,
    so phantom or uncommitted modifications can never produce a stale pin."""
    raw = blob_bytes(path, ref)
    if b"\x00" in raw[:8192]:
        pin = hashlib.sha256(raw).hexdigest()
        method = "sha256-binary"
    else:
        text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        pin = hashlib.sha256(text.encode("utf-8")).hexdigest()
        method = "sha256-lf-canonical"
    wt = open(path, "rb").read()
    if b"\x00" not in wt[:8192]:
        wt = wt.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    if hashlib.sha256(wt).hexdigest() != pin:
        raise SystemExit(f"working tree disagrees with committed blob: {path} — "
                         "commit or restore before building the inventory")
    return {"sha256": pin, "method": method}


def collect_node_ids(test_files):
    import os
    env = dict(os.environ)
    env.update({"PYTHONPATH": ".", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
                "OPENBLAS_NUM_THREADS": "1"})
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p",
         "pytest_timeout"] + test_files,
        capture_output=True, text=True, env=env)
    nodes = [ln.strip().replace("\\", "/") for ln in proc.stdout.splitlines()
             if ln.strip().replace("\\", "/").startswith("tests/") and "::" in ln]
    return sorted(nodes), proc.returncode


MANDATORY_ARTIFACTS = [
    # (path, role, provenance note)
    ("release/release_manifest_v1.json", "release-manifest",
     "tracked blob at candidate commit; regenerated by finalize_release_manifest.py at freeze"),
    ("release/remediation_register_v1.json", "process-evidence",
     "tracked blob; attestation-bound, frozen with candidate"),
    ("release/requirements-v1.txt", "dependency-input",
     "tracked blob; sole dependency input for clean installation"),
    ("audit/ucr16_confirmation_results.json", "lifecycle-evidence-fixture",
     "tracked evidence snapshot validated by test_ucr16_contract; lanes must "
     "regenerate with --output redirection and never overwrite the pinned blob"),
    ("audit/ucr_lifecycle_confirmation_v1_manifest.json", "lifecycle-contract",
     "tracked blob; scenario contract consumed by the runner"),
    ("audit/marketplace_brain_failure_drill_v1.json", "drill-frozen-receipt",
     "tracked frozen receipt; re-pinned with provenance at drill_repin_provenance"),
    ("audit/gate_a_technical_evidence_v1.json", "gate-a-fixture", "tracked blob"),
    ("audit/gate_a_technical_review_request_v1.json", "gate-a-fixture", "tracked blob"),
    ("audit/security_governance_compliance_v1.json", "compliance-fixture", "tracked blob"),
    ("audit/w5_strategy_quality_eval_v1.json", "strategy-eval-fixture", "tracked blob"),
    ("evaluation/selection_pilot_001/frozen/protocol.json", "frozen-protocol",
     "tracked frozen protocol; canonical-LF pin"),
    ("evaluation/selection_pilot_001/frozen/manifest.json", "frozen-manifest",
     "tracked frozen manifest"),
    ("docs/56_GATE_A_TECHNICAL_EVIDENCE_V1.md", "gate-a-document", "tracked blob"),
    ("docs/58_GATE_A_REVIEW_INPUTS_V1.md", "gate-a-document", "tracked blob"),
    ("docs/60_GATE_A_OPERATOR_INTAKE_V1.md", "gate-a-document", "tracked blob"),
    ("docs/OPERATOR_RUNBOOK.md", "operator-document", "tracked blob"),
    ("docs/dataroom/demo-script.md", "dataroom-document", "tracked blob"),
    # Ratification-audit additions: tracked inputs read directly by mandatory
    # Gate A tests or the modules they exercise (first five independent-
    # reviewer-flagged at ratification-5e53fe6; last three found by the
    # implementation-side fixture-read audit over the full module closure).
    ("audit/gate_a_status_v1.json", "gate-a-fixture",
     "tracked blob; read directly by test_gate_a_status via gate_a_status.DEFAULT"),
    ("templates/gate_a_operator_intake_v1.json", "gate-a-template",
     "tracked blob; default input of scripts/gate_a_operator_intake.py"),
    ("templates/gate_a_participant_pack_v1.json", "gate-a-template",
     "tracked blob; default input of scripts/gate_a_participant_pack.py"),
    ("templates/gate_a_review_inputs_v1.json", "gate-a-template",
     "tracked blob; default input of scripts/gate_a_review_inputs.py"),
    ("templates/gate_a_technical_review_response_v1.json", "gate-a-template",
     "tracked blob; packet static file in scripts/gate_a_technical_review.py"),
    ("audit/minimum_viable_implementation_v1.json", "mvi-contract-fixture",
     "tracked blob; read directly by test_minimum_viable_implementation"),
    ("data/llm_prices.yaml", "runtime-input-fixture",
     "tracked blob; default price input of ops/brain.py in the module closure"),
    ("docs/63_GATE_A_TECHNICAL_REVIEW_V1.md", "gate-a-document",
     "tracked blob; packet static input of scripts/gate_a_technical_review.py"),
    # Extended audit (evaluation/ prefix): frozen evaluation evidence read by
    # scripts/gate_a_technical_evidence.py, exercised by mandatory Gate A tests.
    ("evaluation/outcome_order_e2e_v2/manifest.json", "evaluation-evidence-fixture",
     "tracked frozen evaluation evidence; validated by gate_a_technical_evidence"),
    ("evaluation/outcome_order_e2e_v2/run-20261112/results.json", "evaluation-evidence-fixture",
     "tracked frozen evaluation evidence; validated by gate_a_technical_evidence"),
    ("evaluation/software_selection_v1/manifest.json", "evaluation-evidence-fixture",
     "tracked frozen evaluation evidence; validated by gate_a_technical_evidence"),
    ("evaluation/software_selection_v1/run-20261112/results.json", "evaluation-evidence-fixture",
     "tracked frozen evaluation evidence; validated by gate_a_technical_evidence"),
]


def scan_consumers(paths, scan_files):
    """Static fixture-read audit: map each artifact path to the mandatory
    test files and closure modules whose source references it — direct reads,
    helper-default inputs and packet static lists alike."""
    import re
    consumers = {p: [] for p in paths}
    for f in scan_files:
        if not os.path.isfile(f):
            continue
        try:
            text = open(f, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for p in paths:
            if re.search(re.escape(p), text) or re.search(
                    re.escape(p.split("/")[-1]), text) and p.split("/")[0] in text:
                consumers[p].append(f)
    return {p: sorted(set(v)) for p, v in consumers.items()}


def build_artifact_inventory(scan_files=None):
    """Path, canonical sha256, hash policy, producing blob and restoration
    procedure for every artifact the mandatory surface requires. Every one is
    a tracked git blob — restoration is the checkout itself, verified by hash."""
    import subprocess
    out = []
    for path, role, provenance in MANDATORY_ARTIFACTS:
        if not os.path.isfile(path):
            raise SystemExit(f"mandatory artifact missing at build time: {path}")
        blob = subprocess.check_output(
            ["git", "rev-parse", "HEAD:" + path],
            stderr=subprocess.DEVNULL).decode().strip() if _tracked(path) else None
        # The manifest pins this inventory, so this inventory cannot pin the
        # manifest: per the independent ratification record the circular
        # manifest entry omits the in-tree producing blob and sha256 entirely;
        # both are resolved against the actual candidate blob in the detached
        # attestation. Mutable process evidence is likewise attestation-bound.
        # Every other artifact is pinned exactly against its committed blob.
        defer = role in ("release-manifest", "process-evidence")
        pin = canonical_pin(path)
        entry = {
            "path": path,
            "role": role,
            "hash_policy": pin["method"],
            "provenance": provenance,
            "restoration": "present as a tracked blob in the candidate commit; "
                           "restored by git checkout of the candidate and "
                           "verified by canonical hash — no external or "
                           "regenerated input is required",
        }
        if defer:
            entry["hash_binding"] = "detached-attestation"
            entry["pin_omission_reason"] = (
                "circular or freeze-time-mutable entry: exact candidate blob "
                "and canonical digest are resolved in the detached attestation")
        else:
            entry["producing_blob"] = blob
            entry["sha256"] = pin["sha256"]
        out.append(entry)
    if scan_files:
        consumers = scan_consumers([e["path"] for e in out], scan_files)
        for entry in out:
            entry["consumed_by"] = consumers.get(entry["path"], [])
            entry["consumed_by_audit"] = (
                "static fixture-read scan over mandatory test files and the "
                "full static import closure" if entry["consumed_by"] else
                "no direct source reference in tests/closure — consumed via "
                "runtime generation or validation tooling")
    return out


def _tracked(path):
    import subprocess
    return subprocess.call(["git", "ls-files", "--error-unmatch", path],
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL) == 0


def main():
    import os
    missing = [f for f in REVIEWER_SELECTION + REMEDIATION_AMENDMENTS
               if not os.path.isfile(f)]
    if missing:
        raise SystemExit(f"selection references missing files: {missing}")
    selection = REVIEWER_SELECTION + REMEDIATION_AMENDMENTS
    nodes = None
    if os.path.isfile("release/mandatory_release_inventory_v1.json"):
        prior = json.load(open("release/mandatory_release_inventory_v1.json",
                               encoding="utf-8"))
        prior_files = prior.get("test_files") or []
        hashes_match = all(
            hashlib.sha256(open(f, "rb").read()).hexdigest()
            == (prior.get("test_file_sha256") or {}).get(f)
            for f in prior_files)
        if (prior_files == selection and prior.get("test_node_ids")
                and hashes_match and len(prior_files) == len(selection)):
            nodes = prior["test_node_ids"]
    if nodes is None:
        nodes, rc = collect_node_ids(selection)
    if not nodes:
        raise SystemExit("collection produced no node ids")
    inventory = {
        "inventory_version": INVENTORY_VERSION,
        "name": "aean-v1-mandatory-release-inventory",
        "selection_provenance": {
            "base": "independent review final_acceptance/evidence/run_mandatory.sh "
                    "at 8edd695b7b46943c0268f6947d5193f0c7afaabe — verbatim positive list",
            "amendments": {
                "tests/test_effect_envelope_binding.py":
                    "REL-03 exact-effect acceptance tests required by the review",
                "tests/test_release_attestation.py":
                    "REL-01 detached-attestation rejection tests required by the review",
            },
            "agreement_status": "PENDING_INDEPENDENT_AGREEMENT",
        },
        "test_files": REVIEWER_SELECTION + REMEDIATION_AMENDMENTS,
        "test_file_sha256": {f: canonical_pin(f)["sha256"]
                             for f in REVIEWER_SELECTION + REMEDIATION_AMENDMENTS},
        "test_file_hash_policy": "sha256 of LF-normalized committed blob content "
            "(sha256-lf-canonical); reproduce on any checkout by normalizing "
            "working-tree bytes CRLF to LF before hashing — raw Linux LF "
            "checkout bytes hash identically",
        "collection_rule": "python -m pytest --collect-only -q -p pytest_timeout "
                           "<test_files> with PYTHONPATH=. and plugin autoload disabled",
        "test_node_ids": nodes,
        "test_node_count": len(nodes),
        "node_ids_sha256": hashlib.sha256(
            "\n".join(nodes).encode()).hexdigest(),
        "dependency_identity": {
            "requirements_file": "release/requirements-v1.txt",
            "requirements_sha256": canonical_pin("release/requirements-v1.txt")["sha256"],
            "requirements_hash_policy": "sha256-lf-canonical over committed blob content",
            "test_runner": {"pytest": "9.1.0", "pytest-timeout": "2.4.0"},
            "python": "3.11.x",
            "extra_index": "https://download.pytorch.org/whl/cpu",
        },
        "mandatory_fixtures": {
            "in_git_only": True,
            "external_artifacts_required": [],
            "audit": "fixture-read audit over every mandatory test file and the "
                     "full static module closure: every tracked input read as a "
                     "test/fixture default is pinned in mandatory_artifacts; "
                     "release/mandatory_release_inventory_v1.json itself is the "
                     "sole deliberate omission — self-referential, resolved in "
                     "the detached attestation",
        },
        "artifact_restoration": {
            "required": False,
            "procedure": None,
            "note": "no gitignored artifact is mandatory for the restricted "
                    "operating profile; research artifacts remain excluded and visible",
        },
        "startup_and_lifecycle_checks": {
            "startup": "PYTHONPATH=. python scripts/startup_verification.py — "
                       "import chain over the declared module closure, runtime "
                       "construction, cockpit app construction; must print "
                       "STARTUP VERIFIED and exit 0",
            "lifecycle": "PYTHONPATH=. python scripts/ucr16_lifecycle_runner.py — "
                         "20/20 cases, zero evidence gaps",
        },
        "platform_verification": {
            "windows": "implementation owner — full mandatory sweep at the frozen tree",
            "linux": "independent reviewer — native lifecycle + mandatory sweep",
        },
        "optional_research_exclusions": json.load(open(
            "release/optional_research_exclusions_v1.json", encoding="utf-8"))
            if os.path.isfile("release/optional_research_exclusions_v1.json") else
            "see release/optional_research_exclusions_v1.json",
    }
    scan = list(inventory.get("test_files") or selection)
    try:
        from scripts.runtime_module_closure import closure as _closure
        scan += _closure(selection)
    except Exception:
        pass
    inventory["mandatory_artifacts"] = build_artifact_inventory(scan_files=scan)
    from scripts.runtime_module_closure import closure
    inventory["required_runtime_modules"] = {
        "static_import_closure": closure(selection),
        "note": "statically resolvable local imports of the mandatory test "
                "surface; runtime-dynamic imports inside functions are covered "
                "by the candidate tree hash — the full ops/, aean/, cockpit/ "
                "and scripts/ trees are part of the frozen executable source",
    }
    out = "release/mandatory_release_inventory_v1.json"
    json.dump(inventory, open(out, "w", encoding="utf-8"), indent=1)
    print(f"inventory written: {len(nodes)} mandatory nodes")
    print("node_ids_sha256:", inventory["node_ids_sha256"])


if __name__ == "__main__":
    main()
