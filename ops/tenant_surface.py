"""Static inventory of tenant-bearing database access surfaces.

The inventory is a review aid, not a security proof. It finds Python functions
that both access a database and appear venture-scoped, records locally visible
guard calls, and pins the sensitive read entry points migrated in v1.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any


PROTOCOL = "tenant-data-surface-v1"
SCAN_ROOTS = ("ops", "scripts", "cockpit")
DB_CALLS = {"execute", "executemany", "executescript"}
GUARDS = {"require", "require_tenant_access", "require_tenant_read"}

# These are public sensitive reads that must not silently lose their guard.
REQUIRED_GUARDED_READS = {
    "ops/entitlements.py:EntitlementService.get": "data:entitlement:read",
    "ops/entitlements.py:EntitlementService.list": "data:entitlement:read",
    "ops/entitlements.py:EntitlementService.effective_access":
        "data:entitlement:read",
    "ops/entitlements.py:EntitlementService.replay":
        "data:entitlement:read",
    "ops/financial_journal.py:FinancialJournal.get_account":
        "data:financial:read",
    "ops/financial_journal.py:FinancialJournal.get_entry":
        "data:financial:read",
    "ops/financial_journal.py:FinancialJournal.reconciliation_queue":
        "data:financial:read",
    "ops/financial_journal.py:FinancialJournal.trial_balance":
        "data:financial:read",
    "ops/financial_journal.py:FinancialJournal.verify":
        "data:financial:read",
    "ops/outcome_orders.py:OutcomeOrderService.replay_order":
        "data:order:read",
    "ops/software_selection.py:SoftwareSelectionService.replay":
        "data:selection:read",
    "ops/software_selection_screen.py:build_selection_screen":
        "data:selection:read",
}

# This screen contains no database query itself; it delegates to the guarded
# replay entry point. The declaration is verified against real source paths and
# the target must remain in REQUIRED_GUARDED_READS.
REQUIRED_DELEGATED_READS = {
    "ops/outcome_order_screen.py:build_order_screen":
        "ops/outcome_orders.py:OutcomeOrderService.replay_order",
}


def _call_name(node: ast.Call) -> str | None:
    function = node.func
    if isinstance(function, ast.Attribute):
        return function.attr
    if isinstance(function, ast.Name):
        return function.id
    return None


def _strings(node: ast.AST) -> list[str]:
    return [child.value for child in ast.walk(node)
            if isinstance(child, ast.Constant)
            and isinstance(child.value, str)]


def _access_kinds(text: str) -> list[str]:
    upper = text.upper()
    kinds = []
    if any(word in upper for word in ("SELECT ", "PRAGMA ", "WITH ")):
        kinds.append("read")
    if any(word in upper for word in (
            "INSERT ", "UPDATE ", "DELETE ", "REPLACE ", "ALTER ",
            "CREATE ", "DROP ")):
        kinds.append("write")
    return kinds or ["unknown"]


def _function_rows(tree: ast.AST, relative: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def walk(body, class_name: str | None = None):
        for node in body:
            if isinstance(node, ast.ClassDef):
                walk(node.body, node.name)
                continue
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            calls = [child for child in ast.walk(node)
                     if isinstance(child, ast.Call)]
            has_db_call = any(_call_name(call) in DB_CALLS for call in calls)
            has_guard_call = any(_call_name(call) in GUARDS for call in calls)
            if not has_db_call and not has_guard_call:
                continue
            text = "\n".join(_strings(node))
            args = {arg.arg for arg in (
                list(node.args.posonlyargs) + list(node.args.args) +
                list(node.args.kwonlyargs))}
            venture_scoped = (
                "venture_id" in text.lower() or
                bool(args & {"venture_id", "venture", "vid"}))
            if not venture_scoped:
                continue
            guards = sorted({_call_name(call) for call in calls
                             if _call_name(call) in GUARDS})
            name = f"{class_name}.{node.name}" if class_name else node.name
            rows.append({
                "surface": f"{relative}:{name}",
                "file": relative,
                "function": name,
                "line": node.lineno,
                "access": _access_kinds(text) if has_db_call else ["delegated"],
                "direct_guards": guards,
                "tenant_filter_visible": "venture_id" in text.lower(),
            })
    walk(getattr(tree, "body", []))
    return rows


def inventory(root: str | Path) -> list[dict[str, Any]]:
    base = Path(root).resolve()
    rows = []
    for folder in SCAN_ROOTS:
        directory = base / folder
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*.py")):
            relative = path.relative_to(base).as_posix()
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"),
                                 filename=relative)
            except (OSError, UnicodeError, SyntaxError) as exc:
                rows.append({"surface": relative, "file": relative,
                             "function": None, "line": None,
                             "access": ["parse_error"],
                             "direct_guards": [],
                             "tenant_filter_visible": False,
                             "error": type(exc).__name__})
                continue
            rows.extend(_function_rows(tree, relative))
    return sorted(rows, key=lambda row: (
        row["file"], row["line"] if row["line"] is not None else -1,
        row["function"] or ""))


def report(root: str | Path) -> dict[str, Any]:
    base = Path(root).resolve()
    rows = inventory(base)
    indexed = {row["surface"]: row for row in rows}
    required = []
    errors = []
    for surface, action in REQUIRED_GUARDED_READS.items():
        row = indexed.get(surface)
        guarded = bool(row and "require_tenant_read" in row["direct_guards"])
        required.append({"surface": surface, "action": action,
                         "present": row is not None,
                         "directly_guarded": guarded})
        if row is None:
            errors.append(f"required surface missing: {surface}")
        elif not guarded:
            errors.append(f"required tenant-read guard missing: {surface}")
    delegated = []
    for surface, target in REQUIRED_DELEGATED_READS.items():
        path_text = surface.split(":", 1)[0]
        present = (base / path_text).is_file()
        target_guarded = any(
            row["surface"] == target and row["directly_guarded"]
            for row in required)
        delegated.append({"surface": surface, "target": target,
                          "present": present,
                          "target_guarded": target_guarded})
        if not present:
            errors.append(f"delegating surface missing: {surface}")
        if not target_guarded:
            errors.append(f"delegated guard target invalid: {target}")
    directly_guarded = [row for row in rows if row["direct_guards"]]
    unguarded = [row for row in rows if not row["direct_guards"]]
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "scan_roots": list(SCAN_ROOTS),
        "surface_count": len(rows),
        "directly_guarded_count": len(directly_guarded),
        "unmigrated_surface_count": len(unguarded),
        "required_guarded_reads": required,
        "required_delegated_reads": delegated,
        "unmigrated_surfaces": unguarded,
        "static_inventory_is_security_proof": False,
        "complete_query_coverage": False,
        "production_isolation_qualified": False,
    }
