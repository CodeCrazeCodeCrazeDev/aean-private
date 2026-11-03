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
