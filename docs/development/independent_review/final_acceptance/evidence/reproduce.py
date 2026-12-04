"""Offline checks from the frozen candidate root, using local fixtures only."""
import hashlib
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

from ops.semantic_enhancement import parse_provider_response
from scripts.release_manifest_lib import canonical_hash

def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def main():
    manifest = json.loads(Path("release/release_manifest_v1.json").read_text())
    inventory = {}
    for name, expected in manifest["document_hashes"].items():
        f = Path(name)
        actual = canonical_hash(f) if f.is_file() else None
        inventory[name] = {"expected": expected, "actual": actual,
                           "matches": actual == expected}
    original = "bf0780c3b9f989b4a2bb40dd7fa0c8243738834b"
    root = "docs/development/independent_review"
    pins = json.loads(git("show", f"{original}:{root}/evidence_sha256.json"))
    original_matches = {}
    for name, pin in pins.items():
        raw = subprocess.check_output(["git", "show", f"{original}:{root}/{name}"])
        original_matches[name] = digest(raw) == pin
    assert all(original_matches.values())
    base = dict(sector="retail", customer_segment="households", goal_type="grow",
                confidence=0.6, abstain=False)
    mutations = {
        "nan":{"confidence":float("nan")},
        "positive_infinity":{"confidence":float("inf")},
        "negative_infinity":{"confidence":float("-inf")},
        "bool_confidence":{"confidence":True},
        "outside_range":{"confidence":2},
        "negative_confidence":{"confidence":-0.1},
        "string_confidence":{"confidence":"0.6"},
        "string_boolean":{"abstain":"false"},
        "number_boolean":{"abstain":1},
        "unexpected":{"extra":"field"},
        "wrong_type":{"sector":4},
        "bad_goal":{"goal_type":"unrecognized"},
        "valid":{},
    }
    semantic = {name:parse_provider_response(json.dumps(base | change))
                for name, change in mutations.items()}
    semantic["missing_fields"] = parse_provider_response('{"abstain":false,"confidence":0.6}')
    semantic["malformed"] = parse_provider_response('{"abstain":')
    manifest_revision = manifest["revision"]
    result = {
        "candidate": git("rev-parse","HEAD"),
        "tree": git("rev-parse","HEAD^{tree}"),
        "tracked_changes": git("status","--porcelain"),
        "manifest_reference": git("rev-parse",manifest_revision),
        "implementation_test_reference": git("rev-parse","e54e87a"),
        "changes_from_manifest_reference": git("diff","--name-status",manifest_revision,"HEAD"),
        "changes_from_test_reference": git("diff","--name-status","e54e87a","HEAD"),
        "manifest_inventory": inventory,
        "requirements": digest(Path("release/requirements-v1.txt").read_bytes()),
        "original_evidence_matches": original_matches,
        "python": sys.version,
        "platform": platform.platform(),
        "visible_logical_cpus": os.cpu_count(),
        "dependencies": {p.metadata["Name"]:p.version for p in importlib.metadata.distributions()},
        "semantic": semantic,
    }
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
if __name__ == "__main__":
    main()
