"""Validate AEAN's architectural-upgrades-v1 contract (seven upgrades)."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/architectural_upgrades_v1.json"
PROTOCOL = "architectural-upgrades-v1"
PARENT = "entrepreneurial-intelligence-system-v1"
UPGRADE_IDS = (
    "01_economic_world_model", "02_decision_intelligence",
    "03_scientific_discovery", "04_execution_fabric",
    "05_economic_safety_kernel", "06_software_commerce",
    "07_evidence_gated_learning",
)
UPGRADE_FIELDS = ("id", "protocol", "module", "test", "binds", "invariants",
                  "evidence_ceiling", "exit_gate")
DEFERRED = ("A2A", "AP2")
DECISION_FALSE = (
    "validated_customers", "real_transactions_processed",
    "real_world_competence_acquired", "autonomous_external_actions_enabled",
    "a2a_implemented", "ap2_implemented", "learned_policy_promoted",
)
SAFETY_KERNEL_IMPORTS = {"__future__", "hashlib", "json", "time",
                         ".authorization"}


def _module_protocol(path: Path) -> str | None:
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "PROTOCOL"
                for t in node.targets) and isinstance(node.value,
                                                      ast.Constant):
            return node.value.value
    return None


def _imports(path: Path) -> set[str]:
    out = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            out.add("." * node.level + (node.module or ""))
        elif isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
    return out


def verify(doc: Mapping[str, Any], root: Path = ROOT) -> dict:
    errors: list[str] = []
    if doc.get("protocol_id") != PROTOCOL:
        errors.append("protocol_id")
    if doc.get("parent_contract") != PARENT:
        errors.append("parent_contract")
    if doc.get("external_actions_authorized") is not False:
        errors.append("external_actions_authorized must be false")
    if doc.get("new_spending_cap") != 0:
        errors.append("new_spending_cap must be 0")
    if doc.get("customer_facing_autonomy_ceiling") != \
            "L1_drafts_recommendations":
        errors.append("customer_facing_autonomy_ceiling")
    ups = doc.get("upgrades") or []
    if tuple(u.get("id") for u in ups) != UPGRADE_IDS:
        errors.append("upgrades must be the seven ids in order")
    protocols = set()
    for u in ups:
        uid = u.get("id")
        if tuple(u) != UPGRADE_FIELDS:
            errors.append(f"{uid}: fields")
            continue
        for rel in [u["module"], u["test"], *u["binds"]]:
            if not (root / rel).is_file():
                errors.append(f"{uid}: missing {rel}")
        if not u["binds"]:
            errors.append(f"{uid}: must bind existing authorities")
        if not u["invariants"] or not u["exit_gate"]:
            errors.append(f"{uid}: invariants and exit gate required")
        if u["evidence_ceiling"] != "synthetic_unit_tests":
            errors.append(f"{uid}: evidence ceiling overclaimed")
        if u["protocol"] in protocols:
            errors.append(f"{uid}: duplicate protocol")
        protocols.add(u["protocol"])
        mod = root / u["module"]
        if mod.is_file() and _module_protocol(mod) != u["protocol"]:
            errors.append(f"{uid}: module PROTOCOL drift")
        test = root / u["test"]
        if test.is_file() and Path(u["module"]).stem not in \
                test.read_text(encoding="utf-8"):
            errors.append(f"{uid}: test does not exercise module")
    sk = root / "ops/safety_kernel.py"
    if sk.is_file() and not _imports(sk) <= SAFETY_KERNEL_IMPORTS:
        errors.append("safety kernel imports beyond its independent set")
    kernel = root / "ops/kernel.py"
    if kernel.is_file() and "require_reserved" not in \
            kernel.read_text(encoding="utf-8"):
        errors.append("kernel execute_tool no longer consults safety kernel")
    deferred = doc.get("deferred_protocols") or []
    if tuple(d.get("name") for d in deferred) != DEFERRED or \
            any(d.get("implemented") is not False or not d.get("precondition")
                for d in deferred):
        errors.append("A2A/AP2 must stay deferred with a precondition")
    decision = doc.get("current_decision") or {}
    if set(decision) != set(DECISION_FALSE) or \
            any(decision[k] is not False for k in DECISION_FALSE):
        errors.append("current_decision flags must all be false")
    return {"valid": not errors, "errors": errors, "protocol": PROTOCOL,
            "upgrades": len(ups)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("verify", "show"))
    ap.add_argument("--path", default=str(DEFAULT))
    args = ap.parse_args(argv)
    doc = json.loads(Path(args.path).read_text(encoding="utf-8"))
    if args.command == "show":
        for u in doc["upgrades"]:
            print(f"{u['id']}: {u['module']} -> exit gate: {u['exit_gate']}")
        return 0
    result = verify(doc)
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
