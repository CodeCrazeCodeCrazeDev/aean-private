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


def _pow(a, b):
    """Bounded exponentiation — unbounded a**b is a memory/CPU bomb
    (9**9**9 materialises a ~gigabyte bigint before any check can
    run). Bounds are on the OPERANDS, not the result."""
    if abs(a) > 1e6 or abs(b) > 1e3:
        raise ValueError("pow operands out of safe_calc bounds")
    r = a ** b
    if isinstance(r, int) and r.bit_length() > _MAX_INT_BITS:
        raise ValueError("pow result exceeds safe_calc bit bound")
    return r


_ALLOWED = {
    ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
    ast.Pow: _pow, ast.Mod: lambda a, b: a % b,
    ast.USub: lambda a: -a,
}
_FUNCS = {"sqrt": math.sqrt, "log": math.log, "exp": math.exp,
          "abs": abs, "min": min, "max": max, "round": round}
_MAX_NODES = 128
_MAX_EXPR = 256
_MAX_INT_BITS = 4096


def _checked_number(value):
    """Arithmetic receipts must be finite, real and bounded.

    Without this check float overflow can return inf, fractional powers
    can return complex values, and repeated multiplication can mint huge
    integers that later break canonical JSON/hash receipt generation."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("safe_calc result must be a real number")
    if isinstance(value, int) and value.bit_length() > _MAX_INT_BITS:
        raise ValueError("safe_calc integer result exceeds bit bound")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("safe_calc result must be finite")
    return value


def _eval(node, budget):
    budget[0] -= 1
    if budget[0] < 0:
        raise ValueError("expression too large for safe_calc")
    if isinstance(node, ast.Expression):
        return _eval(node.body, budget)
    if isinstance(node, ast.Constant) and isinstance(node.value,
                                                   (int, float)):
        return _checked_number(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED:
        return _checked_number(
            _ALLOWED[type(node.op)](_eval(node.left, budget),
                                    _eval(node.right, budget)))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED:
        return _checked_number(
            _ALLOWED[type(node.op)](_eval(node.operand, budget)))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in _FUNCS:
        return _checked_number(_FUNCS[node.func.id](
            *[_eval(a, budget) for a in node.args]))
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval(e, budget) for e in node.elts]
    raise ValueError(f"disallowed expression: {ast.dump(node)[:80]}")


def safe_calc(args: dict) -> dict:
    """Bounded arithmetic for the experiment-runner layer — AST
    whitelisted, no names/attributes/loops, bounded size and
    exponentiation. 'It computed' is one gate; 'the inputs are
    valid' and 'it applies to reality' are separate gates the
    report must state."""
    expr = args["expr"]
    if not isinstance(expr, str) or len(expr) > _MAX_EXPR:
        raise ValueError("expr too long for safe_calc")
    value = _checked_number(_eval(ast.parse(expr, mode="eval"),
                                  [_MAX_NODES]))
    return {"expr": expr, "value": value, "cost": 0.0}


def _within(path: str, root: str) -> str:
    """Resolve symlinks/junctions before applying the root jail.

    abspath-only containment is bypassable when a link inside the approved
    root points outside it: the textual path passes the prefix check and
    the filesystem then follows the link. normcase keeps the comparison
    correct on Windows, where path case is not significant."""
    p_real = os.path.realpath(path)
    r_real = os.path.realpath(root)
    p = os.path.normcase(p_real)
    r = os.path.normcase(r_real)
    if p != r and not p.startswith(r + os.sep):
        raise PermissionError(f"{p_real} outside approved root {root}")
    return p_real


def _resolve(path: str, root: str) -> str:
    """Tool args may name paths relative to the approved root or absolute
    paths already inside it; both resolve through the jail check."""
    if not os.path.isabs(path):
        path = os.path.join(root, path)
    return _within(path, root)


_ARTIFACT_NAME_RE = r"^[A-Za-z0-9][A-Za-z0-9._-]*$"
_MAX_DRAFT_CHARS = 20_000


def _artifact_name(value, kind: str) -> str:
    """CRM/support artifact names are single safe path components.

    Allowing separators or traversal would let a 'crm' draft land anywhere
    else under the approved root, weakening the typed-adapter boundary."""
    import re
    if (not isinstance(value, str)
            or not re.fullmatch(_ARTIFACT_NAME_RE, value)):
        raise ValueError(f"{kind} artifact name must be a safe file name")
    return value


def _scoped_artifact_path(root: str, subdir: str, name: str,
                          suffix: str) -> str:
    safe = _artifact_name(name, subdir)
    base = _resolve(subdir, root)
    path = _resolve(os.path.join(subdir, safe + suffix), root)
    if os.path.normcase(os.path.dirname(path)) != os.path.normcase(base):
        raise PermissionError(f"{subdir} artifact escaped its typed directory")
    return path


def _require_text(args: dict, key: str) -> str:
    value = args[key]
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be non-empty text")
    if len(value) > _MAX_DRAFT_CHARS:
        raise ValueError(f"{key} exceeds {_MAX_DRAFT_CHARS} characters")
    return value


def _write_once(path: str, text: str, kind: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(text)
    except FileExistsError:
        raise PermissionError(
            f"{kind} artifact already exists — drafts never clobber")


_FILE_READ_MAX = 512_000


def make_file_read(root: str):
    """Approved-root file reader — feeds RetrieverAgent as `fetch`.
    Excerpt = first ~400 chars so the verifier can ground claims.
    Content is capped so a multi-GB file under the root can't blow
    up the tool result or the agent's context."""
    def file_read(args: dict) -> dict:
        path = _resolve(args["path"], root)
        confidence = args.get("confidence", 0.5)
        if (isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not math.isfinite(confidence)
                or not 0 <= confidence <= 1):
            raise ValueError("confidence must be a finite probability in [0,1]")
        with open(path, encoding="utf-8", errors="replace") as f:
            content = f.read(_FILE_READ_MAX + 1)
        truncated = len(content) > _FILE_READ_MAX
        if truncated:
            content = content[:_FILE_READ_MAX]
        return {
            "summary": args.get("summary", content[:200]),
            "source_id": os.path.basename(path),
            "content": content,
            "truncated": truncated,
            "excerpt": content[:400],
            "locator": f"file://{path}",
            "observed_at": os.path.getmtime(path),
            "cost": 0.0,
            "confidence": confidence,
        }
    return file_read


