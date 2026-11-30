"""Tier 3: forward-tested paper decisions -- the product claim.

The protocol: the advisor issues a *dated, signed* decision record before
outcomes are knowable; the ledger scores it at 6/12/24 months against
realized data entered later. Nothing is retroactive -- the append-only
record is what makes the claim honest.

  log_decision()   -- advisor output + context + confidence -> ledger
  record_outcome() -- realized metrics for a logged decision
  score_due()      -- decisions past a scoring horizon -> scores
"""

import calendar
import hashlib
import json
import math
import time
from datetime import date, datetime, timedelta, timezone

HORIZONS_MONTHS = (6, 12, 24)

# An outcome's as_of may lag the horizon by at most this many days.
# The window runs BEFORE the horizon, never after: an observation dated
# after the horizon already contains post-horizon state (a death or
# valuation change in the gap cannot be un-mixed), which would leak
# future information into a forward test. Staleness before the horizon
# is honest, bounded, and disclosed on the score record.
OBS_STALE_DAYS = 45


def _hash(obj: dict) -> str:
    return hashlib.sha256(json.dumps(
        obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _finite_number(value) -> bool:
    return (not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value))


def _score_number(value, name: str) -> float:
    if not _finite_number(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def _entry_hash(prev_hash: str | None, rec: dict) -> str:
    """Full sha256 over the record content plus the previous link --
    same chain construction as the kernel/venture ledgers. A 'signed'
    forward test needs this or the 'append-only' claim is a convention,
    not a property."""
    return hashlib.sha256(json.dumps(
        {"prev": prev_hash, "rec": rec},
        sort_keys=True, allow_nan=False).encode()).hexdigest()


def _horizon_date(ts: float, months: int) -> date:
    start = datetime.fromtimestamp(ts, timezone.utc).date()
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return date(year, month + 1,
                min(start.day, calendar.monthrange(year, month + 1)[1]))


class DecisionLedger:
    """Append-only JSONL ledger of paper decisions and their outcomes."""

    def __init__(self, path: str = "ledger.jsonl"):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                self.records = [json.loads(l) for l in f if l.strip()]
        except FileNotFoundError:
            self.records = []

    def _append(self, rec: dict):
        body = dict(rec)
        prev = (self.records[-1].get("entry_hash")
                if self.records else None)
        rec = {**body, "prev_hash": prev,
               "entry_hash": _entry_hash(prev, body)}
        self.records.append(rec)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    def verify_chain(self) -> dict:
        """Re-walk the chain: each entry_hash must cover the record's
        content plus the previous entry_hash. Records written before
        chaining are reported as unchained, not failed."""
        prev, unchained = None, 0
        for i, r in enumerate(self.records):
            if "entry_hash" not in r:
                unchained += 1
                prev = None
                continue
            body = {k: v for k, v in r.items()
                    if k not in ("prev_hash", "entry_hash")}
            if (r["prev_hash"] != prev
                    or r["entry_hash"] != _entry_hash(prev, body)):
                return {"ok": False, "broken_at": i,
                        "unchained": unchained}
            prev = r["entry_hash"]
        return {"ok": True, "records": len(self.records),
                "unchained": unchained}

    def log_decision(self, context: dict, decision: dict,
                     confidence: float, beliefs: dict,
                     escalate: bool) -> str:
        """Freeze a decision: id + timestamp + content hash. Returns id."""
        if (not isinstance(context, dict) or not isinstance(decision, dict)
                or not isinstance(beliefs, dict)):
            raise ValueError("context, decision and beliefs must be dicts")
        if (not _finite_number(confidence)
                or not 0.0 <= confidence <= 1.0):
            raise ValueError("confidence must be a finite number in [0,1]")
        if not isinstance(escalate, bool):
            raise ValueError("escalate must be boolean")
        if ("baseline_valuation" in decision
                and not _finite_number(decision["baseline_valuation"])):
            raise ValueError("baseline_valuation must be finite")
        ts = time.time()
        rec = {"type": "decision",
               "id": _hash({"c": context, "d": decision, "t": ts}),
               "ts": ts,
               "context": context, "decision": decision,
               "confidence": confidence, "beliefs": beliefs,
               "escalated": escalate,
               "scores": {str(h): None for h in HORIZONS_MONTHS}}
        self._append(rec)
        return rec["id"]

    def record_outcome(self, decision_id: str, month: int,
                       metrics: dict) -> bool:
        """Attach dated evidence for a scoring horizon; proxies can be
        stored but cannot satisfy the forward-test score gate. The
        observation must describe state at or before the horizon
        (post-horizon as_of leaks), within OBS_STALE_DAYS of it."""
        decision = next((r for r in self.records if r.get("id") == decision_id
                         and r.get("type") == "decision"), None)
        if decision is None or month not in HORIZONS_MONTHS \
                or not isinstance(metrics, dict):
            return False
        try:
            period = date.fromisoformat(metrics["as_of"])
            known = date.fromisoformat(metrics["known_at"])
        except (KeyError, TypeError, ValueError):
            return False
        due = _horizon_date(decision["ts"], month)
        today = datetime.fromtimestamp(time.time(), timezone.utc).date()
        source = metrics.get("source")
        confirmed = metrics.get("confirmed")
        if (period > due or period < due - timedelta(days=OBS_STALE_DAYS)
                or known < period or known > today
                or not isinstance(source, str) or not source.strip()
                or metrics.get("basis") not in ("observed", "proxy")
                or (confirmed is not None
                    and not isinstance(confirmed, bool))):
            return False
        for key in ("cash", "revenue", "valuation", "valuation_proxy"):
            if key in metrics and metrics[key] is not None \
                    and not _finite_number(metrics[key]):
                return False
        if metrics.get("died") is not None \
                and not isinstance(metrics.get("died"), bool):
            return False
        if any(o["month"] == month and o["metrics"] == metrics
               for o in self._outcomes(decision_id)):
            return False
        self._append({"type": "outcome", "decision_id": decision_id,
                      "month": month, "metrics": metrics,
                      "ts": time.time()})
        return True

    def _outcomes(self, decision_id: str) -> list:
        return [r for r in self.records
                if r.get("type") == "outcome"
                and r["decision_id"] == decision_id]

    def score(self, decision: dict, outcome_metrics: dict) -> dict:
        """Score a decision at one horizon. Two separate numbers —
        multiplying value by confidence is not a calibration score, it
        just rewards underconfidence on losses:
          value: value created vs a declared 'do nothing' baseline
          brier: (confidence - survived)^2 — proper scoring rule,
                 lower is better; rewards calibrated predictions"""
        delta_v = (_score_number(outcome_metrics.get("valuation"),
                                 "outcome valuation")
                   - _score_number(decision.get("baseline_valuation"),
                                   "baseline valuation"))
        if not isinstance(outcome_metrics.get("died"), bool):
            raise ValueError("outcome died must be boolean")
        survived = float(not outcome_metrics["died"])
        conf = _score_number(decision.get("confidence"), "confidence")
        if not 0.0 <= conf <= 1.0:
            raise ValueError("confidence must be in [0,1]")
        return {"value": delta_v * survived,
                "brier": round((conf - survived) ** 2, 6)}

    def score_due(self, now_months: float | None = None) -> dict:
        """Append immutable scores only for confirmed, dated evidence
        observed at or before each elapsed calendar horizon (staleness
        bound OBS_STALE_DAYS; the gap is disclosed on the score record);
        never score synthetic proxies."""
        if now_months is not None:
            raise ValueError("calendar maturity cannot be overridden")
        scored, pending = [], 0
        today = datetime.fromtimestamp(time.time(), timezone.utc).date()
        for d in [r for r in self.records if r.get("type") == "decision"]:
            got = False
            for h in HORIZONS_MONTHS:
                due = _horizon_date(d["ts"], h)
                if any(r.get("type") == "score" and r["decision_id"] == d["id"]
                       and r["month"] == h for r in self.records):
                    continue
                if today < due:
                    continue
                valid = [o for o in self._outcomes(d["id"])
                         if o["month"] == h
                         and o["metrics"].get("basis") == "observed"
                         and o["metrics"].get("confirmed") is True
                         and _finite_number(o["metrics"].get("valuation"))
                         and type(o["metrics"].get("died")) is bool
                         and o["metrics"].get("known_at")]
                if not valid or not _finite_number(
                        d["decision"].get("baseline_valuation")):
                    continue
                outcome = min(valid, key=lambda o: o["metrics"]["known_at"])
                obs_as_of = date.fromisoformat(outcome["metrics"]["as_of"])
                s = self.score({**d["decision"],
                                "confidence": d["confidence"]},
                               outcome["metrics"])
                self._append({"type": "score", "decision_id": d["id"],
                              "month": h, "outcome_ts": outcome["ts"],
                              "obs_as_of": outcome["metrics"]["as_of"],
                              "staleness_days": (due - obs_as_of).days,
                              "value": s["value"], "brier": s["brier"],
                              "ts": time.time()})
                got = True
            if got:
                scored.append(d["id"])
            if any(not any(r.get("type") == "score"
                           and r["decision_id"] == d["id"] and r["month"] == h
                           for r in self.records) for h in HORIZONS_MONTHS):
                pending += 1
        return {"newly_scored": scored, "still_pending": pending}

    def auto_outcome_from_edgar(self, decision_id: str, ticker: str,
                                valuation_multiple: float = 4.0) -> bool:
        """Store an EDGAR valuation proxy only at a dated horizon; never
        score a model-derived valuation as a realized business outcome."""
        from env.edgar import fetch_trajectory
        decision = next((r for r in self.records if r.get("id") == decision_id
                         and r.get("type") == "decision"), None)
        if decision is None:
            return False
        today = datetime.fromtimestamp(time.time(), timezone.utc).date()
        recorded = False
        # fetch per horizon with as_of=due: only facts FILED by the
        # horizon may fill its slot — a post-horizon amendment
        # correcting the same period is knowledge the dated decision
        # could not have had
        fetches = {}
        for h in HORIZONS_MONTHS:
            due = _horizon_date(decision["ts"], h)
            if today < due:
                continue
            if str(due) not in fetches:
                fetches[str(due)] = fetch_trajectory(
                    ticker, as_of=str(due))
            rec = fetches[str(due)]
            if rec is None:
                continue
            eligible = [m for m in rec["months"]
                        if due - timedelta(days=OBS_STALE_DAYS)
                        <= date.fromisoformat(m["date"]) <= due
                        and m.get("known_at")
                        and date.fromisoformat(m["known_at"]) <= today]
            if not eligible:
                continue
            m = max(eligible, key=lambda x: x["date"])
            metrics = {"cash": m["cash"], "revenue": m["revenue"],
                       "valuation_proxy": (m["cash"] + m["revenue"] * 12
                                           * valuation_multiple
                                           if m["revenue"] is not None
                                           else None),
                       "died": None, "as_of": m["date"],
                       "known_at": m["known_at"], "basis": "proxy",
                       "confirmed": False, "source": "sec-edgar"}
            recorded |= self.record_outcome(decision_id, h, metrics)
        return recorded

    def report(self) -> dict:
        ds = [r for r in self.records if r.get("type") == "decision"]
        by_h = {str(h): {"value": [r["value"] for r in self.records
                                    if r.get("type") == "score"
                                    and r["month"] == h],
                          "brier": [r.get("brier") for r in self.records
                                    if r.get("type") == "score"
                                    and r["month"] == h]}
                for h in HORIZONS_MONTHS}
        def _mean(v):
            v = [x for x in v if x is not None]
            return sum(v) / len(v) if v else None
        return {"decisions": len(ds),
                "scored": {h: {"n": len(v["value"]),
                               "value_mean": _mean(v["value"]),
                               "brier_mean": _mean(v["brier"])}
                           for h, v in by_h.items()},
                "escalation_rate": (sum(1 for d in ds if d["escalated"])
                                    / max(len(ds), 1))}


if __name__ == "__main__":
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), "ledger.jsonl")
    led = DecisionLedger(p)
    did = led.log_decision(
        context={"company": "acme", "month": 3, "cash": 1.2},
        decision={"action": "raise", "params": [0.4], "baseline_valuation": 0.5},
        confidence=0.7, beliefs={"market_size": [0.6, 0.2]}, escalate=False)
    print("decision_id:", did)
    print("score_due:", led.score_due())
    print("report:", led.report())
