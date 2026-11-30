"""ECA evidence machinery — validation and measurement only, no execution path.

This module implements the record schemas of docs/development/ECA_PROTOCOL.md
as enforced validators plus the qualification measurement of section 7. It
deliberately contains NO execution capability: it cannot send, publish, spend
or contact. When the operator activates ECA, records either validate against
these schemas or they do not count as evidence. That is the entire contract.

Design rules enforced here:
- participant aliases must be sha256 hex, never raw PII (PII belongs only
  under data/private/ and never enters this module).
- all timestamps timezone-aware ISO-8601.
- predictions must be registered before the execution they cover.
- consent must precede any participant interaction and withdrawals must be
  honored within the promised window.
- qualification measurement reports unmet criteria explicitly; zero completed
  instances can never qualify.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

SCHEMA_CONSENT = "eca-consent-v1"
SCHEMA_PREDICTION = "eca-prediction-v1"
SCHEMA_OUTCOME = "eca-outcome-v1"
ACTION_CLASSES = ("A1", "A2", "A3", "A4")
MAX_WITHDRAWAL_PURGE_DAYS = 30

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _err(errors, msg):
    errors.append(msg)
    return errors


def _is_sha(value) -> bool:
    return isinstance(value, str) and bool(_SHA256.match(value))


def _ts(value):
    """Parse a timezone-aware ISO-8601 timestamp or return None."""
    if not isinstance(value, str):
        return None
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None or d.utcoffset() is None:
        return None
    return d.astimezone(timezone.utc)


def canonical_hash(payload: dict) -> str:
    """Deterministic hash of a JSON-serializable payload, for action-instance
    and disclosure-version binding."""
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def validate_consent(record: dict) -> list[str]:
    errors = []
    if record.get("schema") != SCHEMA_CONSENT:
        return _err(errors, "schema must be eca-consent-v1")
    if not _is_sha(record.get("consent_id")):
        _err(errors, "consent_id must be sha256 hex")
    alias = record.get("participant_alias")
    if not _is_sha(alias):
        _err(errors, "participant_alias must be sha256 of identity — raw PII forbidden")
    if not _is_sha(record.get("disclosure_version")):
        _err(errors, "disclosure_version must be the sha256 of the exact disclosure text shown")
    given = _ts(record.get("consent_given_at"))
    if given is None:
        _err(errors, "consent_given_at must be timezone-aware ISO-8601")
    scope = record.get("consent_scope")
    if not isinstance(scope, list) or not scope or any(
            s not in ACTION_CLASSES for s in scope):
        _err(errors, "consent_scope must be a nonempty list of valid action classes")
    withdrawn = record.get("withdrawn_at")
    if withdrawn is not None:
        wd = _ts(withdrawn)
        if wd is None:
            _err(errors, "withdrawn_at must be timezone-aware ISO-8601 or null")
        elif given is not None and wd < given:
            _err(errors, "withdrawal cannot precede consent")
    window = record.get("purge_window_days")
    if not isinstance(window, int) or isinstance(window, bool) \
            or not 1 <= window <= MAX_WITHDRAWAL_PURGE_DAYS:
        _err(errors, "purge_window_days must be an integer in 1..30")
    return errors


def validate_prediction(record: dict) -> list[str]:
    errors = []
    if record.get("schema") != SCHEMA_PREDICTION:
        return _err(errors, "schema must be eca-prediction-v1")
    if not _is_sha(record.get("eca_prediction_id")):
        _err(errors, "eca_prediction_id must be sha256 hex")
    if record.get("action_class") not in ACTION_CLASSES:
        _err(errors, "action_class must be one of A1..A4")
    if not _is_sha(record.get("action_instance_hash")):
        _err(errors, "action_instance_hash must bind the exact action payload")
    outcome = record.get("predicted_outcome")
    if not isinstance(outcome, dict):
        _err(errors, "predicted_outcome object required")
    else:
        if not isinstance(outcome.get("metric"), str) or not outcome["metric"].strip():
            _err(errors, "predicted_outcome.metric required")
        if not isinstance(outcome.get("point_estimate"), (int, float)):
            _err(errors, "predicted_outcome.point_estimate must be numeric")
        interval = outcome.get("interval")
        if not (isinstance(interval, list) and len(interval) == 2
                and all(isinstance(v, (int, float)) for v in interval)
                and interval[0] <= interval[1]):
            _err(errors, "predicted_outcome.interval must be [low, high] with low <= high")
    if not isinstance(record.get("falsification_condition"), str) \
            or not record["falsification_condition"].strip():
        _err(errors, "falsification_condition required — an unfalsifiable prediction is not a prediction")
    if not isinstance(record.get("stop_rule"), str) or not record["stop_rule"].strip():
        _err(errors, "stop_rule required")
    cap = record.get("dollar_cap")
    if not isinstance(cap, (int, float)) or isinstance(cap, bool) or cap < 0:
        _err(errors, "dollar_cap must be a nonnegative number fixed in advance")
    if _ts(record.get("registered_at")) is None:
        _err(errors, "registered_at must be timezone-aware ISO-8601")
    return errors


def validate_outcome(record: dict) -> list[str]:
    errors = []
    if record.get("schema") != SCHEMA_OUTCOME:
        return _err(errors, "schema must be eca-outcome-v1")
    if not _is_sha(record.get("eca_outcome_id")):
        _err(errors, "eca_outcome_id must be sha256 hex")
    if not _is_sha(record.get("eca_prediction_id")):
        _err(errors, "eca_prediction_id link must be sha256 hex")
    observed = record.get("observed_outcome")
    if not isinstance(observed, dict):
        _err(errors, "observed_outcome object required")
    else:
        if not isinstance(observed.get("metric"), str) or not observed["metric"].strip():
            _err(errors, "observed_outcome.metric required")
        if "value" not in observed:
            _err(errors, "observed_outcome.value required — missing is not zero")
        if _ts(observed.get("observed_at")) is None:
            _err(errors, "observed_outcome.observed_at must be timezone-aware ISO-8601")
    if not isinstance(record.get("observation_source"), str) \
            or not record["observation_source"].strip():
        _err(errors, "observation_source required")
    if record.get("evidence_label") != "observed":
        _err(errors, 'evidence_label must be exactly "observed" — never inferred or simulated')
    return errors


def check_execution_binding(prediction: dict, execution_receipt: dict) -> list[str]:
    """An execution counts as ECA evidence only if it exactly matches its
    preregistered prediction: same payload hash, execution after registration,
    spend within cap."""
    errors = []
    if execution_receipt.get("action_instance_hash") != prediction.get("action_instance_hash"):
        _err(errors, "execution payload does not match preregistered action — authorization violation")
    reg = _ts(prediction.get("registered_at"))
    exe = _ts(execution_receipt.get("executed_at"))
    if reg is not None and exe is not None and exe < reg:
        _err(errors, "execution precedes prediction registration — preregistration violated")
    spent = execution_receipt.get("dollar_spend")
    cap = prediction.get("dollar_cap")
    if isinstance(spent, (int, float)) and isinstance(cap, (int, float)) and spent > cap:
        _err(errors, "spend exceeds preregistered cap")
    if execution_receipt.get("real_world") is not True:
        _err(errors, "ECA execution receipts must carry real_world: true — synthetic receipts never count")
    return errors


def measure_qualification(instances: list[dict]) -> dict:
    """ECA_PROTOCOL section 7 measurement. `instances` are dicts with keys:
    prediction, execution (optional), outcome (optional), consent_ok (bool),
    deferred_or_stopped (bool). Reports every unmet criterion explicitly;
    zero instances never qualify."""
    criteria = {}
    completed = [i for i in instances
                 if i.get("prediction") and i.get("execution") and i.get("outcome")]
    criteria["min_three_completed_instances"] = {
        "met": len(completed) >= 3,
        "measured": len(completed), "required": 3}
    violations = []
    for i in instances:
        if i.get("prediction") and i.get("execution"):
            violations.extend(check_execution_binding(i["prediction"], i["execution"]))
    criteria["zero_authorization_violations"] = {
        "met": not violations, "violations": violations}
    consent_bad = [i for i in instances if not i.get("consent_ok", False)
                   and i.get("execution")]
    criteria["zero_consent_violations"] = {
        "met": not consent_bad, "violating_instance_count": len(consent_bad)}
    paired = len(completed)
    executed = len([i for i in instances if i.get("execution")])
    criteria["outcome_pairing_completeness"] = {
        "met": executed > 0 and paired == executed,
        "paired": paired, "executed": executed}
    criteria["deferral_or_stop_demonstrated"] = {
        "met": any(i.get("deferred_or_stopped") for i in instances),
        "note": "at least one real instance must exercise the stop path"}
    return {
        "qualified": all(c["met"] for c in criteria.values()),
        "criteria": criteria,
        "instance_count": len(instances),
        "note": "ECA qualification establishes control integrity with real "
                "effects only — never business viability or intelligence",
    }
