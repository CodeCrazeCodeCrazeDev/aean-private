"""Run from the frozen candidate root with the declared Python test environment."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from scripts.release_manifest_lib import canonical_hash
from scripts.runtime_module_closure import closure

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()

p = Path("release/mandatory_release_inventory_v1.json")
i = json.loads(p.read_bytes())
baseline = set(Path(__file__).resolve().parents[1].joinpath(
    "baseline_mandatory_nodeids.txt").read_text().splitlines())
collected = subprocess.run(
    [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "pytest_timeout",
     *i["test_files"]],
    env=dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", OMP_NUM_THREADS="1",
             MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"),
    capture_output=True, text=True, check=True)
nodes = sorted(line for line in collected.stdout.splitlines()
               if line.startswith("tests/") and "::" in line)
def hashes(path, expected):
    raw = Path(path).read_bytes()
    lf = raw.replace(b"\r\n", b"\n")
    return {"expected": expected, "checkout_sha256": sha(raw),
            "lf_sha256": sha(lf), "crlf_sha256": sha(lf.replace(b"\n", b"\r\n"))}

fixtures = ["audit/gate_a_status_v1.json", "templates/gate_a_participant_pack_v1.json",
            "templates/gate_a_review_inputs_v1.json",
            "templates/gate_a_operator_intake_v1.json",
            "templates/gate_a_technical_review_response_v1.json"]
artifacts = {a["path"]:a for a in i["mandatory_artifacts"]}
files = {name:hashes(name, expected) for name, expected in i["test_file_sha256"].items()}
d = i["dependency_identity"]
report = {
    "candidate": git("rev-parse", "HEAD"),
    "tree": git("rev-parse", "HEAD^{tree}"),
    "inventory_sha256": sha(p.read_bytes()),
    "node_count": len(nodes),
    "unique_nodes": len(set(nodes)),
    "node_list_sha256": sha("\n".join(nodes).encode()),
    "sorted_collection_matches": nodes == i["test_node_ids"],
    "baseline_omissions": sorted(baseline - set(nodes)),
    "additional_nodes_by_file": {
        f:sum(n.startswith(f+"::") for n in set(nodes)-baseline)
        for f in i["selection_provenance"]["amendments"]},
    "static_module_count": len(closure(i["test_files"])),
    "static_module_list_matches": closure(i["test_files"]) ==
        i["required_runtime_modules"]["static_import_closure"],
    "original_test_tree_diff": git("diff", "--name-status", "25fe030", "HEAD", "--", "tests"),
    "test_files": files,
    "test_file_checkout_mismatches": sum(
        v["expected"] != v["checkout_sha256"] for v in files.values()),
    "requirements": hashes(d["requirements_file"], d["requirements_sha256"]),
    "artifact_count": len(artifacts),
    "artifact_inventory_identity": sha(json.dumps(
        i["mandatory_artifacts"], sort_keys=True, separators=(",", ":")).encode()),
    "artifact_verification": {
        name:{"declared_blob": a.get("producing_blob"), "candidate_blob":git("rev-parse", "HEAD:"+name),
              "actual_hash":canonical_hash(name), "declared_sha256":a.get("sha256"),
              "declared_hash_policy": a["hash_policy"], "hash_binding":a.get("hash_binding")}
        for name,a in artifacts.items()},
    "tracked_mandatory_fixture_omissions": {
        f:git("rev-parse", "HEAD:"+f) for f in fixtures if f not in artifacts},
    "declared_startup_module_present": Path("scripts/startup_verification.py").is_file(),
    "research_exclusions_sha256": sha(Path("release/optional_research_exclusions_v1.json").read_bytes()),
    "research_exclusions_overlapping_mandatory": sorted(
        set(nodes) & {e["test"] for e in i["optional_research_exclusions"]["excluded_failures"]}),
    "reviewer": "Codex independent reviewer",
    "contract_revision": "4002c9a0df3c9078ede80cb7403767b6ea1b4b2e",
}
print(json.dumps(report,indent=2,sort_keys=True))
