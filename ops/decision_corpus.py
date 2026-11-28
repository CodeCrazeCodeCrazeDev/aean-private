"""decision-corpus-v1 — read-only count of real dated founder decisions.

Scans venture JSONL ledgers and counts preregistered decisions that
carry a measured outcome, for the S6 AI-qualification gate (>=500
decisions across >=20 ventures before any learned arm is even
eligible for evaluation). A "decision" is a proposal event; it has an
outcome when a ``result`` or ``outcomes`` event for the same
proposal_id exists with ``known_at``/``observed_at`` not before the
proposal's ``created_at`` (time-safe: future-dated or pre-proposal
outcomes are counted as ordering violations, not outcomes).

Excluded: demo/synthetic ventures and any record whose basis is
``simulated``/``counterfactual``. Read-only; writes nothing.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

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
            return datetime.fromisoformat(
                value.replace("Z", "+00:00")).date()
        except ValueError:
            return None


def _events(path: Path) -> list[dict]:
    out = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return out


def _venture_excluded(name: str) -> bool:
    return any(name == ex or name.startswith(ex + "-")
               for ex in EXCLUDE_VENTURES)


def _separation_hours(prop: dict, outcome: dict):
    """Hours between proposal creation and outcome observation —
    same logic as calibration-v1. None when either side is absent."""
    from datetime import datetime, timezone

    def _parse(value):
        if not value:
            return None
        try:
            text = str(value)
            if "T" in text:
                return datetime.fromisoformat(
                    text.replace("Z", "+00:00"))
            return datetime.fromisoformat(text[:10]).replace(
                tzinfo=timezone.utc)
        except ValueError:
            return None

    pred = _parse(prop.get("created_at"))
    obs = (_parse(outcome.get("observed_at"))
           or _parse(outcome.get("created_at"))
           or _parse(outcome.get("known_at")))
    if pred is None or obs is None:
        return None
    if pred.tzinfo is None:
        pred = pred.replace(tzinfo=timezone.utc)
    if obs.tzinfo is None:
        obs = obs.replace(tzinfo=timezone.utc)
    return (obs - pred).total_seconds() / 3600.0


def collect(ventures_dir: str | Path,
            *, exclude: tuple = EXCLUDE_VENTURES) -> dict:
    """Count decisions and decisions-with-outcomes across ledgers."""
    root = Path(ventures_dir)
    per_venture: dict[str, dict] = {}
    excluded: list[str] = []
    ordering_violations = 0
    simulated_records = 0
    forward_window = 0
    same_day = 0

    for path in sorted(root.glob("*.jsonl")):
        name = path.stem
        if _venture_excluded(name):
            excluded.append(name)
            continue
        events = _events(path)
        proposals = {e.get("id"): e for e in events
                     if e.get("kind") == "proposal"}
        by_prop: dict[str, list[dict]] = {}
        for e in events:
            pid = e.get("proposal_id")
            if pid in proposals and e.get("kind") in (
                    "result", "outcomes", "review", "reopen"):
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
                ev_day = (_day(e.get("known_at"))
                          or _day(e.get("observed_at")))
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
    total_outcomes = sum(v["decisions_with_outcomes"]
                         for v in per_venture.values())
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
            "met": (total_outcomes >= GATE_DECISIONS
                    and ventures >= GATE_VENTURES),
        },
        "per_venture": per_venture,
        "excluded_ledgers": excluded,
        "simulated_records_skipped": simulated_records,
        "ordering_violations": ordering_violations,
        "forward_window_outcomes": forward_window,
        "same_day_verification_outcomes": same_day,
        "outcome_composition_note": (
            "the gate count is declared and unchanged; the composition "
            "discloses how much of it is genuine forward prediction "
            "(>=24h proposal-to-outcome separation) versus same-day "
            "measurement verification. Only forward-window pairs are "
            "temporally valid evidence for learned-model "
            "qualification."),
        "mutates": False,
        "simulated_basis_included": False,
    }
