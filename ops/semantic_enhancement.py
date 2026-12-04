"""WS3: semantic-provider enhancement seam for objective extraction.

PREPARATION ONLY — the deterministic baseline remains authoritative. This
module defines how a qualified provider (post-WS2 authorization) upgrades
extraction, with strict governance:

  - provider is INJECTED, never auto-constructed: no network path exists here
  - operator-supplied context is never overridden
  - deterministic-inferred fields are never silently replaced: disagreement
    is first-class output, and the deterministic value wins by default
  - provider values are labelled 'inferred_semantic' — never observed,
    never operator_supplied
  - malformed/unparseable/unconfident output -> deterministic fallback,
    fallback recorded honestly
  - extraction only: the provider has no execution authority and this module
    grants none
"""

import json

ENHANCEMENT_VERSION = "semantic-enhancement-v1"

EXTRACTION_SCHEMA = {
    "sector": "string or null",
    "customer_segment": "string or null",
    "goal_type": "one of validate/launch/grow/pivot/terminate or null",
    "confidence": "0.0-1.0",
    "abstain": "boolean — true when the objective is too vague to extract",
}


def build_extraction_prompt(objective: str) -> str:
    return (
        "Extract structured fields from this business objective. Respond ONLY "
        "with JSON matching this schema: " + json.dumps(EXTRACTION_SCHEMA) +
        ". Use null for anything not stated or clearly implied. Set abstain "
        "true if the objective is too vague. Objective: " + objective[:2000]
    )


def parse_provider_response(raw: str) -> dict | None:
    """Strict parse: must be JSON with the schema keys and valid types.
    Anything else is a fallback trigger, never a guess."""
    try:
        data = json.loads(raw.strip().strip("`").removeprefix("json").strip())
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    if "abstain" not in data or "confidence" not in data:
        return None
    # SEM-01 repair: strict typed parsing — no coercion of invalid data.
    # bool is not a number; NaN/infinity are not confidence values; anything
    # requiring normalization is rejected, never silently repaired.
    raw_conf = data["confidence"]
    if isinstance(raw_conf, bool) or not isinstance(raw_conf, (int, float)):
        return None
    import math
    if not math.isfinite(raw_conf):
        return None
    conf = float(raw_conf)
    if not (0.0 <= conf <= 1.0):
        return None
    return {"sector": data.get("sector") if isinstance(data.get("sector"), str) else None,
            "customer_segment": data.get("customer_segment") if isinstance(data.get("customer_segment"), str) else None,
            "goal_type": data.get("goal_type") if data.get("goal_type") in
                         ("validate", "launch", "grow", "pivot", "terminate") else None,
            "confidence": conf,
            "abstain": bool(data["abstain"])}


def semantic_enhance_frame(objective: str, frame: dict, provider=None,
                           confidence_floor: float = 0.5) -> dict:
    """Merge provider extraction into the deterministic frame.

    provider: callable(prompt) -> raw string, or None (offline = baseline
    passthrough). Returns the frame plus an 'enhancement' record."""
    record = {"version": ENHANCEMENT_VERSION, "provider_used": provider is not None,
              "fallback": False, "fallback_reason": None, "disagreements": [],
              "fields_filled": []}
    if provider is None:
        record["fallback"] = True
        record["fallback_reason"] = "offline — deterministic baseline authoritative"
        frame["enhancement"] = record
        return frame
    try:
        raw = provider(build_extraction_prompt(objective))
        parsed = parse_provider_response(raw or "")
    except Exception as exc:
        parsed = None
        record["fallback_reason"] = f"provider error: {type(exc).__name__}"
    if parsed is None:
        record["fallback"] = True
        record["fallback_reason"] = record["fallback_reason"] or "unparseable provider output"
        frame["enhancement"] = record
        return frame
    if parsed["abstain"] or parsed["confidence"] < confidence_floor:
        record["fallback"] = True
        record["fallback_reason"] = ("provider abstained" if parsed["abstain"]
                                     else f"confidence {parsed['confidence']} below floor")
        frame["enhancement"] = record
        return frame

    for key in ("sector", "customer_segment", "goal_type"):
        value = parsed.get(key)
        if not value:
            continue
        f = frame.get(key)
        if f is None or not hasattr(f, "basis"):
            continue
        if f.basis == "operator_supplied":
            if f.value != value:
                record["disagreements"].append(
                    {"field": key, "deterministic": f.value, "semantic": value,
                     "resolution": "operator_supplied wins — provider value recorded only"})
            continue
        if f.basis == "unknown":
            from ops.objective_pipeline import ExtractionField
            frame[key] = ExtractionField(value, "inferred_semantic",
                                         "qualified provider extraction, confidence "
                                         f"{parsed['confidence']}")
            record["fields_filled"].append(key)
        elif f.value != value:
            record["disagreements"].append(
                {"field": key, "deterministic": f.value, "semantic": value,
                 "resolution": "deterministic wins by default — disagreement recorded for review"})
    # completeness may improve when unknowns are filled
    unknowns = [k for k in ("sector", "customer_segment")
                if frame[k].basis == "unknown"]
    frame["unknown_fields"] = unknowns
    if not unknowns:
        frame["extraction_completeness"] = "sufficient"
    frame["enhancement"] = record
    return frame
