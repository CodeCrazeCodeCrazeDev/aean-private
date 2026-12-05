import hashlib
import json
from pathlib import Path
import subprocess
from scripts.release_manifest_lib import load_manifest, verify_inventory, verify_coverage_classes
from scripts.runtime_module_closure import closure
from scripts.verify_release_attestation import artifact_inventory_identity

def git(*args):
    return subprocess.check_output(["git", *args])

def canonical(raw):
    return raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def read(path):
    return git("show", f"HEAD:{path}")

path = "release/mandatory_release_inventory_v1.json"
raw = read(path)
inv = json.loads(raw)
nodes = inv["test_node_ids"]
baseline = git("show", "544257e:docs/development/independent_review/final_acceptance/targeted/baseline_mandatory_nodeids.txt").decode().splitlines()
mandatory_artifacts = inv["mandatory_artifacts"]
manifest = load_manifest()
assert len(nodes) == len(set(nodes)) == 698
assert len(set(baseline)) == 672 and set(baseline) < set(nodes)
extras = set(nodes) - set(baseline)
assert len(extras) == 26
assert {n.split("::")[0] for n in extras} == set(inv["selection_provenance"]["amendments"])
assert digest("\n".join(nodes).encode()) == inv["node_ids_sha256"] == "5ebd441507d4e2b4ba508176bda396270fe752dd9cc6ed3c95addd3819dfb4cf"
assert digest(canonical(raw)) == manifest["document_hashes"][path]["sha256"] == "6f64e5d0fe8bdf26f9859cadf20f937b4297f42e8dcd4c4fb1d4517bf1d5024a"
assert set(inv["test_files"]) == set(inv["test_file_sha256"]) == {n.split("::")[0] for n in nodes}
for pin_path, pin in inv["test_file_sha256"].items():
    assert digest(canonical(read(pin_path))) == digest(canonical(Path(pin_path).read_bytes())) == pin
assert len(mandatory_artifacts) == 29
for artifact in mandatory_artifacts:
    artifact_path = artifact["path"]
    committed = read(artifact_path)
    assert Path(artifact_path).read_bytes() == committed
    if artifact.get("hash_binding") != "detached-attestation":
        assert git("rev-parse", "HEAD:" + artifact_path).decode().strip() == artifact["producing_blob"]
        content = canonical(committed) if artifact["hash_policy"] == "sha256-lf-canonical" else committed
        assert digest(content) == artifact["sha256"]
assert not verify_inventory(manifest["document_hashes"])
assert not verify_coverage_classes(manifest)
dep = inv["dependency_identity"]
assert digest(canonical(read(dep["requirements_file"]))) == dep["requirements_sha256"]
exclusions = json.loads(read("release/optional_research_exclusions_v1.json"))
assert not set(nodes) & {row["test"] for row in exclusions["excluded_failures"]}
modules = inv["required_runtime_modules"]["static_import_closure"]
assert modules == closure(inv["test_files"])
for module in modules:
    read(module)
print(f"nodes={len(nodes)}, baseline={len(baseline)}, amendments={len(extras)}, test_file_pins={len(inv['test_files'])}, runtime_modules={len(modules)}")
print(f"artifacts={len(mandatory_artifacts)}, artifact_inventory_sha256={artifact_inventory_identity(inv)}, dependency_sha256={dep['requirements_sha256']}")
print("Manifest hashes and coverage classes valid")
