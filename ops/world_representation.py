"""world-rep-v1 — economic world representations for the D2 selection task.

Five candidate encodings of the SAME underlying economy trajectory, each
exposing one question to a fixed downstream policy: "is a regime shift
evidenced right now?" The adapters differ only in what they retain and
how they structure it — the decision table downstream is identical, so
any utility difference is attributable to the representation.

Honesty boundary: adapters receive ONLY public fields — current
CompanyState scalars plus sanitized trajectory obs
{cash, revenue, burn, customers, share} + realized reward/action.
Privileged fields (true regime, hidden spec axes, receivables,
price_latency) are never passed in; the oracle arm reads regime
separately for scoring only.
"""
from __future__ import annotations

import math
import time
from typing import Any, Mapping, Sequence

# Public state fields every adapter may read (no privileged keys).
STATE_FIELDS = (
    "cash", "revenue", "burn", "churn", "price", "eff_price",
    "product_quality", "team", "team_quality", "reputation",
    "tech_debt", "equity", "month",
)

# Sanitized history record — the only trajectory view adapters get.
HISTORY_FIELDS = ("month", "cash", "revenue", "burn", "share", "reward",
                  "action")


def sanitize_state(state: Any) -> dict:
    """Project a CompanyState (or mapping) to public scalar fields."""
    get = state.get if isinstance(state, Mapping) else \
        lambda k, d=None: getattr(state, k, d)
    return {k: float(get(k, 0.0) or 0.0) for k in STATE_FIELDS}


def sanitize_history(trajectory: Sequence[Mapping]) -> list[dict]:
    """Strip privileged keys from env trajectory records."""
    out = []
    for rec in trajectory:
        obs = rec.get("obs", {})
        out.append({
            "month": rec.get("month"),
            "cash": obs.get("cash", 0.0),
            "revenue": obs.get("revenue", 0.0),
            "burn": obs.get("burn", 0.0),
            "share": obs.get("share", 0.0),
            "customers": list(obs.get("customers", [])),
            "reward": rec.get("reward", 0.0),
            "action": rec.get("action"),
        })
    return out


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _zscore_last(series: Sequence[float], alpha: float = 0.3) -> float | None:
    """EWMA one-step-ahead residual z-score for the latest point."""
    if len(series) < 4:
        return None
    ewma, var, n = series[0], 0.0, 0
    for x in series[1:-1]:
        err = x - ewma
        ewma += alpha * err
        var += alpha * (err * err - var)
        n += 1
    last = series[-1]
    resid = last - ewma
    sd = math.sqrt(max(var, 1e-9))
    return resid / sd


class SnapshotRepresentation:
    """Relational snapshot: current row only, no retained history."""
    name = "relational_snapshot"

    def __init__(self) -> None:
        self._cost = 0.0

    def update(self, state: Mapping, history: Sequence[Mapping]) -> None:
        t0 = time.perf_counter()
        self._state = dict(state)
        self._cost += (time.perf_counter() - t0) * 1000.0

    def shift_score(self) -> float | None:
        return None  # no history retained — shift is unobservable

    def cost_ms(self) -> float:
        return self._cost


class EventLogRepresentation:
    """Event-sourced: raw sanitized window; detector compares recent
    vs prior mean revenue/burn."""
    name = "event_log"
    WINDOW = 12

    def __init__(self) -> None:
        self._hist: list[dict] = []
        self._cost = 0.0

    def update(self, state: Mapping, history: Sequence[Mapping]) -> None:
        t0 = time.perf_counter()
        self._hist = list(history)[-self.WINDOW:]
        self._cost += (time.perf_counter() - t0) * 1000.0

    def shift_score(self) -> float | None:
        h = self._hist
        if len(h) < 6:
            return None
        rev = [r["revenue"] for r in h]
        recent, prior = _mean(rev[-3:]), _mean(rev[-6:-3])
        scale = max(abs(prior), 1e-6)
        return min(1.0, abs(recent - prior) / scale)

    def cost_ms(self) -> float:
        return self._cost


