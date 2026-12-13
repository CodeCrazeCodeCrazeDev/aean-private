"""Belief provenance -- beliefs are versioned, never silently overwritten.

Idea 13: the model tracks HOW its beliefs changed, not just what they
are now. Each belief update is a versioned record: value, confidence,
the evidence that drove it, and whether it confirmed or contradicted
the prior version. This is what lets the system answer "why do you
believe that?" and detect when it's flip-flopping.

Layered honestly: this is the MODEL HISTORY tier of the memory
hierarchy (working/episodic/semantic live in the tokenizer corpus and
env state; retrieval handles semantic recall).
"""

import contextlib
import copy
import hashlib
import json
import math
import os
import threading
import time
from datetime import date, datetime, timezone
from dataclasses import dataclass, field, asdict


def file_snapshot(path: str):
    """Exact bytes of a file at read time, or None if unreadable/missing.
    Used to detect external writes between open and commit."""
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


_PATH_LOCKS: dict = {}
_PATH_LOCKS_GUARD = threading.Lock()


def _path_lock(path: str) -> threading.Lock:
    key = os.path.abspath(path)
    with _PATH_LOCKS_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = _PATH_LOCKS[key] = threading.Lock()
        return lock


@contextlib.contextmanager
def file_lock(path: str):
    """Serialize a check-and-write window on `path`.

    The file_snapshot guards detect a foreign write between open and
    commit but leave a race between the check and the write itself —
    a second writer can land in that window and corrupt the hash chain
    or silently replace-state. This advisory lock closes the window for
    cooperating writers: an in-process threading.Lock per path plus an
    OS advisory lock on a `<path>.lock` sidecar (msvcrt on Windows,
    fcntl elsewhere). Non-cooperating writers can still race; the
    snapshot check remains the detection layer underneath.
    """
    thread_lock = _path_lock(path)
    fd = None
    held = False
    thread_lock.acquire()
    try:
        parent = os.path.dirname(path + ".lock")
        if parent:
            os.makedirs(parent, exist_ok=True)
        fd = os.open(path + ".lock", os.O_RDWR | os.O_CREAT)
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX)
        held = True
        yield
    finally:
        if held:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
        if fd is not None:
            os.close(fd)
        thread_lock.release()


def fsync_dir(path: str):
    """Best-effort directory fsync so a newly created file's directory
    entry is durable. Directory fsync is POSIX-only — no-op elsewhere."""
    odir = getattr(os, "O_DIRECTORY", 0)
    if not odir:
        return
    try:
        fd = os.open(path or ".", os.O_RDONLY | odir)
    except OSError:
        return
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@dataclass
class BeliefVersion:
    version: int
    value: float
    confidence: float
    evidence: str            # what drove this update
    month: int
    direction: str           # "up" | "down" | "confirm" | "contradict"
    basis: str               # "realized" | "simulated" | "retrieved"


@dataclass
class Belief:
    """A named belief with full version history."""
    tag: str
    current: float
    confidence: float
    versions: list = field(default_factory=list)

    def update(self, value: float, confidence: float, evidence: str,
               month: int, basis: str = "realized"):
        import math
        if not (math.isfinite(value)
                and math.isfinite(confidence)
                and 0.0 <= confidence <= 1.0):
            raise ValueError(
                "belief update needs finite value and confidence in "
                "[0,1] -- a non-finite value is unmeasurable, not "
                "evidence (NaN delta would record a fabricated "
                "direction), and out-of-range confidence is not a "
                "calibrated claim")
        prev = self.current
        if self.versions:
            delta = value - prev
            direction = ("confirm" if abs(delta) < 0.05 else
                         "up" if delta > 0 else "down")
            # a large reversal after confident history = contradiction:
            # confidence drops rather than silently snapping
            last_dir = self.versions[-1].direction
            contradicts = (direction in ("up", "down")
                           and last_dir in ("up", "down")
                           and direction != last_dir)
            if contradicts:
                direction = "contradict"
                confidence = min(confidence, 0.5)
        else:
            direction = "up"
        self.versions.append(BeliefVersion(
            version=len(self.versions) + 1, value=value,
            confidence=confidence, evidence=evidence, month=month,
            direction=direction, basis=basis))
        self.current = value
        self.confidence = confidence


class BeliefHistory:
    """Registry of versioned beliefs -- the audit trail for the
    belief-state layer of the world model."""

    def __init__(self):
        self.beliefs: dict[str, Belief] = {}

    def update(self, tag: str, value: float, confidence: float,
               evidence: str, month: int, basis: str = "realized"):
        b = self.beliefs.setdefault(tag, Belief(tag, value, confidence))
        b.update(value, confidence, evidence, month, basis)

    def provenance(self, tag: str) -> list:
        b = self.beliefs.get(tag)
        return [asdict(v) for v in b.versions] if b else []

    def unstable(self) -> list:
        """Beliefs whose recent history contradicts -- the ones the
        world model keeps getting wrong are worth distrusting."""
        return [t for t, b in self.beliefs.items()
                if any(v.direction == "contradict" for v in b.versions[-3:])]

    def dump(self, path: str):
        with open(path, "w") as f:
            json.dump({t: asdict(b) for t, b in self.beliefs.items()},
                      f, indent=2)


