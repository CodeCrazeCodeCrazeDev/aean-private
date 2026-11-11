"""Bounded tool adapters — the callables execute_tool() wraps. Each
returns the RetrieverAgent result shape. None of these send, spend,
or touch the network; the operator still gates them by permission.

file_read   — read a file under an approved root (saved pages,
              exported data); the honest substitute for live fetch
draft_write — write draft content into data/ventures/ only
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import os
import time


_ALLOWED = {
    ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a ** b, ast.Mod: lambda a, b: a % b,
    ast.USub: lambda a: -a,
}
_FUNCS = {"sqrt": math.sqrt, "log": math.log, "exp": math.exp,
          "abs": abs, "min": min, "max": max, "round": round}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value,
                                                   (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED:
        return _ALLOWED[type(node.op)](_eval(node.left),
                                      _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED:
        return _ALLOWED[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in _FUNCS:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    if isinstance(node, ast.List) or isinstance(node, ast.Tuple):
        return [_eval(e) for e in node.elts]
    raise ValueError(f"disallowed expression: {ast.dump(node)[:80]}")


def safe_calc(args: dict) -> dict:
    """Bounded arithmetic for the experiment-runner layer — AST
    whitelisted, no names/attributes/loops. 'It computed' is one
    gate; 'the inputs are valid' and 'it applies to reality' are
    separate gates the report must state."""
    expr = args["expr"]
    value = _eval(ast.parse(expr, mode="eval"))
    return {"expr": expr, "value": value, "cost": 0.0}


def _within(path: str, root: str) -> str:
    p = os.path.abspath(path)
    r = os.path.abspath(root)
    if p != r and not p.startswith(r + os.sep):
        raise PermissionError(f"{p} outside approved root {root}")
    return p


def _resolve(path: str, root: str) -> str:
    """Tool args may name paths relative to the approved root or absolute
    paths already inside it; both resolve through the jail check."""
    if not os.path.isabs(path):
        path = os.path.join(root, path)
    return _within(path, root)


def make_file_read(root: str):
    """Approved-root file reader — feeds RetrieverAgent as `fetch`.
    Excerpt = first ~400 chars so the verifier can ground claims."""
    def file_read(args: dict) -> dict:
        path = _resolve(args["path"], root)
        with open(path, encoding="utf-8", errors="replace") as f:
            content = f.read()
        return {
            "summary": args.get("summary", content[:200]),
            "source_id": os.path.basename(path),
            "content": content,
            "excerpt": content[:400],
            "locator": f"file://{path}",
            "observed_at": os.path.getmtime(path),
            "cost": 0.0,
            "confidence": args.get("confidence", 0.5),
        }
    return file_read


def make_draft_write(root: str):
    """Write a draft artifact under data/ventures/ (or another approved
    root). Never sends anything; the file IS the draft."""
    def draft_write(args: dict) -> dict:
        path = _resolve(args["path"], root)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(args["text"])
        return {"written": path,
                "bytes": len(args["text"].encode()),
                "sha": hashlib.sha256(
                    args["text"].encode()).hexdigest()[:16],
                "cost": 0.0}
    return draft_write


def make_run_python(root: str, timeout: float = 15.0,
                    max_output: int = 4000):
    """Bounded code execution: runs `code` via sys.executable -c with cwd
    jailed under the approved root, a wall-clock timeout and truncated
    output. Best-effort containment only -- there is NO OS-level sandbox;
    network/file access outside the root is not prevented, so the kernel
    must gate this tool behind an explicit permission."""
    import subprocess
    import sys

    def run_python(args: dict) -> dict:
        cwd = _resolve(args.get("cwd", "."), root)
        env = {"PATH": os.environ.get("PATH", ""),
               "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
               "PYTHONIOENCODING": "utf-8"}
        try:
            p = subprocess.run([sys.executable, "-c", args["code"]],
                               cwd=cwd, env=env, timeout=timeout,
                               capture_output=True, text=True)
            return {"returncode": p.returncode,
                    "stdout": p.stdout[:max_output],
                    "stderr": p.stderr[:max_output],
                    "truncated": len(p.stdout) + len(p.stderr)
                                 > 2 * max_output,
                    "cost": 0.0}
        except subprocess.TimeoutExpired:
            return {"returncode": None, "stdout": "", "stderr": "",
                    "timeout_s": timeout, "cost": 0.0}
    return run_python


# ---------- Gate-2 draft-only venture adapters --------------------
# Typed, least-privilege workflow adapters over the LOCAL kernel store
# and venture ledger. Nothing here sends, spends, deploys, or touches
# a provider: CRM/support artifacts are files (the file IS the draft),
# analytics/finance are reads. Live provider wiring still needs the
# operator to name one AND approve each scoped action.


def make_analytics_snapshot(operator):
    """Read-only funnel view over the kernel store. Acquisition ->
    activation -> retention -> revenue proxies stay SEPARATE observed
    counts -- collapsing them into one number is how funnels lie."""
    def analytics_snapshot(args: dict) -> dict:
        vid = args["venture_id"]
        reports = operator.db.execute(
            "SELECT status, provenance, COUNT(*) c FROM reports "
            "WHERE venture_id=? GROUP BY status, provenance",
            (vid,)).fetchall()
        tasks = operator.db.execute(
            "SELECT status, COUNT(*) c FROM tasks WHERE venture_id=? "
            "GROUP BY status", (vid,)).fetchall()
        arts = operator.db.execute(
            "SELECT COUNT(*) c FROM artifacts WHERE venture_id=?",
            (vid,)).fetchone()["c"]
        cost = operator.db.execute(
            "SELECT SUM(cost_incurred) s FROM tasks WHERE venture_id=?",
            (vid,)).fetchone()["s"] or 0.0
        return {"venture_id": vid,
                "reports": [{"status": r["status"],
                             "provenance": r["provenance"], "n": r["c"]}
                            for r in reports],
                "tasks_by_status": {r["status"]: r["c"] for r in tasks},
                "artifacts": arts, "cost_incurred_total": cost,
                "evidence": "observed kernel counts",
                "cost": 0.0}
    return analytics_snapshot


def _require_consent(args: dict):
    if not args.get("consent_ref"):
        raise ValueError("consent_ref required -- contacts are "
                         "consent-gated even as drafts")


def make_crm_draft(root: str):
    """Draft a typed CRM note under <root>/crm/. The file IS the draft;
    nothing is sent or synced. consent_ref is mandatory metadata --
    contacts enter the pipeline only with a recorded basis."""
    def crm_draft(args: dict) -> dict:
        _require_consent(args)
        path = _resolve(os.path.join(
            "crm", args.get("name", "note") + ".json"), root)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        record = {"contact": args.get("contact", ""),
                  "note": args["note"],
                  "consent_ref": args["consent_ref"],
                  "basis": args.get("basis", "operator_input"),
                  "draft_only": True}
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(record, sort_keys=True, indent=1))
        return {"written": path, "draft_only": True,
                "sha": hashlib.sha256(
                    json.dumps(record, sort_keys=True).encode()
                ).hexdigest()[:16], "cost": 0.0}
    return crm_draft


def make_support_draft(root: str):
    """Draft a support reply under <root>/support/. Never sends --
    a human reviews the file. consent_ref required."""
    def support_draft(args: dict) -> dict:
        _require_consent(args)
        path = _resolve(os.path.join(
            "support", args.get("ticket", "reply") + ".txt"), root)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        text = (f"[draft reply -- consent {args['consent_ref']}; "
                f"not sent]\n\n{args['text']}")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return {"written": path, "draft_only": True, "sent": False,
                "bytes": len(text.encode()), "cost": 0.0}
    return support_draft


def make_finance_snapshot(jsonl_path: str):
    """Read-only cash/experiment view over a venture JSONL ledger:
    approved budgets, recorded outcome metrics, latest values per
    metric -- observed/inferred labels preserved from the ledger."""
    import json as _json

    def finance_snapshot(args: dict) -> dict:
        approved, metrics = 0.0, {}
        n = {"proposals": 0, "reviews": 0, "outcomes": 0, "results": 0}
        with open(jsonl_path, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                e = _json.loads(line)
                if e.get("kind") == "proposal":
                    n["proposals"] += 1
                elif e.get("kind") == "review":
                    n["reviews"] += 1
                    approved += e.get("approved_budget") or 0.0
                elif e.get("kind") == "outcomes":
                    n["outcomes"] += 1
                    metrics.update(e.get("metrics") or {})
                elif e.get("kind") == "result":
                    n["results"] += 1
                    metrics[e["metric"]] = e["metric_value"]
        return {"approved_budget_total": approved,
                "events": n, "metric_latest": metrics,
                "runway_months": None,
                "note": "runway needs a burn series the ledger does not "
                        "yet carry -- reported as missing, not zero",
                "evidence": "observed ledger events",
                "cost": 0.0}
    return finance_snapshot
