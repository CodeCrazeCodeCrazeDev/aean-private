"""Connector registry — connector-contract-v1.

Spec: docs/CONNECTOR_CONTRACT_V1.md. The execution-plane counterpart of
ops/outcome_package.py: packages declare what they need; connectors
declare what they can do, at what side-effect class, under whose
authority. This module validates the declaration, tracks the listing
lifecycle, and derives reputation from kernel receipts.

It grants NOTHING. Authorization stays with Operator.execute_tool
(permission -> budget reservation -> callable -> receipt) and
ops/approvals.py (per-action operator approval). A listed connector is
a reviewed catalog entry, not a permission.
"""
from __future__ import annotations

import json
import math
import os
import re
import time

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit

CONTRACT = "connector-contract-v1"
SIDEEFFECT_CLASSES = ("read", "draft", "external_mutation",
                       "financial", "regulated")
MIN_PERMISSION = {"read": 1, "draft": 1, "external_mutation": 2,
                  "financial": 3, "regulated": 3}
APPROVAL_MODES = ("none", "scoped_grant", "per_action")
APPROVAL_RANK = {"none": 0, "scoped_grant": 1, "per_action": 2}
APPROVAL_MINIMUM = {"read": "none", "draft": "scoped_grant",
                    "external_mutation": "per_action",
                    "financial": "per_action", "regulated": "per_action"}
COST_TYPES = ("per_call", "monthly_cap", "free")
STATES = ("registered", "contract_valid", "sandbox_passed",
          "credentialed", "listed", "suspended", "rejected", "retired")
TRANSITIONS = {
    "registered": ("contract_valid", "rejected"),
    "contract_valid": ("sandbox_passed", "rejected"),
    "sandbox_passed": ("credentialed", "rejected"),
    "credentialed": ("listed", "suspended", "rejected"),
    "listed": ("suspended", "retired"),
    "suspended": ("credentialed", "retired"),
    "rejected": (),
    "retired": (),
}
INVOCABLE = ("listed",)

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_CAP_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
_TOOL_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_CRED_RE = re.compile(r"^(env|vault|file|operator):[A-Za-z0-9_./-]+$")


def _finite_nonneg(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v) and v >= 0)


def validate_connector(spec) -> dict:
    """Validate a connector-contract-v1 declaration. Returns
    {"valid": bool, "errors": [...]} — never raises on bad input,
    matching validate_outcome_package's contract."""
    if not isinstance(spec, dict):
        return {"valid": False, "errors": ["spec_not_a_mapping"]}
    errors = []
    if spec.get("contract") != CONTRACT:
        errors.append("contract_mismatch")
    cid = spec.get("connector_id")
    if not isinstance(cid, str) or not _ID_RE.fullmatch(cid):
        errors.append("invalid_connector_id")
    ver = spec.get("version")
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        errors.append("invalid_version")
    owner = spec.get("owner")
    if not isinstance(owner, str) or not owner.strip():
        errors.append("missing_or_empty:owner")
    caps = spec.get("capabilities")
    if not isinstance(caps, list) or not caps or not all(
            isinstance(c, str) and _CAP_RE.fullmatch(c) for c in caps):
        errors.append("invalid_capabilities")
    se = spec.get("side_effect_class")
    se_ok = se in SIDEEFFECT_CLASSES
    if not se_ok:
        errors.append("invalid_side_effect_class")
    ceil = spec.get("autonomy_ceiling")
    if not isinstance(ceil, int) or isinstance(ceil, bool) \
            or not 0 <= ceil <= 3:
        errors.append("invalid_autonomy_ceiling")
    elif se_ok and ceil < MIN_PERMISSION[se]:
        errors.append("ceiling_below_class_floor")
    ds = spec.get("data_scope")
    if not isinstance(ds, list) or not all(
            isinstance(d, str) and d.strip() for d in ds):
        errors.append("invalid_data_scope")
    cm = spec.get("cost_model")
    if not isinstance(cm, dict) or cm.get("type") not in COST_TYPES:
        errors.append("invalid_cost_model")
    else:
        if cm["type"] == "per_call" and not _finite_nonneg(
                cm.get("per_call")):
            errors.append("invalid_cost_model:per_call")
        mc = cm.get("monthly_cap")
        if mc is not None and not _finite_nonneg(mc):
            errors.append("invalid_cost_model:monthly_cap")
    appr = spec.get("approval")
    if appr not in APPROVAL_MODES:
        errors.append("invalid_approval")
    elif se_ok and APPROVAL_RANK[appr] < APPROVAL_RANK[
            APPROVAL_MINIMUM[se]]:
        errors.append("approval_below_class_minimum")
    dr = spec.get("dry_run")
    if not isinstance(dr, bool):
        errors.append("invalid_dry_run")
    elif dr is not True and se_ok and se != "read":
        errors.append("dry_run_required")
    creds = spec.get("credentials")
    if not isinstance(creds, list) or not all(
            isinstance(c, str) and _CRED_RE.fullmatch(c) for c in creds):
        errors.append("invalid_credentials")
    tools = spec.get("tools")
    if not isinstance(tools, list) or not tools or not all(
            isinstance(t, str) and _TOOL_RE.fullmatch(t) for t in tools):
        errors.append("invalid_tools")
    if spec.get("receipts_required") is not True:
        errors.append("receipts_required_must_be_true")
    return {"valid": not errors, "errors": sorted(errors)}