class VentureWorkspace:
    """Local append-only evidence -> draft -> review -> measured outcome.

    The hash chain detects accidental edits, not malicious tampering. There
    are no external tool calls or implicit approvals in this workspace.
    """

    EVIDENCE_BASIS = {"observed", "reported_by_source", "inferred",
                      "simulated", "counterfactual", "proxy"}
    EVENT_KINDS = {"venture", "evidence", "proposal", "review", "artifact",
                   "artifact_review", "result", "outcomes", "reopen",
                   "correction"}

    def __init__(self, path: str, venture_id: str,
                 business_type: str | None = None):
        if not isinstance(venture_id, str) or not venture_id.strip():
            raise ValueError("venture id is required")
        self.path = path
        # One read, not two: parsing events from the exact snapshot bytes
        # keeps _events/_snap consistent — a foreign append landing between
        # two separate opens would make the first write pass the freshness
        # check while chaining onto a stale parent, corrupting the chain.
        self._snap = file_snapshot(path)
        self._events = self._read_events_bytes(self._snap or b"")
        self._verify_loaded_events()
        if self._events:
            first = self._events[0]
            if (first["kind"] != "venture" or
                    first["venture_id"] != venture_id):
                raise ValueError("venture metadata differs from audit log")
            if (business_type is not None and
                    first["business_type"] != business_type):
                raise ValueError("venture metadata differs from audit log")
            business_type = business_type or first["business_type"]
        else:
            if (not isinstance(business_type, str)
                    or not business_type.strip()):
                raise ValueError("business type is required for a new venture")
            self._append("venture", venture_id=venture_id,
                         business_type=business_type, basis="operator_input")
        self.venture_id = venture_id
        self.business_type = business_type

    @property
    def events(self) -> list[dict]:
        """Snapshot of the append-only in-memory state.

        Callers can inspect the ledger, but mutating the returned copy cannot
        make disk and memory disagree or smuggle post-hash fields into an
        already signed event."""
        return copy.deepcopy(self._events)

    @staticmethod
    def _parse_event_line(line: str, line_no: int) -> dict:
        def _bad_constant(value):
            raise ValueError(f"non-finite JSON value {value}")

        def _finite_float(value):
            parsed = float(value)
            if not math.isfinite(parsed):
                raise ValueError(f"non-finite JSON value {value}")
            return parsed

        try:
            event = json.loads(line, parse_constant=_bad_constant,
                               parse_float=_finite_float)
        except (json.JSONDecodeError, ValueError) as exc:
            raise ValueError(
                f"venture ledger row {line_no} is malformed: {exc}") from exc
        if not isinstance(event, dict):
            raise ValueError(
                f"venture ledger row {line_no} is not an object")
        return event

    @classmethod
    def _read_events(cls, path: str) -> list[dict]:
        try:
            with open(path, "rb") as f:
                data = f.read()
        except FileNotFoundError:
            return []
        return cls._read_events_bytes(data)

    @classmethod
    def _read_events_bytes(cls, data: bytes) -> list[dict]:
        events = []
        for line_no, line in enumerate(
                data.decode("utf-8").splitlines(), 1):
            if not line.strip():
                continue
            events.append(cls._parse_event_line(line, line_no))
        return events

    @classmethod
    def _verify_integrity(cls, events: list[dict]) -> None:
        previous, ids, hashes, genesis = None, set(), set(), 0
        for event in events:
            kind = event.get("kind")
            event_id = event.get("id")
            event_hash = event.get("hash")
            if (kind not in cls.EVENT_KINDS
                    or not isinstance(event_id, str) or not event_id.strip()
                    or not isinstance(event_hash, str)
                    or not event_hash.strip()):
                raise ValueError(
                    "venture audit event lacks a valid typed kind/id/hash")
            body = {k: v for k, v in event.items() if k != "hash"}
            expected_id = cls._hash(
                {k: v for k, v in event.items()
                 if k not in ("hash", "id")})[:16]
            if event_id != expected_id:
                raise ValueError(
                    f"venture audit event {event_id} has inconsistent id/hash chain")
            if (event.get("previous_hash") != previous
                    or event_hash != cls._hash(body)):
                raise ValueError("venture audit chain is inconsistent")
            if event_id in ids or event_hash in hashes:
                raise ValueError("venture audit log contains duplicate events")
            ids.add(event_id)
            hashes.add(event_hash)
            genesis += kind == "venture"
            previous = event_hash
        if (events and (genesis != 1
                        or events[0].get("kind") != "venture")):
            raise ValueError("venture audit log must contain one genesis event")

    @classmethod
    def _verify_events(cls, events: list[dict]) -> list[dict]:
        cls._verify_integrity(events)
        return cls._validate_semantics(events)

    def _verify_loaded_events(self):
        self._verify_events(self._events)

    @staticmethod
    def _hash(value: dict) -> str:
        return hashlib.sha256(json.dumps(value, sort_keys=True,
                                          allow_nan=False).encode()).hexdigest()

    @classmethod
    def _dates(cls, observed_at: str, known_at: str):
        observation = cls._iso_date(observed_at, "observed_at")
        known = cls._iso_date(known_at, "known_at")
        if (observation is None or known is None
                or observation > known or known > date.today()):
            raise ValueError("evidence cannot be known before observed or in the future")

    @staticmethod
    def _iso_date(value, name: str) -> date | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError(f"{name} must be an ISO date")
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{name} must be an ISO date") from exc

    @staticmethod
    def _ts(value, name: str) -> float | None:
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be an ISO date/datetime")
        for candidate in (value, value + "T00:00:00"):
            try:
                parsed = datetime.fromisoformat(candidate).timestamp()
            except (ValueError, OverflowError, OSError):
                continue
            if math.isfinite(parsed):
                return parsed
        raise ValueError(f"{name} must be an ISO date/datetime")

    @classmethod
    def _date_ts(cls, value, name: str) -> float | None:
        parsed = cls._iso_date(value, name)
        if parsed is None:
            return None
        try:
            ts = datetime(parsed.year, parsed.month, parsed.day).timestamp()
        except (OverflowError, OSError) as exc:
            raise ValueError(f"{name} must be an ISO date") from exc
        if not math.isfinite(ts):
            raise ValueError(f"{name} must be an ISO date")
        return ts

    @staticmethod
    def _past_time(value, name: str):
        try:
            finite = (isinstance(value, (int, float))
                      and not isinstance(value, bool)
                      and math.isfinite(value))
        except (OverflowError, TypeError):
            finite = False
        if value is not None and (not finite or value > time.time()):
            raise ValueError(f"{name} must be finite and not in the future")

    @staticmethod
    def _text(value, name: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be non-empty text")
        return value

    @classmethod
    def _text_list(cls, value, name: str, *, allow_empty=False) -> list:
        if (not isinstance(value, list)
                or (not allow_empty and not value)
                or any(not isinstance(item, str) or not item.strip()
                       for item in value)):
            raise ValueError(f"{name} must be non-empty text entries")
        if len(set(value)) != len(value):
            raise ValueError(f"{name} must not contain duplicates")
        return value

    @staticmethod
    def _finite_number(value, name: str, *, low=None, high=None) -> float:
        try:
            valid = (not isinstance(value, bool)
                     and isinstance(value, (int, float))
                     and math.isfinite(value)
                     and (low is None or value >= low)
                     and (high is None or value <= high))
        except (OverflowError, TypeError):
            valid = False
        if not valid:
            raise ValueError(f"{name} must be finite and in range")
        return float(value)

    @staticmethod
    def _json_number(value) -> bool:
        try:
            return (not isinstance(value, bool)
                    and isinstance(value, (int, float))
                    and math.isfinite(value))
        except (OverflowError, TypeError):
            return False

    @classmethod
    def _event_text(cls, event: dict, key: str, event_id: str) -> str:
        value = event.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"event {event_id} lacks a valid {key}")
        return value

    @classmethod
    def _event_finite(cls, event: dict, key: str, event_id: str,
                      *, low: float | None = None,
                      high: float | None = None) -> float:
        value = event.get(key)
        if (not cls._json_number(value)
                or (low is not None and value < low)
                or (high is not None and value > high)):
            raise ValueError(f"event {event_id} has invalid {key}")
        return float(value)

    @staticmethod
    def _event_ids(event: dict, key: str, event_id: str) -> list[str]:
        values = event.get(key)
        if (not isinstance(values, list) or not values
                or any(not isinstance(value, str) or not value.strip()
                       for value in values)):
            raise ValueError(f"event {event_id} has malformed {key}")
        if len(set(values)) != len(values):
            raise ValueError(f"event {event_id} has duplicate {key}")
        return values

    @classmethod
    def _validate_bounded(cls, bounded) -> dict:
        allowed = {"baseline", "capacity_limit", "zero_spend",
                   "consent_ref"}
        if not isinstance(bounded, dict):
            raise ValueError("bounded contract must be an object")
        if set(bounded) != allowed:
            raise ValueError("bounded contract has missing or unknown fields")
        for key in ("baseline", "capacity_limit", "consent_ref"):
            cls._text(bounded.get(key), f"bounded {key}")
        if bounded.get("zero_spend") is not True:
            raise ValueError("bounded experiment must declare zero_spend")
        return dict(bounded)

    @classmethod
    def validate_experimental_design(cls, design) -> dict:
        """Validate optional causal-experiment preregistration metadata.

        The design is a category-level declaration, never a subject roster,
        authorization, execution receipt or proof that randomization occurred.
        """
        if not isinstance(design, dict):
            raise ValueError("experimental_design must be an object")
        keys = set(design)
        if any(not isinstance(key, str) or not key.strip() for key in keys):
            raise ValueError("experimental_design keys must be non-empty text")
        try:
            encoded = json.dumps(design, sort_keys=True,
                                 allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ValueError("experimental_design must be finite JSON") from exc
        if len(encoded) > 4096:
            raise ValueError("experimental_design must serialize within 4096 bytes")

        assignment = design.get("assignment_type")
        if assignment not in ("randomized", "nonrandomized"):
            raise ValueError("experimental_design assignment_type must be randomized or nonrandomized")
        common = {"assignment_type", "estimand", "analysis_population",
                  "analysis_plan"}
        randomized_only = {"randomization_unit", "assignment_rule",
                           "assignment_log_ref", "delivery_measurement",
                           "attrition_policy", "negative_control"}
        nonrandomized_only = {"confounding_control"}
        if assignment == "randomized":
            cross = keys & nonrandomized_only
            if cross:
                raise ValueError("experimental_design confounding_control is nonrandomized-only")
            required = common | randomized_only
        else:
            cross = keys & (randomized_only - {"negative_control"})
            if cross:
                raise ValueError("experimental_design assignment/delivery fields are randomized-only")
            required = common | nonrandomized_only
        allowed = required if assignment == "randomized" else required | {"negative_control"}
        missing = sorted(required - keys)
        unknown = sorted(keys - allowed)
        if missing or unknown:
            parts = []
            if missing:
                parts.append("missing " + ",".join(missing))
            if unknown:
                parts.append("unknown " + ",".join(unknown))
            raise ValueError("experimental_design has " + "; ".join(parts))

        def clean_text(key, value):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"experimental_design {key} must be non-empty text")
            if "@" in value:
                raise ValueError(f"experimental_design {key} must not contain direct identifiers")
            return value

        def none_with_reason(key, value):
            text = clean_text(key, value)
            lowered = text.strip().lower()
            if lowered.startswith("none"):
                if not lowered.startswith("none:") or len(lowered.split(":", 1)[1].strip()) < 12:
                    raise ValueError(f"experimental_design {key} none requires a reason as 'none: reason'")
            return text

        for key in sorted(keys - {"negative_control"}):
            value = design[key]
            if key in ("delivery_measurement", "attrition_policy"):
                none_with_reason(key, value)
            else:
                clean_text(key, value)

        control = design.get("negative_control")
        if control is not None:
            if not isinstance(control, dict):
                raise ValueError("experimental_design negative_control must be an object")
            ctype = control.get("type")
            if ctype not in ("placebo", "dose_zero", "negative_outcome",
                             "fixed_timing", "none"):
                raise ValueError("experimental_design negative_control type is invalid")
            if ctype == "none":
                if set(control) != {"type", "none_reason"}:
                    raise ValueError("experimental_design negative_control none requires exactly none_reason")
                reason = control.get("none_reason")
                if not isinstance(reason, str) or len(reason.strip()) < 12:
                    raise ValueError("experimental_design negative_control requires a substantive none_reason")
                if "@" in reason:
                    raise ValueError("experimental_design negative_control must not contain direct identifiers")
            else:
                if set(control) != {"type", "description"}:
                    raise ValueError("experimental_design negative_control requires exactly type and description")
                clean_text("negative_control.description", control.get("description"))

        return copy.deepcopy(design)

    SOURCE_REQUIRED_KINDS = {"evidence", "result", "outcomes"}
    RESULT_BASES = {"observed", "reported_by_source", "inferred",
                    "simulated", "proxy"}
    ARTIFACT_TYPES = {"product_spec", "outreach", "crm_note",
                      "finance_plan", "support_reply"}
    OPERATOR_INPUT_KINDS = {"venture", "review", "correction",
                            "artifact_review"}
    DRAFT_KINDS = {"proposal", "artifact"}

    @classmethod
    def _validated_kind_fields(cls, event: dict, kind: str,
                               event_id: str) -> None:
        if kind == "venture":
            cls._event_text(event, "venture_id", event_id)
            cls._event_text(event, "business_type", event_id)
        elif kind == "evidence":
            cls._event_text(event, "claim", event_id)
            cls._event_text(event, "source_id", event_id)
            if event.get("basis") not in cls.EVIDENCE_BASIS:
                raise ValueError(f"event {event_id} has invalid basis")
            fields = event.get("fields", {})
            if not isinstance(fields, dict):
                raise ValueError(f"event {event_id} has malformed fields")
            observed = cls._iso_date(event.get("observed_at"), "observed_at")
            for name, entry in fields.items():
                if not isinstance(name, str) or not name.strip():
                    raise ValueError(
                        f"event {event_id} has an invalid field name")
                if not isinstance(entry, dict):
                    raise ValueError(
                        f"event {event_id} field {name} is not an object")
                if ("value" not in entry
                        or entry.get("basis") not in cls.EVIDENCE_BASIS
                        or not isinstance(entry.get("source_id"), str)
                        or not entry.get("source_id").strip()):
                    raise ValueError(
                        f"event {event_id} field {name} lacks provenance")
                if (isinstance(entry["value"], (int, float))
                        and not isinstance(entry["value"], bool)
                        and not cls._json_number(entry["value"])):
                    raise ValueError(
                        f"event {event_id} field {name} has non-finite value")
                known = cls._iso_date(
                    entry.get("known_at"), f"field {name} known_at")
                if (known is None or known > date.today()
                        or (observed is not None and known < observed)):
                    raise ValueError(
                        f"event {event_id} field {name} has invalid known_at")
        elif kind == "proposal":
            cls._event_text(event, "hypothesis", event_id)
            cls._event_text(event, "metric", event_id)
            cls._event_text(event, "stop_rule", event_id)
            cls._event_finite(event, "predicted_value", event_id,
                              low=0.0, high=1.0)
            cls._event_finite(event, "cost_cap", event_id, low=0.0)
            cls._event_ids(event, "evidence_ids", event_id)
            try:
                cls._text_list(event.get("alternatives"), "alternatives")
            except ValueError as exc:
                raise ValueError(
                    f"event {event_id} lacks valid alternatives") from exc
            if "what_would_change" in event:
                cls._text(event["what_would_change"],
                          "what_would_change")
            if "failure_modes" in event:
                cls._text_list(event["failure_modes"], "failure_modes")
            if "permissions_needed" in event:
                cls._text_list(event["permissions_needed"],
                               "permissions_needed", allow_empty=True)
            if ("provenance" in event
                    and not isinstance(event["provenance"], dict)):
                raise ValueError(f"event {event_id} has invalid provenance")
            if "bounded" in event:
                cls._validate_bounded(event["bounded"])
                if event["cost_cap"] != 0:
                    raise ValueError(
                        f"event {event_id} has a nonzero bounded cost_cap")
                if event.get("permissions_needed") != [
                        "manual_operator_execution"]:
                    raise ValueError(
                        f"event {event_id} lacks manual operator permission")
            if "experimental_design" in event:
                cls.validate_experimental_design(
                    event["experimental_design"])
        elif kind == "review":
            cls._event_text(event, "proposal_id", event_id)
            cls._event_text(event, "reviewer", event_id)
            if not isinstance(event.get("approved"), bool):
                raise ValueError(f"event {event_id} has invalid approved")
            cls._event_finite(event, "approved_budget", event_id, low=0.0)
            if ("stale_premise" in event
                    and not isinstance(event["stale_premise"], bool)):
                raise ValueError(f"event {event_id} has invalid stale_premise")
        elif kind == "result":
            cls._event_text(event, "proposal_id", event_id)
            cls._event_text(event, "metric", event_id)
            cls._event_text(event, "source_id", event_id)
            cls._event_finite(event, "metric_value", event_id,
                              low=0.0, high=1.0)
            if event.get("basis") not in cls.RESULT_BASES:
                raise ValueError(f"event {event_id} has invalid basis")
        elif kind == "outcomes":
            cls._event_text(event, "proposal_id", event_id)
            cls._event_text(event, "source_id", event_id)
            confirms = event.get("confirms_result")
            if event.get("basis") == "operator_input":
                if not isinstance(confirms, str) or not confirms.strip():
                    raise ValueError(
                        f"event {event_id} lacks a confirmed result")
            elif event.get("basis") == "reported_by_source":
                if confirms is not None:
                    raise ValueError(
                        f"event {event_id} has invalid confirmation basis")
            else:
                raise ValueError(f"event {event_id} has invalid basis")
            metrics = event.get("metrics")
            if (not isinstance(metrics, dict) or not metrics
                    or any(not isinstance(name, str) or not name.strip()
                           or not cls._json_number(value)
                           for name, value in metrics.items())):
                raise ValueError(f"event {event_id} has invalid metrics")
        elif kind == "correction":
            cls._event_text(event, "evidence_id", event_id)
            cls._event_text(event, "reason", event_id)
            cls._event_text(event, "corrected_by", event_id)
            if (event.get("replacement_claim") is not None
                    and not isinstance(event["replacement_claim"], str)):
                raise ValueError(
                    f"event {event_id} has invalid replacement_claim")
        elif kind == "reopen":
            cls._event_text(event, "proposal_id", event_id)
            cls._event_text(event, "outcome_id", event_id)
            cls._event_text(event, "trigger", event_id)
        elif kind == "artifact":
            cls._event_text(event, "proposal_id", event_id)
            cls._event_text(event, "content", event_id)
            cls._event_text(event, "request_id", event_id)
            if event.get("artifact_type") not in cls.ARTIFACT_TYPES:
                raise ValueError(f"event {event_id} has invalid artifact_type")
            if event.get("external_actions") != 0 or isinstance(
                    event.get("external_actions"), bool):
                raise ValueError(f"event {event_id} claims external actions")
        elif kind == "artifact_review":
            cls._event_text(event, "artifact_id", event_id)
            cls._event_text(event, "reviewer", event_id)
            if not isinstance(event.get("approved"), bool):
                raise ValueError(f"event {event_id} has invalid approved")
            if event.get("external_actions") != 0 or isinstance(
                    event.get("external_actions"), bool):
                raise ValueError(f"event {event_id} claims external actions")

        basis = event.get("basis")
        if kind in cls.OPERATOR_INPUT_KINDS and basis != "operator_input":
            raise ValueError(f"event {event_id} has invalid basis")
        if kind in cls.DRAFT_KINDS and basis != "draft":
            raise ValueError(f"event {event_id} has invalid basis")

    @classmethod
    def _validated_event_fields(cls, event: dict) -> dict:
        kind = event.get("kind")
        event_id = event.get("id")
        event_hash = event.get("hash")
        if (kind not in cls.EVENT_KINDS
                or not isinstance(event_id, str) or not event_id.strip()
                or not isinstance(event_hash, str) or not event_hash.strip()):
            raise ValueError("ledger event lacks typed kind/id/hash")
        expected_id = cls._hash(
            {k: v for k, v in event.items()
             if k not in ("hash", "id")})[:16]
        if event_id != expected_id:
            raise ValueError(f"event {event_id} has inconsistent id")
        cls._validated_kind_fields(event, kind, event_id)
        source_id = event.get("source_id")
        if source_id is not None and (
                not isinstance(source_id, str) or not source_id.strip()):
            raise ValueError(f"event {event_id} has malformed source_id")
        if kind in cls.SOURCE_REQUIRED_KINDS and not source_id:
            raise ValueError(f"event {event_id} lacks source_id")
        created = cls._ts(event.get("created_at"), "created_at")
        if created is None:
            raise ValueError(f"event {event_id} lacks created_at")
        cls._past_time(created, "event created_at")
        if kind in cls.SOURCE_REQUIRED_KINDS:
            observed_day = cls._iso_date(event.get("observed_at"), "observed_at")
            known_day = cls._iso_date(event.get("known_at"), "known_at")
            if observed_day is None or known_day is None:
                raise ValueError(
                    f"event {event_id} lacks observed_at/known_at")
            if observed_day > known_day or known_day > date.today():
                raise ValueError(
                    f"event {event_id} has invalid observed/known dates")
            observed = cls._date_ts(event.get("observed_at"), "observed_at")
            known = cls._date_ts(event.get("known_at"), "known_at")
        else:
            observed = cls._ts(event.get("observed_at"), "observed_at")
            known = cls._ts(event.get("known_at"), "known_at")
        observed = created if observed is None else observed
        known = created if known is None else known
        cls._past_time(observed, "artifact observed_at")
        cls._past_time(known, "report known_at")
        confidence = event.get("confidence", 0.0)
        if (not cls._json_number(confidence)
                or not 0 <= confidence <= 1):
            raise ValueError(f"event {event_id} has invalid confidence")
        return {"kind": kind, "id": event_id, "hash": event_hash,
                "source_id": source_id, "created_at": created,
                "observed_at": observed, "known_at": known,
                "confidence": confidence}

    @classmethod
    def _validate_relationships(cls, events: list[dict]) -> None:
        evidence: dict[str, dict] = {}
        proposals: dict[str, dict] = {}
        reviews: dict[str, dict] = {}
        results: dict[str, dict] = {}
        outcome_records: dict[str, dict] = {}
        artifacts: dict[str, dict] = {}
        artifact_reviews: set[str] = set()
        request_ids: set[str] = set()
        positions: dict[str, int] = {}
        corrections: list[tuple[str, int]] = []

        for index, event in enumerate(events):
            kind, event_id = event["kind"], event["id"]
            positions[event_id] = index
            if kind == "evidence":
                evidence[event_id] = event
            elif kind == "proposal":
                missing = [eid for eid in event["evidence_ids"]
                           if eid not in evidence]
                if missing:
                    raise ValueError(
                        f"proposal {event_id} cites missing evidence {missing}")
                proposals[event_id] = event
            elif kind == "review":
                proposal = proposals.get(event["proposal_id"])
                if proposal is None:
                    raise ValueError(
                        f"review {event_id} cites missing proposal")
                if event["proposal_id"] in reviews:
                    raise ValueError(
                        f"proposal {event['proposal_id']} has duplicate reviews")
                if (event["approved"] and
                        event["approved_budget"] > proposal["cost_cap"]):
                    raise ValueError(
                        f"review {event_id} approves budget above cap")
                if not event["approved"] and event["approved_budget"] != 0:
                    raise ValueError(
                        f"review {event_id} rejects with a nonzero budget")
                stale = any(
                    corrected_id in proposal["evidence_ids"]
                    and positions[event["proposal_id"]] < correction_index < index
                    for corrected_id, correction_index in corrections)
                if event.get("stale_premise", False) != stale:
                    raise ValueError(
                        f"review {event_id} has inconsistent stale_premise")
                reviews[event["proposal_id"]] = event
            elif kind == "result":
                proposal = proposals.get(event["proposal_id"])
                review = reviews.get(event["proposal_id"])
                if proposal is None:
                    raise ValueError(
                        f"result {event_id} cites missing proposal")
                if event["proposal_id"] in results:
                    raise ValueError(
                        f"proposal {event['proposal_id']} has duplicate results")
                if review is None or not review["approved"]:
                    raise ValueError(
                        f"result {event_id} has no approved review")
                if event["metric"] != proposal["metric"]:
                    raise ValueError(
                        f"result {event_id} metric does not match proposal")
                result_day = cls._iso_date(
                    event["observed_at"], "observed_at")
                proposal_day = cls._iso_date(
                    proposal["created_at"][:10], "proposal created_at")
                if result_day < proposal_day:
                    raise ValueError(
                        f"result {event_id} predates its proposal")
                results[event["proposal_id"]] = event
                outcome_records[event_id] = event
            elif kind == "outcomes":
                proposal = proposals.get(event["proposal_id"])
                review = reviews.get(event["proposal_id"])
                if proposal is None or review is None or not review["approved"]:
                    raise ValueError(
                        f"outcomes {event_id} has no approved proposal")
                outcome_day = cls._iso_date(
                    event["observed_at"], "observed_at")
                proposal_day = cls._iso_date(
                    proposal["created_at"][:10], "proposal created_at")
                if outcome_day < proposal_day:
                    raise ValueError(
                        f"outcomes {event_id} predates its proposal")
                confirms = event.get("confirms_result")
                if confirms is not None:
                    confirmed = outcome_records.get(confirms)
                    if confirmed is None or confirmed.get("kind") != "result":
                        raise ValueError(
                            f"outcomes {event_id} confirms a missing result")
                    if confirmed["proposal_id"] != event["proposal_id"]:
                        raise ValueError(
                            f"outcomes {event_id} confirms a different proposal")
                    if any(existing.get("confirms_result") == confirms
                           for existing in outcome_records.values()
                           if existing.get("kind") == "outcomes"):
                        raise ValueError(
                            f"result {confirms} has duplicate confirmations")
                    metric = confirmed["metric"]
                    expected = {metric: confirmed["metric_value"]}
                    if event["metrics"] != expected:
                        raise ValueError(
                            f"outcomes {event_id} does not match its result")
                    result_day = cls._iso_date(
                        confirmed["observed_at"], "result observed_at")
                    if outcome_day < result_day:
                        raise ValueError(
                            f"outcomes {event_id} predates its result")
                outcome_records[event_id] = event
            elif kind == "correction":
                if event["evidence_id"] not in evidence:
                    raise ValueError(
                        f"correction {event_id} cites missing evidence")
                corrections.append((event["evidence_id"], index))
            elif kind == "reopen":
                outcome = outcome_records.get(event["outcome_id"])
                if event["proposal_id"] not in proposals or outcome is None:
                    raise ValueError(
                        f"reopen {event_id} cites missing proposal/outcome")
                if outcome["proposal_id"] != event["proposal_id"]:
                    raise ValueError(
                        f"reopen {event_id} links a different proposal")
            elif kind == "artifact":
                if event["proposal_id"] not in proposals:
                    raise ValueError(
                        f"artifact {event_id} cites missing proposal")
                if event["request_id"] in request_ids:
                    raise ValueError(
                        f"artifact {event_id} reuses request_id")
                request_ids.add(event["request_id"])
                artifacts[event_id] = event
            elif kind == "artifact_review":
                if event["artifact_id"] not in artifacts:
                    raise ValueError(
                        f"artifact_review {event_id} cites missing artifact")
                if event["artifact_id"] in artifact_reviews:
                    raise ValueError(
                        f"artifact {event['artifact_id']} has duplicate reviews")
                artifact_reviews.add(event["artifact_id"])

    @classmethod
    def _validate_semantics(cls, events: list[dict]) -> list[dict]:
        rows = [cls._validated_event_fields(event) for event in events]
        ids = [row["id"] for row in rows]
        hashes = [row["hash"] for row in rows]
        if len(set(ids)) != len(ids):
            raise ValueError("ledger contains duplicate event ids")
        if len(set(hashes)) != len(hashes):
            raise ValueError("ledger contains duplicate event hashes")
        if any(rows[index]["created_at"] < rows[index - 1]["created_at"]
               for index in range(1, len(rows))):
            raise ValueError("ledger created_at is not append ordered")
        cls._validate_relationships(events)
        return rows

    def _append(self, kind: str, **payload) -> dict:
        if kind not in self.EVENT_KINDS:
            raise ValueError("unsupported venture event kind")
        reserved = {"kind", "created_at", "previous_hash", "id", "hash"}
        if reserved.intersection(payload):
            raise ValueError("venture event payload cannot override signed fields")
        event = {"kind": kind, "created_at": datetime.fromtimestamp(
            time.time(), timezone.utc).isoformat(),
            "previous_hash": self._events[-1]["hash"] if self._events else None,
            **copy.deepcopy(payload)}
        created_at = self._ts(event["created_at"], "created_at")
        if self._events and created_at < self._ts(
                self._events[-1]["created_at"], "created_at"):
            raise ValueError("venture created_at must be append ordered")
        event["hash"] = self._hash(event)
        event["id"] = event["hash"][:16]
        event["hash"] = self._hash({k: v for k, v in event.items() if k != "hash"})
        line = json.dumps(event, sort_keys=True, allow_nan=False) + "\n"
        with file_lock(self.path):
            if file_snapshot(self.path) != self._snap:
                raise ValueError(
                    "venture ledger changed on disk since open — reopen "
                    "before appending")
            created = self._snap is None
            with open(self.path, "a", encoding="utf-8", newline="") as f:
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
            if created:
                fsync_dir(os.path.dirname(self.path))
            self._snap = (self._snap or b"") + line.encode("utf-8")
            self._events.append(event)
        return copy.deepcopy(event)

    def _find(self, event_id: str, kind: str) -> dict:
        self._text(event_id, f"{kind} id")
        event = next((e for e in self._events if e["id"] == event_id
                      and e["kind"] == kind), None)
        if event is None:
            raise ValueError(f"unknown {kind}: {event_id}")
        return copy.deepcopy(event)

    def add_evidence(self, claim: str, source_id: str, observed_at: str,
                     known_at: str, basis: str, fields: dict | None = None) -> dict:
        self._text(claim, "claim")
        self._text(source_id, "source_id")
        if basis not in self.EVIDENCE_BASIS:
            raise ValueError("evidence needs a claim, source, and valid basis")
        if fields is not None and not isinstance(fields, dict):
            raise ValueError("evidence fields must be an object")
        self._dates(observed_at, known_at)
        for name, entry in (fields or {}).items():
            self._text(name, "evidence field name")
            if not isinstance(entry, dict):
                raise ValueError("each evidence field needs provenance")
            if not all(k in entry for k in ("value", "basis", "known_at",
                                             "source_id")):
                raise ValueError("each evidence field needs provenance")
            if entry["basis"] not in self.EVIDENCE_BASIS:
                raise ValueError("invalid field provenance")
            self._text(entry["source_id"], "field source_id")
            value = entry["value"]
            if (isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and not self._json_number(value)):
                raise ValueError("evidence field value must be "
                                 "finite — NaN/inf is a corrupted "
                                 "measurement, not a value")
            self._dates(observed_at, entry["known_at"])
        return self._append("evidence", claim=claim, source_id=source_id,
                            observed_at=observed_at, known_at=known_at,
                            basis=basis, fields=fields or {})

    def draft_bounded_experiment(self, hypothesis: str, metric: str,
                                 predicted_value: float,
                                 baseline: str, capacity_limit: str,
                                 stop_rule: str, alternatives: list,
                                 evidence_ids: list,
                                 what_would_change: str,
                                 failure_modes: list,
                                 consent_ref: str,
                                 provenance: dict | None = None,
                                 experimental_design: dict | None = None) -> dict:
        """The consent-gated pilot contract: a manually operated,
        zero-spend experiment may only be drafted with a declared
        baseline, a capacity limit, a stop rule AND a consent
        reference. cost_cap is forced to 0 — it is zero-spend by
        construction, not by promise. permissions record only that a
        human performs it."""
        bounded = self._validate_bounded({
            "baseline": baseline,
            "capacity_limit": capacity_limit,
            "zero_spend": True,
            "consent_ref": consent_ref})
        return self.draft_experiment(
            hypothesis, metric, predicted_value, 0.0, stop_rule,
            alternatives, evidence_ids,
            what_would_change=what_would_change,
            failure_modes=failure_modes,
            permissions_needed=["manual_operator_execution"],
            provenance=provenance,
            bounded=bounded,
            experimental_design=experimental_design)

    def record_outcomes(self, proposal_id: str, metrics: dict,
                        source_id: str, observed_at: str,
                        known_at: str) -> dict:
        """Delayed-outcome record: the honest measurement is not the
        first reply but downstream results — bookings, cancellations,
        complaints, owner minutes. Each metric lands with its own
        provenance rather than collapsing to one number."""
        proposal = self._find(proposal_id, "proposal")
        reviews = [e for e in self._events if e["kind"] == "review"
                   and e["proposal_id"] == proposal_id and e["approved"]]
        self._dates(observed_at, known_at)
        self._text(source_id, "source_id")
        if (not isinstance(metrics, dict) or not metrics
                or any(not isinstance(name, str) or not name.strip()
                       or not self._json_number(value)
                       for name, value in metrics.items())):
            raise ValueError("outcomes need named finite numeric metrics")
        proposal_day = self._iso_date(
            proposal["created_at"][:10], "proposal created_at")
        if (not reviews
                or self._iso_date(observed_at, "observed_at") < proposal_day):
            raise ValueError("outcomes need prior approval and new dated evidence")
        return self._append("outcomes", proposal_id=proposal_id,
                            metrics=dict(metrics), observed_at=observed_at,
                            known_at=known_at, source_id=source_id,
                            basis="reported_by_source")

    def reopen_on_outcome(self, proposal_id: str, outcome_id: str,
                          trigger: str, detail: str = "") -> dict:
        """A delayed outcome (refund, cancellation, complaint, miss)
        can invalidate a *committed* decision. Reopen re-queues the
        proposal for review rather than letting the stale verdict
        stand — the original records stay; a reopen event links the
        outcome that triggered it. `outcome_id` may name an `outcomes`
        event or a `result` event: a preregistered metric that lands
        far from its prediction is a delayed outcome too."""
        self._find(proposal_id, "proposal")
        self._text(outcome_id, "outcome_id")
        out = next((e for e in self._events if e["id"] == outcome_id
                    and e["kind"] in ("outcomes", "result")), None)
        if out is None:
            raise ValueError(f"unknown outcome: {outcome_id}")
        if out["proposal_id"] != proposal_id:
            raise ValueError("outcome does not belong to that proposal")
        self._text(trigger, "trigger")
        if not isinstance(detail, str):
            raise ValueError("detail must be text")
        return self._append("reopen", proposal_id=proposal_id,
                            outcome_id=outcome_id, trigger=trigger,
                            detail=detail)

    def is_reopened(self, proposal_id: str) -> bool:
        """Persisted state: a reopen event exists in the ledger —
        survives process reload; a mutable flag would not."""
        return any(e["kind"] == "reopen"
                   and e["proposal_id"] == proposal_id
                   for e in self._events)

    HARM_OUTCOME_METRICS = ("refund", "cancellation", "complaint",
                            "churn")

    @staticmethod
    def _parse_falsifier(text: "str | None") -> "dict | None":
        """Mechanical parse of a declared `what_would_change` falsifier.

        Only two grammars are recognized — anything else returns None
        and the text is surfaced verbatim for the operator:
          "<metric> below|above|under|over <x>"   (e.g. 'reply_rate
              below 0.05' -> crossed when realized < 0.05)
          "(fewer|less) than <n> in <d>"          (e.g. 'fewer than
              1 in 4 owners report ...' -> crossed when realized < n/d)
        """
        import re
        if not text:
            return None
        t = text.lower()
        m = re.search(r"(\w[\w-]*)\s+(?:is\s+|be\s+)?"
                      r"(below|above|under|over)\s+(\d*\.?\d+)", t)
        if m:
            direction = ("below" if m.group(2) in ("below", "under")
                         else "above")
            return {"expr": m.group(0), "metric_ref": m.group(1),
                    "direction": direction,
                    "threshold": float(m.group(3))}
        m = re.search(r"(?:fewer|less) than\s+(\d*\.?\d+)\s*in\s*(\d+)",
                      t)
        if m:
            n, d = float(m.group(1)), float(m.group(2))
            if d:
                return {"expr": m.group(0), "metric_ref": None,
                        "direction": "below", "threshold": n / d}
        return None

    def outcome_review(self, confirm_tol: float = 0.10,
                       miss_tol: float = 0.25,
                       pending_window_days: int = 14,
                       today: "date | None" = None) -> dict:
        """Outcome-side control, read-only: pair every proposal with its
        review/result/outcomes and produce typed attribution plus the
        reopen recommendations a sleep cycle should surface.

        Lifecycle per proposal:
          drafted -> approved/rejected -> closed (result) / reopened
        Attribution for closed proposals:
          band = confirmed | off_target | miss   (vs confirm_tol/miss_tol)
          premise_bases = basis mix of the premise evidence AFTER
          corrections; corrected_premise flags evidence superseded
          after drafting (the premise the approval actually saw).
        Reopen recommendations (deterministic triggers):
          harm_outcome:<metric>  - an `outcomes` event carries a
                                 nonzero harm metric (refund/
                                 cancellation/complaint/churn)
          prediction_miss        - |realized - predicted| >= miss_tol
        Nothing is appended here; `reopen_on_outcome` remains the only
        writer. `today` is injectable for deterministic tests."""
        today = today or date.today()
        proposals = [e for e in self._events if e["kind"] == "proposal"]
        out, recs, pending = [], [], []
        agg = {"confirmed": 0, "off_target": 0, "miss": 0}
        errors = []
        for p in proposals:
            pid = p["id"]
            reviews = [e for e in self._events if e["kind"] == "review"
                       and e["proposal_id"] == pid]
            approved = any(r["approved"] for r in reviews)
            result = next((e for e in self._events
                           if e["kind"] == "result"
                           and e["proposal_id"] == pid), None)
            outcomes = [e for e in self._events
                        if e["kind"] == "outcomes"
                        and e["proposal_id"] == pid]
            artifacts = [e["id"] for e in self._events
                         if e["kind"] == "artifact"
                         and e["proposal_id"] == pid]
            reopened = self.is_reopened(pid)
            state = ("reopened" if reopened else
                     "closed" if result else
                     "approved_pending" if approved else
                     "rejected" if reviews else "drafted")
            row = {"id": pid, "metric": p["metric"],
                   "predicted_value": p["predicted_value"],
                   "state": state, "approved": approved,
                   "reopened": reopened, "artifacts": artifacts,
                   "created_at": p["created_at"]}
            premise = [self._live_evidence(eid)
                       for eid in p["evidence_ids"]]
            row["premise_bases"] = {
                b: sum(1 for e in premise if e["basis"] == b)
                for b in self.EVIDENCE_BASIS
                if any(e["basis"] == b for e in premise)}
            row["corrected_premise"] = any(
                e.get("corrected") for e in premise)
            row["what_would_change"] = p.get("what_would_change")
            falsifier = self._parse_falsifier(p.get("what_would_change"))
            row["falsifier_check"] = falsifier
            if state == "approved_pending":
                days_open = (today - date.fromisoformat(
                    p["created_at"][:10])).days
                pending.append({
                    "proposal_id": pid, "metric": p["metric"],
                    "days_open": days_open,
                    "overdue": days_open >= pending_window_days,
                    "stop_rule": p["stop_rule"]})
            if result:
                err = round(result["metric_value"]
                            - p["predicted_value"], 6)
                errors.append(err)
                band = ("confirmed" if abs(err) <= confirm_tol
                        else "miss" if abs(err) >= miss_tol
                        else "off_target")
                agg[band] += 1
                row.update(result_id=result["id"],
                           realized=result["metric_value"], error=err,
                           band=band,
                           days_to_result=(date.fromisoformat(
                               result["observed_at"]) -
                               date.fromisoformat(
                                   p["created_at"][:10])).days)
                crossed = None
                if falsifier is not None:
                    thr = falsifier["threshold"]
                    crossed = (result["metric_value"] < thr
                               if falsifier["direction"] == "below"
                               else result["metric_value"] > thr)
                    row["falsifier_check"] = {**falsifier,
                                              "crossed": crossed}
                if crossed and not reopened:
                    recs.append({"kind": "reopen",
                                 "proposal_id": pid,
                                 "outcome_id": result["id"],
                                 "trigger": "falsifier_crossed",
                                 "reason": f"realized "
                                           f"{result['metric_value']} "
                                           f"crossed declared falsifier "
                                           f"'{falsifier['expr']}'"})
                elif band == "miss" and not reopened:
                    recs.append({"kind": "reopen",
                                 "proposal_id": pid,
                                 "outcome_id": result["id"],
                                 "trigger": "prediction_miss",
                                 "reason": f"|err| {abs(err):.2f} "
                                           f">= {miss_tol}"})
            if not reopened:
                for o in outcomes:
                    hit = next(
                        ((m, v) for m, v in o["metrics"].items()
                         if v > 0 and m.rstrip("s") in
                         self.HARM_OUTCOME_METRICS), None)
                    if hit:
                        m, v = hit
                        recs.append({"kind": "reopen",
                                     "proposal_id": pid,
                                     "outcome_id": o["id"],
                                     "trigger": "harm_outcome:"
                                                + m.rstrip("s"),
                                     "reason": f"{m}={v}"})
            out.append(row)
        return {"protocol": "outcome-loop-v1",
                "venture_id": self.venture_id,
                "constants": {"confirm_tol": confirm_tol,
                              "miss_tol": miss_tol,
                              "pending_window_days":
                                  pending_window_days,
                              "harm_metrics":
                                  list(self.HARM_OUTCOME_METRICS)},
                "proposals": out,
                "reopen_recommendations": recs,
                "awaiting_outcome": pending,
                "calibration": {
                    "closed": len(errors),
                    "mean_signed_error": round(
                        sum(errors) / len(errors), 6) if errors
                        else None,
                    "mean_abs_error": round(
                        sum(abs(e) for e in errors) / len(errors), 6)
                        if errors else None,
                    **agg},
                "external_actions": 0}

    def correct_evidence(self, evidence_id: str, reason: str,
                         replacement_claim: str | None = None,
                         corrected_by: str = "operator") -> dict:
        """Supersede a mistaken assumption without rewriting history —
        Gate 1 requires the operator to be able to correct evidence.
        The original stays in the chain; downstream reads take the
        newest correction."""
        self._find(evidence_id, "evidence")
        self._text(reason, "reason")
        self._text(corrected_by, "corrected_by")
        if replacement_claim is not None:
            self._text(replacement_claim, "replacement_claim")
        return self._append("correction", evidence_id=evidence_id,
                            reason=reason,
                            replacement_claim=replacement_claim,
                            corrected_by=corrected_by,
                            basis="operator_input")

    def _live_evidence(self, evidence_id: str) -> dict:
        """The evidence event plus its newest correction, if any."""
        e = dict(self._find(evidence_id, "evidence"))
        for ev in self._events:
            if (ev["kind"] == "correction"
                    and ev["evidence_id"] == evidence_id):
                e["corrected"] = True
                e["correction_reason"] = ev["reason"]
                e["corrected_by"] = ev["corrected_by"]
                if ev["replacement_claim"] is not None:
                    e["claim"] = ev["replacement_claim"]
        return e

    def draft_experiment(self, hypothesis: str, metric: str,
                         predicted_value: float, cost_cap: float,
                         stop_rule: str, alternatives: list,
                         evidence_ids: list,
                         what_would_change: str | None = None,
                         failure_modes: list | None = None,
                         permissions_needed: list | None = None,
                         provenance: dict | None = None,
                         *, allow_simulated_evidence: bool = False,
                         bounded: dict | None = None,
                         experimental_design: dict | None = None) -> dict:
        self._text(hypothesis, "hypothesis")
        self._text(metric, "metric")
        self._text(stop_rule, "stop_rule")
        self._finite_number(predicted_value, "predicted_value",
                            low=0.0, high=1.0)
        self._finite_number(cost_cap, "cost_cap", low=0.0)
        self._text_list(alternatives, "alternatives")
        self._text_list(evidence_ids, "evidence_ids")
        self._text(what_would_change, "what_would_change")
        self._text_list(failure_modes, "failure_modes")
        if permissions_needed is None:
            raise ValueError("permissions_needed must be explicit")
        self._text_list(permissions_needed, "permissions_needed",
                        allow_empty=True)
        if provenance is not None and not isinstance(provenance, dict):
            raise ValueError("provenance must be a dict, e.g. "
                             "{'sources': ['founder_tick', ...]}")
        if bounded is not None:
            self._validate_bounded(bounded)
            if cost_cap != 0:
                raise ValueError("bounded experiment must have zero cost_cap")
            if permissions_needed != ["manual_operator_execution"]:
                raise ValueError(
                    "bounded experiment requires manual_operator_execution")
        if experimental_design is not None:
            experimental_design = self.validate_experimental_design(
                experimental_design)
        if not isinstance(allow_simulated_evidence, bool):
            raise ValueError("allow_simulated_evidence must be explicit boolean")
        evidence = [self._find(e, "evidence") for e in evidence_ids]
        empirical = any(e["basis"] in ("observed", "reported_by_source")
                        for e in evidence)
        if not empirical and not allow_simulated_evidence:
            raise ValueError("simulated evidence cannot be the sole basis")
        payload = {"hypothesis": hypothesis, "metric": metric,
                   "predicted_value": predicted_value, "cost_cap": cost_cap,
                   "stop_rule": stop_rule, "alternatives": alternatives,
                   "evidence_ids": evidence_ids,
                   "what_would_change": what_would_change,
                   "failure_modes": failure_modes,
                   "permissions_needed": permissions_needed,
                   "basis": "draft"}
        if bounded is not None:
            payload["bounded"] = bounded
        if experimental_design is not None:
            payload["experimental_design"] = experimental_design
        if provenance is not None:
            # which spine arm(s) recommended this proposal — the
            # outcome-attribution link; absent on operator-drafted
            # proposals (existing ledgers have no such key).
            payload["provenance"] = provenance
        return self._append("proposal", **payload)

    def review_experiment(self, proposal_id: str, reviewer: str,
                          approve: bool, approved_budget: float = 0.0,
                          acknowledge_stale: bool = False) -> dict:
        proposal = self._find(proposal_id, "proposal")
        self._text(reviewer, "reviewer")
        self._finite_number(approved_budget, "approved_budget", low=0.0)
        if (not isinstance(approve, bool)
                or approved_budget > proposal["cost_cap"]
                or (not approve and approved_budget != 0)
                or any(e["kind"] == "review" and e["proposal_id"] == proposal_id
                       for e in self._events)):
            raise ValueError("review requires an operator and a valid budget")
        # premise staleness: evidence corrected AFTER the proposal was
        # drafted means the operator would be approving a premise the
        # system already knows is wrong — surface it, don't hide it.
        # Ledger position decides "after", not created_at: wall-clock
        # resolution (~15ms on some timers) can give two events the same
        # timestamp, while the append order is the chain of record.
        prop_pos = next(i for i, e in enumerate(self._events)
                        if e["id"] == proposal_id)
        stale = [c["id"] for eid in proposal["evidence_ids"]
                 for c in self._events[prop_pos + 1:]
                 if c["kind"] == "correction"
                 and c["evidence_id"] == eid]
        if stale and not acknowledge_stale:
            raise PermissionError(
                f"proposal {proposal_id} is stale: {len(stale)} premise "
                f"evidence item(s) corrected after drafting "
                f"({stale}) — re-read the brief and pass "
                "acknowledge_stale=True only if the correction "
                "doesn't change the decision")
        return self._append("review", proposal_id=proposal_id,
                            reviewer=reviewer, approved=approve,
                            approved_budget=approved_budget,
                            stale_premise=bool(stale),
                            basis="operator_input")

    def record_result(self, proposal_id: str, metric_value: float,
                      source_id: str, observed_at: str, known_at: str,
                      *, basis: str = "reported_by_source") -> dict:
        proposal = self._find(proposal_id, "proposal")
        reviews = [e for e in self._events if e["kind"] == "review"
                   and e["proposal_id"] == proposal_id and e["approved"]]
        if basis not in {"observed", "reported_by_source", "inferred",
                         "simulated", "proxy"}:
            raise ValueError("result basis must describe a realized or proxy measurement")
        self._dates(observed_at, known_at)
        self._text(source_id, "source_id")
        self._finite_number(metric_value, "metric_value", low=0.0, high=1.0)
        if (not reviews
                or self._iso_date(observed_at, "observed_at") <
                self._iso_date(proposal["created_at"][:10],
                               "proposal created_at")
                or any(e["kind"] == "result" and e["proposal_id"] == proposal_id
                       for e in self._events)):
            raise ValueError("result requires prior approval and new dated evidence")
        return self._append("result", proposal_id=proposal_id,
                            metric=proposal["metric"], metric_value=metric_value,
                            observed_at=observed_at, known_at=known_at,
                            source_id=source_id, basis=basis)

    def confirm_result(self, result_id: str, confirmed_by: str,
                       *, observed_at: str | None = None,
                       known_at: str | None = None) -> dict:
        """Operator confirmation of an attributed outcome.

        A measured ``result`` keeps the basis it was recorded with
        (simulated for synthetic fixtures, reported_by_source for real
        feeds). Only when the operator attests the realized value does it
        enter the validated outcome stream — as a separate append-only
        ``outcomes`` event with basis ``operator_input`` linked to the
        result via ``confirms_result``. The original record is never
        mutated or re-based.
        """
        result = self._find(result_id, "result")
        if not isinstance(confirmed_by, str) or not confirmed_by.strip():
            raise ValueError("confirmation requires an operator identity")
        value = result["metric_value"]
        if (not isinstance(value, (int, float)) or isinstance(value, bool)
                or not math.isfinite(value)):
            raise ValueError("cannot confirm a non-finite outcome")
        if any(e["kind"] == "outcomes"
               and e.get("confirms_result") == result_id
               for e in self._events):
            raise ValueError("result already confirmed")
        observed_at = observed_at or result["observed_at"]
        known_at = known_at or date.today().isoformat()
        self._dates(observed_at, known_at)
        if self._iso_date(observed_at, "observed_at") < self._iso_date(
                result["observed_at"], "result observed_at"):
            raise ValueError("confirmation cannot predate the result")
        return self._append(
            "outcomes", proposal_id=result["proposal_id"],
            metrics={result["metric"]: value},
            observed_at=observed_at, known_at=known_at,
            source_id=f"operator-confirm:{result_id}:{confirmed_by.strip()}",
            basis="operator_input", confirms_result=result_id)

    def draft_artifact(self, proposal_id: str, kind: str,
                       content: str, request_id: str) -> dict:
        self._find(proposal_id, "proposal")
        if kind not in self.ARTIFACT_TYPES:
            raise ValueError("artifact needs a supported type, text and request id")
        self._text(content, "content")
        self._text(request_id, "request_id")
        prior = next((e for e in self._events if e["kind"] == "artifact"
                      and e["request_id"] == request_id), None)
        if prior:
            if (prior["proposal_id"], prior["artifact_type"], prior["content"]) != (
                    proposal_id, kind, content):
                raise ValueError("idempotency key already used for another draft")
            return copy.deepcopy(prior)
        return self._append("artifact", proposal_id=proposal_id,
                            artifact_type=kind, content=content,
                            request_id=request_id, basis="draft",
                            external_actions=0)

    def review_artifact(self, artifact_id: str, reviewer: str,
                        approve: bool) -> dict:
        self._find(artifact_id, "artifact")
        self._text(reviewer, "reviewer")
        if (not isinstance(approve, bool)
                or any(e["kind"] == "artifact_review"
                       and e["artifact_id"] == artifact_id for e in self._events)):
            raise ValueError("artifact needs one explicit operator review")
        return self._append("artifact_review", artifact_id=artifact_id,
                            reviewer=reviewer, approved=approve,
                            basis="operator_input", external_actions=0)

    def decision_brief(self, proposal_id: str, cash: float | None = None,
                       monthly_burn: float | None = None,
                       simulated: dict | None = None) -> dict:
        """Operator-facing brief. `simulated` may carry the sandbox's
        world-model output (certificate dict or scenario list) -- it is
        REQUIRED to carry basis="simulated" and ground_truth=False or the
        brief refuses it. The venture log and the model live in separate
        modules by design; this is the one seam where simulated evidence
        is allowed in, explicitly labeled."""
        proposal = self._find(proposal_id, "proposal")
        if cash is not None:
            self._finite_number(cash, "cash", low=0.0)
        if monthly_burn is not None:
            self._finite_number(monthly_burn, "monthly_burn", low=0.0)
        sim_scen, unc = [], None
        if simulated is not None:
            if (not isinstance(simulated, dict)
                    or simulated.get("basis") != "simulated"
                    or simulated.get("ground_truth", True)):
                raise ValueError(
                    "simulated payload must carry simulated provenance")
            sim_scen = [simulated]
            unc = simulated.get("uncertainty")
        evidence = [self._live_evidence(e) for e in proposal["evidence_ids"]]
        runway = (cash / monthly_burn if cash is not None
                  and monthly_burn is not None and monthly_burn > 0 else None)
        return {"venture_id": self.venture_id,
                "business_type": self.business_type,
                "proposal_id": proposal_id, "hypothesis": proposal["hypothesis"],
                "metric": proposal["metric"],
                "predicted_value": proposal["predicted_value"],
                "cost_cap": proposal["cost_cap"], "runway_months": runway,
                "alternatives": proposal["alternatives"],
                "stop_rule": proposal["stop_rule"],
                "what_would_change": proposal.get("what_would_change"),
                "failure_modes": proposal.get("failure_modes", []),
                "permissions_needed": proposal.get(
                    "permissions_needed", []),
                "evidence": [{"id": e["id"], "claim": e["claim"],
                              "corrected": e.get("corrected", False),
                              "source_id": e["source_id"],
                              "known_at": e["known_at"], "basis": e["basis"]}
                             for e in evidence],
                "uncertainty": unc, "simulated_scenarios": sim_scen,
                "basis": "draft", "ground_truth": False,
                "needs_operator_approval": True,
                "external_actions": 0}

    def report(self) -> dict:
        proposals = [e for e in self._events if e["kind"] == "proposal"]
        results = {e["proposal_id"]: e for e in self._events
                   if e["kind"] == "result"}
        return {"venture_id": self.venture_id,
                "business_type": self.business_type,
                "experiments_drafted": len(proposals),
                "experiments_with_results": len(results),
                "prediction_errors": {
                    p["id"]: round(results[p["id"]]["metric_value"]
                                   - p["predicted_value"], 6)
                    for p in proposals if p["id"] in results},
                "basis": "mixed", "external_actions": 0}
