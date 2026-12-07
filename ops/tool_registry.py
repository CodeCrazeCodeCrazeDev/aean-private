"""Trusted in-process tool registry for UCR-1.

The kernel correctly treats every tool side effect as privileged, but its
low-level execute_tool API accepts whichever callable the caller supplies.
This registry is the integration boundary that binds a permitted tool name to
the exact callable registered by trusted operator code. Agents name tools;
they do not supply implementations.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass


@dataclass
class ToolBinding:
    name: str
    fn: object
    irreversible: bool = False
    requires_idempotency: bool = False
    requires_evidence_binding: bool = False
    max_cost: float | None = None


class TrustedToolRegistry:
    """Process-local binding of tool identity to implementation.

    This is not a secrets or remote-attestation mechanism. It closes the
    specific audit hole where an advisory caller can swap the callable while
    keeping an authorized tool name. Registration itself is trusted operator
    code and remains outside model control.
    """

    def __init__(self, op):
        self.op = op
        self._bindings: dict[str, ToolBinding] = {}

    def register(self, name: str, fn, *, irreversible: bool = False,
                 requires_idempotency: bool = False,
                 requires_evidence_binding: bool = False,
                 max_cost: float | None = None) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("tool name must be nonempty text")
        if not callable(fn):
            raise ValueError("tool implementation must be callable")
        if max_cost is not None and (
                isinstance(max_cost, bool)
                or not isinstance(max_cost, (int, float))
                or not math.isfinite(max_cost) or max_cost < 0):
            raise ValueError("max_cost must be finite and nonnegative")
        if irreversible:
            requires_idempotency = True
        self._bindings[name] = ToolBinding(
            name=name, fn=fn, irreversible=bool(irreversible),
            requires_idempotency=bool(requires_idempotency),
            requires_evidence_binding=bool(requires_evidence_binding),
            max_cost=max_cost)

    def binding(self, name: str) -> ToolBinding:
        try:
            return self._bindings[name]
        except KeyError as exc:
            raise PermissionError(f"unregistered tool: {name}") from exc

    def execute(self, task_id: int, venture_id: int, agent_id: str,
                tool_name: str, args: dict, *, est_cost: float = 0.0,
                idempotency_key: str | None = None, fn=None) -> dict:
        self.op.require_tenant_access(
            venture_id, agent_id, f"tool:{tool_name}", 1)
        binding = self.binding(tool_name)
        if fn is not None and fn is not binding.fn:
            raise PermissionError(
                "callable does not match the trusted tool registration")
        if binding.irreversible and not idempotency_key:
            raise ValueError(
                f"irreversible tool {tool_name} requires an idempotency key")
        if binding.requires_idempotency and not idempotency_key:
            raise ValueError(
                f"tool {tool_name} requires an idempotency key")
        if binding.max_cost is not None and est_cost > binding.max_cost:
            raise ValueError(
                f"estimated cost exceeds registered maximum {binding.max_cost}")
        if binding.requires_evidence_binding:
            row = self.op.db.execute(
                "SELECT payload FROM tasks WHERE id=? AND venture_id=?",
                (task_id, venture_id)).fetchone()
            if row is None:
                raise ValueError("unknown task for this venture")
            payload = json.loads(row["payload"] or "{}")
            if "evidence_binding" not in payload:
                raise PermissionError(
                    f"tool {tool_name} requires a frozen evidence binding")
        return self.op.execute_tool(
            task_id, venture_id, agent_id, tool_name, args, binding.fn,
            est_cost=est_cost, idempotency_key=idempotency_key)
