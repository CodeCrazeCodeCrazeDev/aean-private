"""Versioned immutable effect envelope — the exact-effect authorization boundary.

REL-03 closure: durable operator approval must authorize the EXACT effect —
tool identity, normalized arguments, metric, budget, candidate, challenge
outcome, run/proposal/venture identity and idempotency identity — not merely
a proposal reference. The envelope is constructed BEFORE operator approval,
its canonical digest is embedded in the hash-chained approval record, the
kernel task payload, the execution receipt lineage and the outcome record.
Immediately before registry invocation the digest is recomputed from the
actual invocation inputs and verified against the durable approval. Any
mismatch — or a legacy approval without a binding — fails closed with zero
registry invocations.
"""
import hashlib
import json
import math

EFFECT_ENVELOPE_VERSION = 1

_REQUIRED_TEXT = ("venture_id", "run_id", "proposal_id", "candidate_sha256",
                  "candidate_kind", "execution_mode", "tool", "metric",
                  "idempotency_key")


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def canonical_envelope_sha256(envelope: dict) -> str:
    return hashlib.sha256(_canon(envelope).encode("utf-8")).hexdigest()


def normalize_tool_arguments(args: dict) -> dict:
    """Canonical normalization of invocation arguments — fail closed on
    non-JSON types, non-finite numbers, or non-string keys."""
    if not isinstance(args, dict):
        raise ValueError("tool arguments must be an object")
    out = {}
    for key in sorted(args):
        if not isinstance(key, str) or not key:
            raise ValueError("tool argument keys must be nonempty text")
        out[key] = _norm_value(args[key])
    return out


def _norm_value(value):
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValueError("tool argument values must be finite")
        return value
    if isinstance(value, dict):
        return {k: _norm_value(value[k]) for k in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_norm_value(v) for v in value]
    raise ValueError(f"tool argument type {type(value).__name__} is not "
                     "normalizable")


def challenge_outcome_binding(challenge: dict) -> dict:
    """The candidate-specific challenge outcome, bound as semantic fields —
    deterministic across replay, unlike wall-clock or object identity."""
    return {
        "proceed": bool(challenge.get("proceed")),
        "survives": bool((challenge.get("selected_adversarial") or {})
                         .get("survives")),
        "selection_kind": challenge.get("selection_kind"),
        "candidate_sha256": challenge.get("candidate_sha256"),
        "blocked_reason": challenge.get("blocked_reason"),
    }


def build_effect_envelope(*, venture_id, kernel_venture_id, run_id,
                          proposal_id, candidate_sha256, candidate_kind,
                          challenge, execution_mode, tool, tool_arguments,
                          metric, cost_cap, approved_budget,
                          idempotency_key) -> dict:
    """Construct the versioned immutable effect envelope. Every field is
    validated; the canonical digest covers the complete object."""
    if (not isinstance(kernel_venture_id, int)
            or isinstance(kernel_venture_id, bool) or kernel_venture_id <= 0):
        raise ValueError("kernel venture identity must be a positive integer")
    for budget, name in ((cost_cap, "cost_cap"),
                         (approved_budget, "approved_budget")):
        if (isinstance(budget, bool)
                or not isinstance(budget, (int, float))
                or not math.isfinite(budget) or budget < 0):
            raise ValueError(f"{name} must be a finite nonnegative number")
    if approved_budget > cost_cap:
        raise ValueError("approved budget cannot exceed the cost cap")
    envelope = {
        "effect_envelope_version": EFFECT_ENVELOPE_VERSION,
        "venture_id": venture_id,
        "kernel_venture_id": kernel_venture_id,
        "run_id": run_id,
        "proposal_id": proposal_id,
        "candidate_sha256": candidate_sha256,
        "candidate_kind": candidate_kind,
        "challenge": challenge_outcome_binding(challenge),
        "execution_mode": execution_mode,
        "tool": tool,
        "tool_arguments": normalize_tool_arguments(tool_arguments),
        "metric": metric,
        "cost_cap": float(cost_cap),
        "approved_budget": float(approved_budget),
        "idempotency_key": idempotency_key,
    }
    for field in _REQUIRED_TEXT:
        value = envelope[field]
        if not isinstance(value, str) or not value:
            raise ValueError(f"effect envelope field {field} must be "
                             "nonempty text")
    if not isinstance(envelope["challenge"]["candidate_sha256"], str) or \
            not envelope["challenge"]["candidate_sha256"]:
        raise ValueError("challenge outcome must bind the challenged candidate")
    return envelope
