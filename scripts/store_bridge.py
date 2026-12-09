"""store-bridge-v1 -- contract verifier + read-only bridge audit CLI.

Machine record: audit/store_bridge_v1.json. Doc:
docs/85_STORE_BRIDGE_V1.md. Module: ops/store_bridge.py.

Commands:
  verify                      validate the contract (exit 1 on drift)
  show                        print a contract summary
  audit                       run the read-only bridge over supplied stores
                              (--kernel-db, --ventures-dir, --catalogs)
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_REL = "audit/store_bridge_v1.json"
PROTOCOL = "store-bridge-v1"
EDGE_IDS = ("venture_identity", "kernel_internal_fk",
            "jsonl_internal_reference", "catalog_venture_binding")
STRUCTURAL_FLAGS = ("mutates", "merges_stores", "write_routing",
                    "atomic_cross_store_commits", "migration_authorized",
                    "semantic_cross_store_reconciliation",
                    "crash_recovery_qualified", "production_authority")
HONESTY_FLAGS = ("canonical_store_established", "ar_005_closed",
                 "g07_closed", "real_world_evidence",
                 "capability_promoted", "external_action_authorized")


def _repo_path(root: Path, rel: str) -> Path:
    return root / rel


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _module_protocol(path: Path):
    """Return the PROTOCOL constant of a module without importing it."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "PROTOCOL"
                for t in node.targets):
            try:
                return ast.literal_eval(node.value)
            except ValueError:
                return None
    return None


def _non_empty_strings(value) -> bool:
    return (isinstance(value, list) and bool(value)
            and all(isinstance(v, str) and v.strip() for v in value))


def validate_contract(data: dict, *, root: Path = ROOT) -> dict:
    errors: list[str] = []

    def err(msg):
        errors.append(msg)

    if data.get("protocol_id") != PROTOCOL:
        err(f"protocol_id must be {PROTOCOL!r}")
    for key in ("date", "doc", "name", "purpose", "claim_boundary",
                "scope", "systems_of_record_binding",
                "read_contract_binding", "edge_types", "not_checked",
                "structural_flags", "honesty_flags", "verification"):
        if key not in data:
            err(f"missing section: {key}")

    doc_rel = data.get("doc")
    if isinstance(doc_rel, str) and not _repo_path(root, doc_rel).is_file():
        err(f"doc path missing: {doc_rel}")

    boundary = data.get("claim_boundary") or {}
    for key in ("is", "is_not"):
        if not isinstance(boundary.get(key), str) or not boundary[key].strip():
            err(f"claim_boundary.{key} must be a non-empty string")

    for section, rel, protocol in (
            ("systems_of_record_binding", "module", "store-consistency-v1"),
            ("read_contract_binding", "module", "store-adapters-v1")):
        binding = data.get(section) or {}
        mod_rel = binding.get(rel)
        if not isinstance(mod_rel, str):
            err(f"{section}.{rel} must be a path string")
            continue
        mod_path = _repo_path(root, mod_rel)
        if not mod_path.is_file():
            err(f"{section} module path missing: {mod_rel}")
        elif _module_protocol(mod_path) != protocol:
            err(f"{section} module protocol drift: {mod_rel} "
                f"(expected {protocol})")

    edges = data.get("edge_types") or []
    edge_ids = [e.get("id") for e in edges if isinstance(e, dict)]
    if sorted(edge_ids) != sorted(EDGE_IDS) or len(edge_ids) != len(edges):
        err(f"edge_types must be exactly {list(EDGE_IDS)}")
    for e in edges:
        if not isinstance(e, dict):
            continue
        for key in ("kind", "declared_fields", "semantics",
                    "source_contracts"):
            if key not in e:
                err(f"edge {e.get('id')}: missing {key}")
        if not isinstance(e.get("declared_fields"), dict) \
                or not e["declared_fields"]:
            err(f"edge {e.get('id')}: declared_fields must be a "
                "non-empty mapping")
        if not _non_empty_strings(e.get("source_contracts")):
            err(f"edge {e.get('id')}: source_contracts must be "
                "non-empty strings")

    if not _non_empty_strings(data.get("not_checked")):
        err("not_checked must be a non-empty list of strings")

    flags = data.get("structural_flags") or {}
    if sorted(flags) != sorted(STRUCTURAL_FLAGS):
        err("structural_flags keys drifted")
    for name in STRUCTURAL_FLAGS:
        if flags.get(name) is not False:
            err(f"structural_flags.{name} must be false")

    honesty = data.get("honesty_flags") or {}
    if sorted(honesty) != sorted(HONESTY_FLAGS):
        err("honesty_flags keys drifted")
    for name in HONESTY_FLAGS:
        if honesty.get(name) is not False:
            err(f"honesty_flags.{name} must be false")

    module_rel = "ops/store_bridge.py"
    module_path = _repo_path(root, module_rel)
    if not module_path.is_file():
        err(f"module path missing: {module_rel}")
    elif _module_protocol(module_path) != PROTOCOL:
        err(f"module protocol drift: {module_rel}")
    test_rel = "tests/test_store_bridge.py"
    if not _repo_path(root, test_rel).is_file():
        err(f"test path missing: {test_rel}")

    summary = {
        "edge_count": len(edges),
        "not_checked_count": len(data.get("not_checked") or []),
        "structural_flags_false": sum(
            1 for v in flags.values() if v is False),
        "honesty_flags_false": sum(
            1 for v in honesty.values() if v is False),
    }
    return {"protocol_id": PROTOCOL, "valid": not errors,
            "errors": errors, "summary": summary}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify")
    sub.add_parser("show")
    au = sub.add_parser("audit")
    au.add_argument("--kernel-db", default=None)
    au.add_argument("--ventures-dir", default=None)
    au.add_argument("--catalogs", nargs="*", default=[])
    ap.add_argument("--contract", default=str(ROOT / CONTRACT_REL))
    args = ap.parse_args(argv)

    if args.cmd == "audit":
        sys.path.insert(0, str(ROOT))
        from ops.store_bridge import bridge_report
        out = bridge_report(kernel_db=args.kernel_db,
                            ventures_dir=args.ventures_dir,
                            catalogs=args.catalogs)
        print(json.dumps(out, indent=2, default=str))
        return 0 if out["valid"] else 1

    data = _read_json(Path(args.contract))
    if args.cmd == "show":
        print(json.dumps({
            "protocol_id": data.get("protocol_id"),
            "doc": data.get("doc"),
            "edge_types": [e.get("id") for e in data.get("edge_types", [])],
            "structural_flags": data.get("structural_flags"),
            "honesty_flags": data.get("honesty_flags"),
        }, indent=2))
        return 0
    result = validate_contract(data)
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
