"""Offline acceptance check of the release verifier with synthetic evidence."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from scripts.release_manifest_lib import canonical_hash
from scripts.verify_release_attestation import verify_attestation


def main():
    head, tree = subprocess.check_output(
        ["git", "rev-parse", "HEAD", "HEAD^{tree}"], text=True).splitlines()
    inventory = Path("release/mandatory_release_inventory_v1.json")
    deferred = [a["path"] for a in json.loads(inventory.read_bytes())["mandatory_artifacts"]
                if a.get("hash_binding") == "detached-attestation"]
    binding = {path: {**canonical_hash(path), "blob": subprocess.check_output(
        ["git", "rev-parse", f"HEAD:{path}"], text=True).strip()} for path in deferred}
    attestation = {
        "candidate_commit": head, "candidate_tree_sha1": tree,
        "mandatory_inventory_sha256": canonical_hash(str(inventory))["sha256"],
        "mandatory_inventory_hash_method": "sha256-lf-canonical",
        "mandatory_node_ids_sha256": json.loads(inventory.read_bytes())["node_ids_sha256"],
        "dependency_inventory_sha256": json.loads(inventory.read_bytes())["dependency_identity"]["requirements_sha256"],
        "deferred_artifact_bindings": binding,
    }
    results = {"pristine": verify_attestation(attestation)}
    assert results["pristine"] == []
    for path in deferred:
        results[path] = {}
        for mutation in ("missing", "wrong_blob", "wrong_digest"):
            change = copy.deepcopy(attestation)
            fields = change["deferred_artifact_bindings"]
            if mutation == "missing":
                fields.pop(path)
            else:
                key = {"wrong_blob": "blob", "wrong_digest": "sha256"}[mutation]
                fields[path][key] = "0" * len(fields[path][key])
            results[path][mutation] = verify_attestation(change)
    wrong_source = dict(attestation, candidate_commit="0" * 40)
    results["wrong_candidate"] = verify_attestation(wrong_source)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for path in [str(inventory), *deferred]:
            dest = base / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(Path(path).read_bytes())
        for path in deferred:
            dest = base / path
            original = dest.read_bytes()
            dest.write_bytes(original.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            results[path]["crlf"] = verify_attestation(attestation, base=tmp)
            dest.write_bytes(original + b"\nmodified")
            results[path]["substituted_file"] = verify_attestation(attestation, base=tmp)
            dest.write_bytes(original)
    raw = inventory.read_bytes().replace(b"\r\n", b"\n")
    results["inventory_hashes"] = {
        "LF": hashlib.sha256(raw).hexdigest(),
        "CRLF": hashlib.sha256(raw.replace(b"\n", b"\r\n")).hexdigest(),
    }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
