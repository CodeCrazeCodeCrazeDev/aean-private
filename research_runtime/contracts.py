"""Strict task contracts for deterministic research jobs."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
from typing import Any

_ALLOWED_PROJECTS = {"aean", "agfii"}
_ALLOWED_KINDS = {"static_check", "unit_test", "smoke_test", "benchmark", "research_note"}
_KEY_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}$")


@dataclass(frozen=True)
class Task:
    project: str
    kind: str
    idempotency_key: str
    payload: dict[str, Any]
    max_attempts: int = 3

    def validate(self) -> None:
        if self.project not in _ALLOWED_PROJECTS:
            raise ValueError("project is not allowlisted")
        if self.kind not in _ALLOWED_KINDS:
            raise ValueError("task kind is not allowlisted")
        if not _KEY_RE.fullmatch(self.idempotency_key):
            raise ValueError("invalid idempotency_key")
        if not isinstance(self.payload, dict):
            raise ValueError("payload must be an object")
        if not 1 <= self.max_attempts <= 5:
            raise ValueError("max_attempts must be between 1 and 5")
        encoded = json.dumps(self.payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        if len(encoded.encode("utf-8")) > 16_384:
            raise ValueError("payload exceeds 16 KiB")

    def canonical_json(self) -> str:
        self.validate()
        return json.dumps(
            {"project": self.project, "kind": self.kind, "idempotency_key": self.idempotency_key,
             "payload": self.payload, "max_attempts": self.max_attempts},
            sort_keys=True, separators=(",", ":"), allow_nan=False,
        )

    def input_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()