class TemporalGraphRepresentation:
    """Temporal graph: entity-relation-time edges projected from the
    trajectory — per-segment demand edges, competitor share edge,
    company cash/revenue edges. Detector takes the max normalized
    edge-delta across relation types."""
    name = "temporal_graph"
    WINDOW = 12

    def __init__(self) -> None:
        self._edges: dict[str, list[float]] = {}
        self._cost = 0.0

    def update(self, state: Mapping, history: Sequence[Mapping]) -> None:
        t0 = time.perf_counter()
        h = list(history)[-self.WINDOW:]
        self._edges = {"revenue": [], "share": [], "cash": [],
                       "reward": []}
        for r in h:
            self._edges["revenue"].append(r["revenue"])
            self._edges["share"].append(r["share"])
            self._edges["cash"].append(r["cash"])
            self._edges["reward"].append(r["reward"])
        # per-segment demand edges (customers list)
        seg_len = max((len(r.get("customers", [])) for r in h), default=0)
        for i in range(seg_len):
            self._edges[f"demand_{i}"] = [
                r.get("customers", [0.0] * seg_len)[i]
                if i < len(r.get("customers", [])) else 0.0 for r in h]
        self._cost += (time.perf_counter() - t0) * 1000.0

    def shift_score(self) -> float | None:
        best = None
        for series in self._edges.values():
            if len(series) < 6:
                continue
            recent, prior = _mean(series[-3:]), _mean(series[-6:-3])
            scale = max(abs(prior), max(abs(x) for x in series) * 0.05, 1e-6)
            score = min(1.0, abs(recent - prior) / scale)
            best = score if best is None else max(best, score)
        return best

    def cost_ms(self) -> float:
        return self._cost


class StatisticalStateRepresentation:
    """Statistical state-space: EWMA-filtered belief features; detector
    is the one-step-ahead residual z-score on revenue and burn."""
    name = "statistical_state"
    ALPHA = 0.3

    def __init__(self) -> None:
        self._cost = 0.0

    def update(self, state: Mapping, history: Sequence[Mapping]) -> None:
        t0 = time.perf_counter()
        self._state = dict(state)
        self._hist = list(history)
        self._cost += (time.perf_counter() - t0) * 1000.0

    def shift_score(self) -> float | None:
        h = self._hist
        scores = []
        for field in ("revenue", "burn"):
            series = [r[field] for r in h]
            z = _zscore_last(series, self.ALPHA)
            if z is not None:
                scores.append(min(1.0, abs(z) / 4.0))
        return max(scores) if scores else None

    def cost_ms(self) -> float:
        return self._cost


class LatentWorldModelRepresentation:
    """Deferred arm — requires model inference; never fakes a score."""
    name = "latent_wm"
    DEFERRED = True

    def __init__(self) -> None:
        self._cost = 0.0

    def update(self, state: Mapping, history: Sequence[Mapping]) -> None:
        self._cost += 0.0

    def shift_score(self) -> float | None:
        return None  # not run — model arm deferred per protocol

    def cost_ms(self) -> float:
        return self._cost


REPRESENTATIONS = {
    "relational_snapshot": SnapshotRepresentation,
    "event_log": EventLogRepresentation,
    "temporal_graph": TemporalGraphRepresentation,
    "statistical_state": StatisticalStateRepresentation,
    "latent_wm": LatentWorldModelRepresentation,
}

# Policy shift thresholds — identical for every representation arm.
WEAK_THRESHOLD = 0.34
STRONG_THRESHOLD = 0.67


def shift_level(score: float | None) -> str:
    """Map a representation's shift evidence to the policy's vocabulary."""
    if score is None:
        return "unknown"
    if score >= STRONG_THRESHOLD:
        return "strong"
    if score >= WEAK_THRESHOLD:
        return "weak"
    return "none"
