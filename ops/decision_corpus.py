"""Streaming validation for real decision-outcome evidence corpora.

The v2 pipeline is intentionally conservative. It separates accepted rows,
rejected rows and pending-review rows; randomized assignments are evidence but
not venture-operator decisions; missing timestamps, alternatives, motivations
or causal relations are never filled in. Validation is row-level plus explicit
split checks. It does not decide licensing, ethics or scientific eligibility.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import ledger_read

CORPUS_V2_SCHEMA = "real-world-decision-corpus-v2"
VALIDATION_SCHEMA = "real-world-decision-corpus-validation-v2"
LEDGER_SCHEMA = "real-world-decision-qualification-ledger-v1"
ALLOWED_BASES = {"observed", "reported_by_source"}
BANNED_BASES = {"inferred", "simulated", "counterfactual", "proxy", "missing", "synthetic"}
ALLOWED_PRIVACY = {"deidentified", "public_nonpersonal", "aggregate"}
MAX_LEDGER_EXAMPLES = 200

REQUIRED_TOP_LEVEL = [
    "record_id", "source_id", "source_version", "source_row_id", "venture_id",
    "decision_id", "decision_actor", "assignment_type", "missing_data",
    "evidence_provenance", "license", "privacy_status", "independent_review_status",
]


def parse_time(value):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        if "T" not in text and len(text) >= 10:
            return datetime.fromisoformat(text[:10]).replace(tzinfo=timezone.utc)
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def time_text(dt: datetime | None) -> str | None:
    return None if dt is None else dt.isoformat()


def stable_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pseudonym(source_id: str, namespace: str, value) -> str:
    return sha256_text(f"{source_id}|{namespace}|{value}")[:20]


def _present(value) -> bool:
    return value not in (None, "", [], {})


def normalize_record(raw: dict, *, source_id: str | None = None,
                     source_version: str | None = None) -> dict:
    """Copy explicitly supplied evidence into the v2 shape without inference."""
    if not isinstance(raw, dict):
        return {"_malformed": True}
    src = raw.get("source_id") or source_id
    row = dict(raw)
    if src and not row.get("source_id"):
        row["source_id"] = src
    if source_version and not row.get("source_version"):
        row["source_version"] = source_version
    if row.get("venture_id") is None and _present(row.get("venture_identity_raw")) and src:
        row["venture_id"] = pseudonym(str(src), "venture", row.get("venture_identity_raw"))
    if row.get("decision_id") is None and _present(row.get("source_row_id")) and src:
        row["decision_id"] = pseudonym(str(src), "decision", row.get("source_row_id"))
    if row.get("record_id") is None and _present(row.get("source_row_id")) and src:
        row["record_id"] = pseudonym(str(src), "record", row.get("source_row_id"))
    if "action" not in row and any(k in row for k in (
            "action_description", "action_type", "action_parameters",
            "action_basis", "available_alternatives", "decision_constraints")):
        row["action"] = {
            "description": row.get("action_description"),
            "type": row.get("action_type"),
            "parameters": row.get("action_parameters"),
            "alternatives": row.get("available_alternatives"),
            "constraints": row.get("decision_constraints"),
            "basis": row.get("action_basis") or row.get("decision_basis"),
        }
    if "outcome" not in row and any(k in row for k in (
            "outcome_description", "outcome_metrics", "outcome_measurement_method",
            "outcome_basis")):
        metrics = row.get("outcome_metrics")
        if metrics is None and row.get("outcome_value") is not None:
            metrics = [{
                "name": row.get("outcome_metric_name") or "outcome",
                "value": row.get("outcome_value"),
                "unit": row.get("outcome_unit"),
                "measurement_method": row.get("outcome_measurement_method"),
                "basis": row.get("outcome_basis"),
            }]
        row["outcome"] = {
            "description": row.get("outcome_description"),
            "metrics": metrics,
            "measurement_method": row.get("outcome_measurement_method"),
            "basis": row.get("outcome_basis"),
        }
    row.pop("venture_identity_raw", None)
    return row


def _timestamp_bounds(value):
    if not isinstance(value, str) or not value.strip():
        return None, None, None
    parsed = parse_time(value)
    if parsed is None:
        return None, None, None
    text = value.strip()
    if "T" not in text and len(text) == 10:
        return parsed, parsed + timedelta(days=1) - timedelta(microseconds=1), "day"
    return parsed, parsed, "exact"


def decision_bounds(row: dict):
    start, end, precision = _timestamp_bounds(row.get("decision_timestamp"))
    if start is not None:
        return start, end, precision
    interval = row.get("decision_interval") or {}
    start = parse_time(interval.get("start"))
    end = parse_time(interval.get("end"))
    return start, end, "interval"


def outcome_bounds(row: dict):
    start, end, precision = _timestamp_bounds(row.get("outcome_timestamp"))
    if start is not None:
        return start, end, precision
    interval = row.get("outcome_interval") or {}
    start = parse_time(interval.get("start"))
    end = parse_time(interval.get("end"))
    return start, end, "interval"


def _basis_errors(value, path: str, errors: list[str]):
    if isinstance(value, dict):
        for key, sub in value.items():
            _basis_errors(sub, f"{path}.{key}", errors)
    elif isinstance(value, list):
        for i, sub in enumerate(value):
            _basis_errors(sub, f"{path}[{i}]", errors)
    elif isinstance(value, str) and value.lower() in BANNED_BASES and \
            (path.endswith("basis") or "basis" in path):
        errors.append(f"banned evidence basis at {path}")


def _scan_leakage(row: dict, decision_start: datetime | None,
                  decision_end: datetime | None, errors: list[str], pending: list[str]):
    state = row.get("pre_decision_state")
    if not isinstance(state, list) or not state:
        errors.append("pre_decision_state missing or empty")
        return
    cutoff = decision_end or decision_start
    for i, item in enumerate(state):
        if not isinstance(item, dict):
            errors.append(f"pre_decision_state[{i}] not an object")
            continue
        name = str(item.get("name") or "")
        if any(tok in name.lower() for tok in ("outcome", "post_treatment", "future", "after_decision")):
            errors.append(f"post-decision/outcome-named predictor pre_decision_state[{i}].name")
        known = parse_time(item.get("known_at"))
        observed = parse_time(item.get("observed_at"))
        if known is None:
            pending.append(f"pre_decision_state[{i}] missing known_at")
        elif cutoff is not None and known > cutoff:
            errors.append(f"leakage: pre_decision_state[{i}].known_at after decision")
        if observed is not None and cutoff is not None and observed > cutoff:
            errors.append(f"leakage: pre_decision_state[{i}].observed_at after decision")
        if item.get("basis") not in ALLOWED_BASES:
            errors.append(f"pre_decision_state[{i}].basis not observed/reported_by_source")


def canonical_duplicate_key(row: dict) -> str:
    clone = dict(row)
    for key in ("record_id", "source_row_id", "decision_id", "evidence_provenance", "license",
                "independent_review_status", "missing_data"):
        clone.pop(key, None)
    return sha256_text(stable_json(clone))


def outcome_duplicate_key(row: dict) -> str | None:
    outcome = row.get("outcome") or {}
    metrics = outcome.get("metrics")
    if not row.get("venture_id") or not outcome:
        return None
    payload = {
        "venture_id": row.get("venture_id"),
        "outcome_timestamp": row.get("outcome_timestamp"),
        "outcome_interval": row.get("outcome_interval"),
        "description": outcome.get("description"),
        "metrics": metrics,
    }
    return sha256_text(stable_json(payload))


def validate_record(row: dict, *, seen_record_ids: set, seen_source_rows: set,
                    seen_canonical: set, seen_outcomes: dict) -> dict:
    errors: list[str] = []
    pending: list[str] = []
    if row.get("_malformed"):
        return {"status": "rejected", "errors": ["row is not an object"], "pending_reasons": []}
    for field in REQUIRED_TOP_LEVEL:
        value = row.get(field)
        absent = value is None if field == "missing_data" else not _present(value)
        if absent:
            errors.append(f"missing {field}")
    rid = row.get("record_id")
    if rid in seen_record_ids:
        errors.append("duplicate record_id")
    elif rid:
        seen_record_ids.add(rid)
    source_key = (row.get("source_id"), row.get("source_row_id"))
    if all(source_key):
        if source_key in seen_source_rows:
            errors.append("duplicated source row")
        seen_source_rows.add(source_key)
    canon = canonical_duplicate_key(row)
    if canon in seen_canonical:
        errors.append("duplicate canonical decision-outcome payload")
    seen_canonical.add(canon)
    privacy = row.get("privacy_status")
    if privacy not in ALLOWED_PRIVACY:
        errors.append("privacy_status not deidentified/public_nonpersonal/aggregate")
    actor = str(row.get("decision_actor") or "").lower()
    assignment = str(row.get("assignment_type") or "").lower()
    if actor not in ("venture_operator", "founder", "owner", "management_team"):
        errors.append("decision_actor is not the venture operator/owner/management")
    if assignment in ("randomized_treatment", "randomized_assignment", "experiment_assignment"):
        errors.append("randomized assignment is not a venture-operator decision")
    elif assignment not in ("observational", "natural_experiment", "operator_choice"):
        pending.append("assignment_type requires review")
    action = row.get("action") or {}
    outcome = row.get("outcome") or {}
    if not action.get("description"):
        errors.append("explicit action.description missing")
    if action.get("basis") not in ALLOWED_BASES:
        errors.append("action.basis not observed/reported_by_source")
    if not outcome.get("description"):
        errors.append("outcome.description missing")
    if outcome.get("basis") not in ALLOWED_BASES:
        errors.append("outcome.basis not observed/reported_by_source")
    metrics = outcome.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        errors.append("outcome.metrics missing or empty")
    else:
        for i, metric in enumerate(metrics):
            if not isinstance(metric, dict) or metric.get("name") is None or metric.get("value") is None:
                errors.append(f"outcome.metrics[{i}] incomplete")
            if not metric.get("measurement_method") and not outcome.get("measurement_method"):
                errors.append(f"outcome.metrics[{i}] measurement method missing")
            if metric.get("basis") not in ALLOWED_BASES:
                errors.append(f"outcome.metrics[{i}].basis not observed/reported_by_source")
    decision_start, decision_end, decision_kind = decision_bounds(row)
    outcome_start, outcome_end, outcome_kind = outcome_bounds(row)
    if decision_start is None or decision_end is None:
        errors.append("invalid or missing decision timestamp/interval")
    if outcome_start is None or outcome_end is None:
        errors.append("invalid or missing outcome timestamp/interval")
    if decision_start is not None and decision_end is not None and decision_end < decision_start:
        errors.append("decision interval end precedes start")
    if outcome_start is not None and outcome_end is not None and outcome_end < outcome_start:
        errors.append("outcome interval end precedes start")
    if decision_start is not None and decision_end is not None and decision_start != decision_end:
        pending.append("decision documented as an interval; temporal precision requires review")
    if outcome_start is not None and outcome_end is not None and outcome_start != outcome_end:
        pending.append("outcome documented as an interval; temporal precision requires review")
    if decision_end is not None and outcome_start is not None:
        if outcome_start < decision_end:
            errors.append("outcome starts before decision interval ends")
        elif outcome_start == decision_end:
            pending.append("outcome timing equals decision boundary; subsequent linkage requires review")
    _scan_leakage(row, decision_start, decision_end, errors, pending)
    _basis_errors(row, "row", errors)
    if row.get("synthetic") is True or row.get("inferred") is True or row.get("duplicated") is True:
        errors.append("synthetic/inferred/duplicated flag true")
    out_key = outcome_duplicate_key(row)
    if out_key and not row.get("outcome_sharing_justified"):
        first = seen_outcomes.get(out_key)
        if first is not None:
            errors.append("duplicate venture-level outcome reused across decision rows")
        else:
            seen_outcomes[out_key] = rid
    license_info = row.get("license") or {}
    if not license_info.get("license_id") or not license_info.get("restrictions"):
        errors.append("license id/restrictions missing")
    review = row.get("independent_review_status")
    if review != "passed":
        pending.append("independent review not passed")
    if errors:
        status = "rejected"
    elif pending:
        status = "pending"
    else:
        status = "accepted"
    return {"status": status, "errors": errors, "pending_reasons": pending,
            "decision_time_start": time_text(decision_start),
            "decision_time_end": time_text(decision_end),
            "outcome_time_start": time_text(outcome_start),
            "outcome_time_end": time_text(outcome_end),
            "duplicate_key": canon, "outcome_key": out_key}


def validate_rows(rows, *, registry_sources: set[str] | None = None,
                  ledger_limit: int | None = MAX_LEDGER_EXAMPLES) -> dict:
    seen_record_ids: set = set()
    seen_source_rows: set = set()
    seen_canonical: set = set()
    seen_outcomes: dict = {}
    counts = {"accepted": 0, "rejected": 0, "pending": 0}
    ventures = {"accepted": set(), "pending": set(), "rejected": set()}
    ledger_rows = []
    unknown_sources = set()
    total_rows = 0
    for index, raw in enumerate(rows):
        total_rows += 1
        row = normalize_record(raw)
        result = validate_record(row, seen_record_ids=seen_record_ids,
                                 seen_source_rows=seen_source_rows,
                                 seen_canonical=seen_canonical,
                                 seen_outcomes=seen_outcomes)
        status = result["status"]
        counts[status] += 1
        if registry_sources is not None and row.get("source_id") and \
                row.get("source_id") not in registry_sources:
            unknown_sources.add(row.get("source_id"))
            result["errors"].append("source_id not present in registry")
            if status != "rejected":
                counts[status] -= 1
                counts["rejected"] += 1
                status = result["status"] = "rejected"
        if row.get("venture_id"):
            ventures[status].add(row.get("venture_id"))
        if ledger_limit is None or len(ledger_rows) < ledger_limit:
            ledger_rows.append({
                "schema": LEDGER_SCHEMA,
                "index": index,
                "record_id": row.get("record_id"),
                "source_id": row.get("source_id"),
                "source_row_id": row.get("source_row_id"),
                "venture_id": row.get("venture_id"),
                "status": status,
                "errors": result["errors"],
                "pending_reasons": result["pending_reasons"],
            })
    return {
        "schema": VALIDATION_SCHEMA,
        "row_counts": counts,
        "venture_counts": {k: len(v) for k, v in ventures.items()},
        "unknown_registry_sources": sorted(unknown_sources),
        "qualification_ledger_examples": ledger_rows,
        "ledger_examples_truncated": ledger_limit is not None and total_rows > ledger_limit,
        "total_rows": total_rows,
    }


def iter_jsonl(path: str | Path):
    with open(path, encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                yield line_no, json.loads(line)
            except json.JSONDecodeError as exc:
                yield line_no, {"_malformed": True, "_json_error": str(exc)}


def validate_jsonl_stream(path: str | Path, *, registry_sources: set[str] | None = None) -> tuple[dict, list[dict]]:
    raw_rows = (raw for _line_no, raw in iter_jsonl(path))
    report = validate_rows(raw_rows, registry_sources=registry_sources)
    return report, report["qualification_ledger_examples"]


def write_jsonl_atomic(path: str | Path, rows) -> str:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=target.name + ".tmp-", dir=str(target.parent))
    digest = hashlib.sha256()
    try:
        with os.fdopen(fd, "wb") as fh:
            for row in rows:
                data = (json.dumps(row, sort_keys=True) + "\n").encode("utf-8")
                digest.update(data)
                fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return digest.hexdigest()


def check_time_split(rows, split_time: str) -> dict:
    split = parse_time(split_time)
    if split is None:
        raise ValueError("invalid split_time")
    train_ventures = set()
    eval_ventures = set()
    train_rows_after_outcome_cutoff = []
    assignments = []
    for row in rows:
        row = normalize_record(row)
        ds, de, _ = decision_bounds(row)
        os_, oe, _ = outcome_bounds(row)
        if de is None:
            assignments.append({"record_id": row.get("record_id"), "split": "unassigned_invalid_time"})
            continue
        side = "train" if de < split else "eval"
        venture = row.get("venture_id")
        if side == "train":
            train_ventures.add(venture)
            if oe is not None and oe >= split:
                train_rows_after_outcome_cutoff.append(row.get("record_id"))
        else:
            eval_ventures.add(venture)
        assignments.append({"record_id": row.get("record_id"), "venture_id": venture, "split": side})
    overlap = sorted(x for x in train_ventures & eval_ventures if x is not None)
    return {
        "schema": "real-world-decision-time-split-check-v1",
        "split_time": split.isoformat(),
        "entity_overlap_ventures": overlap,
        "train_rows_with_outcome_after_split": train_rows_after_outcome_cutoff,
        "leakage_detected": bool(overlap or train_rows_after_outcome_cutoff),
        "assignments": assignments,
    }


PROTOCOL = "decision-corpus-v1"
GATE_DECISIONS = 500
GATE_VENTURES = 20
EXCLUDE_VENTURES = ("demo-synth", "demo", "synthetic")
SIMULATED_BASES = {"simulated", "counterfactual"}


def _day(value) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        except ValueError:
            return None


def _ledger_view(path: Path) -> ledger_read.LedgerView:
    return ledger_read.load(str(path))


def _events(path: Path) -> list[dict]:
    """Fail-closed canonical event rows for downstream read paths."""
    view = _ledger_view(path)
    return view.events if view.ok else []


def _untrusted(path: Path, view: ledger_read.LedgerView) -> dict:
    return {"venture": view.venture_id or path.stem,
            "path": path.name,
            "chain_ok": view.chain["ok"],
            "semantic_ok": view.semantic_verified,
            "verification_error": view.verification_error}


def _venture_excluded(name: str) -> bool:
    return any(name == ex or name.startswith(ex + "-")
               for ex in EXCLUDE_VENTURES)


def _separation_hours(prop: dict, outcome: dict):
    """Hours between proposal creation and outcome observation."""
    def _parse(value):
        if not value:
            return None
        try:
            text = str(value)
            if "T" in text:
                return datetime.fromisoformat(text.replace("Z", "+00:00"))
            return datetime.fromisoformat(text[:10]).replace(tzinfo=timezone.utc)
        except ValueError:
            return None

    pred = _parse(prop.get("created_at"))
    obs = _parse(outcome.get("observed_at"))
    created = _parse(outcome.get("created_at"))
    known = _parse(outcome.get("known_at"))
    if pred is not None and obs is not None:
        probe_obs = obs if obs.tzinfo is not None else obs.replace(tzinfo=timezone.utc)
        probe_pred = pred if pred.tzinfo is not None else pred.replace(tzinfo=timezone.utc)
        if probe_obs >= probe_pred:
            anchor = obs
        else:
            anchor = created or known or obs
    else:
        anchor = created or known or obs
    if pred is None or anchor is None:
        return None
    obs = anchor
    if pred.tzinfo is None:
        pred = pred.replace(tzinfo=timezone.utc)
    if obs.tzinfo is None:
        obs = obs.replace(tzinfo=timezone.utc)
    return (obs - pred).total_seconds() / 3600.0


def collect(ventures_dir: str | Path, *, exclude: tuple = EXCLUDE_VENTURES) -> dict:
    """Count decisions and decisions-with-outcomes across venture ledgers."""
    root = Path(ventures_dir)
    per_venture: dict[str, dict] = {}
    excluded: list[str] = []
    ordering_violations = 0
    simulated_records = 0
    forward_window = 0
    same_day = 0
    ledgers_seen = 0
    ledgers_scanned = 0
    untrusted_ledgers = []

    for path in sorted(root.glob("*.jsonl")):
        try:
            view = _ledger_view(path)
        except OSError as exc:
            ledgers_seen += 1
            untrusted_ledgers.append({
                "venture": path.stem, "path": path.name,
                "chain_ok": False, "semantic_ok": False,
                "verification_error": f"ledger unreadable: {exc}"})
            continue
        if view.venture is None:
            continue
        ledgers_seen += 1
        name = view.venture_id or path.stem
        if _venture_excluded(name):
            excluded.append(name)
            continue
        if not view.ok:
            untrusted_ledgers.append(_untrusted(path, view))
            continue
        ledgers_scanned += 1
        events = view.events
        proposals = {e.get("id"): e for e in events
                     if e.get("kind") == "proposal" and e.get("id") is not None}
        by_prop: dict[str, list[dict]] = {}
        for e in events:
            pid = e.get("proposal_id")
            if pid in proposals and e.get("kind") in ("result", "outcomes", "review", "reopen"):
                by_prop.setdefault(pid, []).append(e)
        decisions = 0
        with_outcome = 0
        for pid, prop in proposals.items():
            if prop.get("basis") in SIMULATED_BASES:
                simulated_records += 1
                continue
            linked = by_prop.get(pid, [])
            if any(e.get("basis") in SIMULATED_BASES for e in linked):
                simulated_records += 1
                continue
            prop_day = _day(prop.get("created_at"))
            decisions += 1
            outcome = False
            outcome_cls = None
            for e in linked:
                if e.get("kind") not in ("result", "outcomes"):
                    continue
                ev_day = _day(e.get("known_at")) or _day(e.get("observed_at"))
                if prop_day and ev_day and ev_day < prop_day:
                    ordering_violations += 1
                    continue
                outcome = True
                sep = _separation_hours(prop, e)
                if sep is not None and sep >= 24.0:
                    outcome_cls = "forward_window"
                elif outcome_cls != "forward_window":
                    outcome_cls = "same_day_verification"
            if outcome:
                with_outcome += 1
                if outcome_cls == "forward_window":
                    forward_window += 1
                else:
                    same_day += 1
        if decisions or with_outcome:
            per_venture[name] = {"decisions": decisions,
                                 "decisions_with_outcomes": with_outcome}

    total_decisions = sum(v["decisions"] for v in per_venture.values())
    total_outcomes = sum(v["decisions_with_outcomes"] for v in per_venture.values())
    ventures = len(per_venture)
    return {
        "protocol_id": PROTOCOL,
        "ventures_dir": str(root),
        "ventures": ventures,
        "decisions": total_decisions,
        "decisions_with_outcomes": total_outcomes,
        "gate": {
            "required_decisions_with_outcomes": GATE_DECISIONS,
            "required_ventures": GATE_VENTURES,
            "met": total_outcomes >= GATE_DECISIONS and ventures >= GATE_VENTURES,
        },
        "per_venture": per_venture,
        "excluded_ledgers": excluded,
        "ledgers_seen": ledgers_seen,
        "ledgers_scanned": ledgers_scanned,
        "untrusted_ledgers": untrusted_ledgers,
        "simulated_records_skipped": simulated_records,
        "ordering_violations": ordering_violations,
        "forward_window_outcomes": forward_window,
        "same_day_verification_outcomes": same_day,
        "outcome_composition_note": (
            "the gate count is declared and unchanged; the composition discloses how much of it is genuine forward prediction "
            "(>=24h proposal-to-outcome separation) versus same-day measurement verification. Only forward-window pairs are "
            "temporally valid evidence for learned-model qualification."
        ),
        "mutates": False,
        "simulated_basis_included": False,
    }