class ConnectorRegistry:
    """Versioned catalog of connector declarations.

    path=None keeps the catalog in memory; path=<file> persists it as
    a JSON document that is re-validated on every load — an invalid
    entry fails closed to 'rejected', never silently to 'listed'.
    """

    def __init__(self, path: str | None = None, op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.op = op
        self._catalog: dict[str, dict[int, dict]] = {}
        self.load_report: list[dict] = []

    # ---------- addressing ----------

    @staticmethod
    def _check_addressable(spec):
        cid, ver = spec.get("connector_id"), spec.get("version")
        if not isinstance(cid, str) or not _ID_RE.fullmatch(cid):
            raise ValueError("connector_id must be a slug")
        if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
            raise ValueError("version must be an int >= 1")
        return cid, ver

    def _entry(self, connector_id: str, version: int | None) -> dict:
        vers = self._catalog.get(connector_id)
        if not vers:
            raise KeyError(f"unknown connector {connector_id!r}")
        v = max(vers) if version is None else version
        if v not in vers:
            raise KeyError(f"connector {connector_id!r} has no v{v}")
        return vers[v]

    def get(self, connector_id: str,
            version: int | None = None) -> dict | None:
        try:
            e = self._entry(connector_id, version)
        except KeyError:
            return None
        return {**e["spec"], "state": e["state"],
                "history": list(e["history"]),
                "credentialed_at": e.get("credentialed_at")}

    def list(self, state: str | None = None) -> list[dict]:
        out = []
        for cid in sorted(self._catalog):
            for v in sorted(self._catalog[cid]):
                e = self.get(cid, v)
                if state is None or e["state"] == state:
                    out.append(e)
        return out

    # ---------- registration & lifecycle ----------

    def register(self, spec: dict, *, by: str = "operator") -> dict:
        """Store a declaration verbatim at state 'registered'. Full
        contract validation happens at the contract_valid transition —
        an invalid spec is visible in the catalog, not silently kept
        out of it."""
        if by != "operator":
            raise PermissionError("only the operator can register")
        cid, ver = self._check_addressable(spec)
        vers = self._catalog.setdefault(cid, {})
        if ver in vers:
            raise ValueError(
                f"{cid} v{ver} already registered — versions are "
                "immutable; register a new version instead")
        if vers and ver <= max(vers):
            raise ValueError(
                f"{cid} v{ver} is not newer than v{max(vers)} — "
                "versions must increase")
        rec = {"spec": dict(spec), "state": "registered",
               "history": [{"ts": time.time(), "by": by, "from": None,
                            "to": "registered", "note": ""}],
               "credentialed_at": None}
        vers[ver] = rec
        self._persist()
        emit(self.op, "connector_registered", "connector",
             f"{cid}@v{ver}", by, connector_id=cid, version=ver)
        return self.get(cid, ver)

    def transition(self, connector_id: str, to_state: str,
                   version: int | None = None, *, by: str = "operator",
                   note: str = "", credential_ref: str | None = None
                   ) -> dict:
        """Move one version along the lifecycle. contract_valid runs
        validate_connector; credentialed requires declared credentials.
        Only 'listed' is invocable — see preflight."""
        if by != "operator":
            raise PermissionError("only the operator can transition")
        if to_state not in STATES:
            raise ValueError(f"unknown state {to_state!r}")
        e = self._entry(connector_id, version)
        cur = e["state"]
        if to_state not in TRANSITIONS[cur]:
            raise ValueError(
                f"illegal transition {cur} -> {to_state} for "
                f"{connector_id}")
        if to_state == "contract_valid":
            res = validate_connector(e["spec"])
            if not res["valid"]:
                raise ValueError(
                    f"contract invalid: {', '.join(res['errors'])}")
        if to_state == "credentialed" and \
                not e["spec"].get("credentials"):
            raise ValueError(
                "credentialed requires declared credential references")
        e["state"] = to_state
        if to_state == "credentialed":
            e["credentialed_at"] = time.time()
        e["history"].append({"ts": time.time(), "by": by, "from": cur,
                             "to": to_state,
                             "note": credential_ref or note})
        self._persist()
        emit(self.op, "connector_transition", "connector",
             f"{connector_id}@v{e['spec']['version']}", by,
             frm=cur, to=to_state,
             note=credential_ref or note)
        return self.get(connector_id,
                        e["spec"]["version"])

    # ---------- invocation gate (declaration layer only) ----------

    def preflight(self, connector_id: str, venture_id: int, op,
                  version: int | None = None,
                  tool: str | None = None) -> dict:
        """What a call through this connector would need. Checks the
        catalog state and the kernel permission floor per tool; the
        kernel re-checks everything again inside execute_tool."""
        e = self.get(connector_id, version)
        if e is None:
            return {"connector": connector_id, "invocable": False,
                    "allowed": False, "reasons": ["unknown_connector"],
                    "per_tool": {}}
        spec = e
        tools = [tool] if tool else list(spec["tools"])
        floor = MIN_PERMISSION[spec["side_effect_class"]]
        per_tool = {}
        reasons = []
        if e["state"] not in INVOCABLE:
            reasons.append("not_listed")
        if tool and tool not in spec["tools"]:
            reasons.append("tool_not_declared")
        if spec["autonomy_ceiling"] < floor:
            reasons.append("ceiling_below_floor")
        for t in tools:
            granted = op.check(venture_id, f"tool:{t}", floor)
            per_tool[t] = {"required_level": floor, "granted": granted}
            if e["state"] in INVOCABLE and not granted:
                reasons.append(f"permission_missing:tool:{t}")
        allowed = e["state"] in INVOCABLE and not reasons
        return {"connector": f"{connector_id}@v{spec['version']}",
                "state": e["state"], "invocable":
                e["state"] in INVOCABLE, "allowed": allowed,
                "reasons": reasons, "per_tool": per_tool}

    # ---------- reputation: derived, never stored ----------

    def reputation(self, op, connector_id: str,
                   version: int | None = None,
                   min_receipts: int = 5) -> dict:
        """Recompute from kernel tool_receipts for this connector's
        declared tools. No stored score, no self-report, no popularity
        input — a counter of what actually happened."""
        e = self.get(connector_id, version)
        if e is None:
            return {"connector": connector_id, "status":
                    "unknown_connector", "n": 0, "by_status": {}}
        tools = e["tools"]
        marks = ",".join("?" * len(tools))
        rows = op.db.execute(
            f"SELECT status, actual_cost FROM tool_receipts "
            f"WHERE tool IN ({marks})", tools).fetchall()
        by_status: dict[str, int] = {}
        cost = 0.0
        for r in rows:
            by_status[r["status"]] = by_status.get(r["status"], 0) + 1
            if r["actual_cost"] is not None:
                cost += r["actual_cost"]
        n = len(rows)
        done = by_status.get("completed", 0)
        integrity = {s: c for s, c in by_status.items()
                     if s.startswith("completed_after")}
        return {"connector": f"{connector_id}@v{e['version']}",
                "status": "measured" if n >= min_receipts
                else "insufficient_data",
                "n": n, "min_receipts": min_receipts,
                "by_status": by_status,
                "success_rate": (done / n) if n else None,
                "cost_total": cost,
                "integrity_flags": integrity,
                "derived_from": "tool_receipts"}

    # ---------- persistence ----------

    def _check_fresh(self):
        if file_snapshot(self.path) != self._snap:
            raise RuntimeError(
                f"{type(self).__name__} changed on disk since"
                " load — reload before writing")

    def _persist(self):
        if not self.path:
            return
        with file_lock(self.path):
            self._check_fresh()
            doc = {"contract": CONTRACT, "catalog": {
                cid: {"versions": {str(v): rec for v, rec in vers.items()}}
                for cid, vers in self._catalog.items()}}
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(doc, f, sort_keys=True, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            fsync_dir(os.path.dirname(self.path))
            self._snap = file_snapshot(self.path)

    def save(self):
        if not self.path:
            raise ValueError("registry has no catalog path")
        self._persist()

    @classmethod
    def load(cls, path: str, op=None) -> "ConnectorRegistry":
        reg = cls(path, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        reg._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"catalog contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        for cid, blob in (doc.get("catalog") or {}).items():
            for vs, rec in (blob.get("versions") or {}).items():
                try:
                    ver = int(vs)
                except (TypeError, ValueError):
                    reg.load_report.append(
                        {"connector": cid, "version": vs,
                         "action": "skipped_bad_version_key"})
                    continue
                spec = rec.get("spec") or {}
                state = rec.get("state", "registered")
                history = list(rec.get("history") or [])
                entry = {"spec": spec,
                         "state": state if state in STATES
                         else "registered",
                         "history": history,
                         "credentialed_at":
                         rec.get("credentialed_at")}
                res = validate_connector(spec)
                if not res["valid"]:
                    entry["state"] = "rejected"
                    entry["history"].append({
                        "ts": time.time(), "by": "catalog-load",
                        "from": state, "to": "rejected",
                        "note": "contract re-validation failed on "
                                f"load: {', '.join(res['errors'])}"})
                    reg.load_report.append({
                        "connector": cid, "version": ver,
                        "action": "forced_rejected",
                        "errors": res["errors"]})
                reg._catalog.setdefault(cid, {})[ver] = entry
        return reg