_LEDGER_SUFFIXES = {".jsonl", ".db", ".sqlite", ".sqlite3",
                    ".lock", ".wal", ".hash"}


def make_draft_write(root: str):
    """Write a draft artifact under data/ventures/ (or another approved
    root). Never sends anything; the file IS the draft.

    Two protections so a tool call can't damage recorded state:
      - ledger/state-file suffixes (.jsonl, .db, .lock...) are refused —
        a draft is never a hash-chained ledger or a database;
      - existing files are never overwritten ('x' mode) — a draft can
        create or be revised by the operator, not silently clobber
        evidence."""
    def draft_write(args: dict) -> dict:
        path = _resolve(args["path"], root)
        text = _require_text(args, "text")
        if os.path.splitext(path)[1].lower() in _LEDGER_SUFFIXES:
            raise PermissionError(
                f"{os.path.basename(path)} is a ledger/state suffix — "
                "drafts never overwrite recorded state")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(text)
        except FileExistsError:
            raise PermissionError(
                f"{os.path.basename(path)} already exists — "
                "draft_write creates, it does not clobber")
        return {"written": path,
                "bytes": len(text.encode()),
                "sha": hashlib.sha256(text.encode()).hexdigest()[:16],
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
        code = args["code"]
        if not isinstance(code, str) or not code.strip():
            raise ValueError("code must be non-empty text")
        if len(code) > 4000:
            raise ValueError("code exceeds 4000 characters")
        cwd = _resolve(args.get("cwd", "."), root)
        # Minimal but WELL-FORMED child env: scrub secrets/PYTHONPATH but
        # keep the variables Python's own startup resolves. With only
        # PATH+SYSTEMROOT a Windows child probes missing TEMP/USERPROFILE/
        # APPDATA paths and spawn latency intermittently exceeded the
        # timeout under load [MEASURED: stripped env >15s where the same
        # interpreter with a normal env starts in ~4s].
        env = {k: os.environ[k] for k in (
            "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT",
            "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",
            "APPDATA", "LOCALAPPDATA", "PROGRAMDATA")
            if k in os.environ}
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            p = subprocess.run([sys.executable, "-c", code],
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
                    "timed_out": True, "timeout_s": timeout,
                    "cost": 0.0}
    return run_python


# ---------- Gate-2 draft-only venture adapters --------------------
# Typed, least-privilege workflow adapters over the LOCAL kernel store
# and venture ledger. Nothing here sends, spends, deploys, or touches
# a provider: CRM/support artifacts are files (the file IS the draft),
# analytics/finance are reads. Live provider wiring still needs the
# operator to name one AND approve each scoped action.


def make_analytics_snapshot(operator, venture_id: int | None = None):
    """Read-only funnel view over the kernel store. Acquisition ->
    activation -> retention -> revenue proxies stay SEPARATE observed
    counts -- collapsing them into one number is how funnels lie.

    The adapter is venture-scoped: in a multi-venture kernel an unscoped
    callable refuses to run rather than letting tool arguments turn a
    permission for one venture into a read over another."""
    def analytics_snapshot(args: dict) -> dict:
        requested = args.get("venture_id", venture_id)
        count = operator.db.execute(
            "SELECT COUNT(*) c FROM ventures").fetchone()["c"]
        if venture_id is None and count != 1:
            raise PermissionError(
                "analytics_snapshot requires an explicit venture binding "
                "in multi-venture kernels")
        if venture_id is None:
            sole = operator.db.execute(
                "SELECT id FROM ventures ORDER BY id LIMIT 1").fetchone()
            if sole is None:
                raise ValueError("unknown venture")
            vid = sole["id"] if requested is None else requested
            if vid != sole["id"]:
                raise PermissionError(
                    "analytics_snapshot cannot read outside its venture scope")
        else:
            vid = venture_id
            if requested != venture_id:
                raise PermissionError(
                    "analytics_snapshot cannot read outside its venture scope")
        if isinstance(vid, bool) or not isinstance(vid, int) or vid <= 0:
            raise ValueError("venture_id must be a positive integer")
        if not operator.db.execute(
                "SELECT 1 FROM ventures WHERE id=?", (vid,)).fetchone():
            raise ValueError("unknown venture")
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


def _path_parts(path: str) -> list[str]:
    parts = []
    while True:
        head, tail = os.path.split(path)
        if tail:
            parts.append(tail.lower())
            path = head
        else:
            if head:
                parts.append(head.lower())
            break
    return list(reversed(parts))


def _require_private_root(root: str) -> None:
    """Contact-bearing drafts are PII-adjacent even when unsent.

    The repository privacy boundary keeps such records under
    data/private; an arbitrary approved draft root is not enough."""
    parts = _path_parts(os.path.realpath(root))
    if not any(parts[i] == "data" and i + 1 < len(parts)
               and parts[i + 1] == "private"
               for i in range(len(parts))):
        raise PermissionError(
            "contact drafts must be written under data/private")


def _require_contact_alias(value) -> str:
    import re
    if (not isinstance(value, str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", value)
            or (value.isdigit() and len(value) >= 7)):
        raise ValueError(
            "contact must be a private contact alias such as contact-07, "
            "not an email, name or phone number")
    return value


def make_crm_draft(root: str):
    """Draft a typed CRM note under <root>/crm/. The file IS the draft;
    nothing is sent or synced. consent_ref is mandatory metadata --
    contacts enter the pipeline only with a recorded basis."""
    def crm_draft(args: dict) -> dict:
        _require_consent(args)
        _require_private_root(root)
        alias = _require_contact_alias(args.get("contact"))
        path = _scoped_artifact_path(
            root, "crm", args.get("name", "note"), ".json")
        record = {"contact_alias": alias,
                  "note": _require_text(args, "note"),
                  "consent_ref": args["consent_ref"],
                  "basis": args.get("basis", "operator_input"),
                  "draft_only": True}
        body = json.dumps(record, sort_keys=True, indent=1,
                          allow_nan=False)
        _write_once(path, body, "crm")
        return {"written": path, "draft_only": True,
                "sha": hashlib.sha256(body.encode()).hexdigest()[:16],
                "cost": 0.0}
    return crm_draft


def make_support_draft(root: str):
    """Draft a support reply under <root>/support/. Never sends --
    a human reviews the file. consent_ref required."""
    def support_draft(args: dict) -> dict:
        _require_consent(args)
        _require_private_root(root)
        path = _scoped_artifact_path(
            root, "support", args.get("ticket", "reply"), ".txt")
        text = (f"[draft reply -- consent {args['consent_ref']}; "
                f"not sent]\n\n{_require_text(args, 'text')}")
        _write_once(path, text, "support")
        return {"written": path, "draft_only": True, "sent": False,
                "bytes": len(text.encode()), "cost": 0.0}
    return support_draft


def _verify_venture_jsonl(lines: list[str]) -> list[dict]:
    """Parse and verify the append-only venture hash chain before use.

    A finance projection is only as trustworthy as its ledger. Adapting a
    tampered chain as 'observed ledger events' would launder corruption
    into an evidence-looking result. Use the canonical ledger_read replay
    rules — including the event-id binding — rather than a divergent copy."""
    from .ledger_read import verify_chain
    events = [json.loads(line) for line in lines if line.strip()]
    if not events:
        raise ValueError("venture ledger empty: missing genesis event")
    if events[0].get("kind") != "venture":
        raise ValueError("venture ledger genesis event is missing or invalid")
    verdict = verify_chain(events)
    if not verdict["ok"]:
        line = verdict.get("bad_index", 0) + 1
        raise ValueError(
            f"venture ledger hash chain broken at line {line}: "
            f"{verdict.get('reason')}")
    return events


def _finite_measurement(value, name: str):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value)):
        raise ValueError(f"{name} must be a finite number")
    return value


def make_finance_snapshot(jsonl_path: str):
    """Read-only cash/experiment view over a venture JSONL ledger:
    approved budgets, recorded outcome metrics, latest values per
    metric -- observed/inferred labels preserved from the ledger."""
    def finance_snapshot(args: dict) -> dict:
        approved, metrics, metric_basis = 0.0, {}, {}
        missing_budget_reviews = 0
        n = {"proposals": 0, "reviews": 0, "outcomes": 0, "results": 0}
        with open(jsonl_path, encoding="utf-8") as f:
            events = _verify_venture_jsonl(f.readlines())
        for e in events:
            if e.get("kind") == "proposal":
                n["proposals"] += 1
            elif e.get("kind") == "review":
                n["reviews"] += 1
                amount = e.get("approved_budget")
                if amount is None:
                    if e.get("approved") is True:
                        missing_budget_reviews += 1
                    continue
                amount = _finite_measurement(
                    amount, "approved_budget")
                if amount < 0:
                    raise ValueError("approved_budget must be nonnegative")
                if e.get("approved") is True:
                    approved += amount
                    if not math.isfinite(approved):
                        raise ValueError("approved budget total overflowed")
            elif e.get("kind") == "outcomes":
                n["outcomes"] += 1
                row_metrics = e.get("metrics")
                if not isinstance(row_metrics, dict):
                    raise ValueError("outcomes metrics must be an object")
                for key, value in row_metrics.items():
                    if not isinstance(key, str) or not key.strip():
                        raise ValueError("outcome metric names must be text")
                    metrics[key] = _finite_measurement(
                        value, f"outcome metric {key}")
                    metric_basis[key] = e.get("basis", "missing")
            elif e.get("kind") == "result":
                n["results"] += 1
                metric = e.get("metric")
                if not isinstance(metric, str) or not metric.strip():
                    raise ValueError("result metric name must be text")
                metrics[metric] = _finite_measurement(
                    e.get("metric_value"), f"result metric {metric}")
                metric_basis[metric] = e.get("basis", "missing")
        return {"approved_budget_total": approved,
                "missing_budget_reviews": missing_budget_reviews,
                "events": n, "metric_latest": metrics,
                "metric_basis": metric_basis,
                "runway_months": None,
                "note": "runway needs a burn series the ledger does not "
                        "yet carry -- reported as missing, not zero",
                "evidence": "observed ledger events",
                "cost": 0.0}
    return finance_snapshot
