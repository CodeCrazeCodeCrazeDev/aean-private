"""Typed per-field belief summary — the statistical layer around the
deterministic operator (Phase-2 build order item 2).

For every dated numeric observation stream the operator tracks (venture
evidence fields, experiment results, outcome metrics), this produces a
`BeliefSummary` with three estimators of increasing sophistication:

  persist        -- last observed value (the baseline that beats the
                    neural WM on 17-18/19 env fields)
  ewma           -- per-observation exponentially weighted mean
  delta_per_day  -- ridge/OLS slope of value against elapsed days

plus a residual-CUSUM over one-step persistence residuals: sustained
one-sided deviation from "tomorrow = today" fires the `shifted` flag.
It is a statistical hint for the operator, not a deployed gate — Gate-3's
detectors are field-presence and prediction-harm, per the measured scope.

Provenance is preserved end-to-end: the summary reports which `basis`
values contributed and how many distinct sources; simulated-only data
stays labeled simulated. `today` is injectable so staleness is a
function of declared dates, never of wall-clock.

Usage:
    from belief.summary import metric_stream, summarize
    stream = metric_stream(ws.events)          # VentureWorkspace events
    table = summarize(stream, today=date.today())
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from statistics import pstdev

ALPHA = 0.3               # EWMA weight on each new observation
CUSUM_ALLOWANCE = 0.5     # slack per step before accumulation (z units)
CUSUM_H = 5.0             # firing threshold (z units)
STALE_DAYS = 30           # metric unobserved longer than this -> stale


@dataclass
class Obs:
    """One dated numeric observation. `seq` is ledger position — it
    breaks same-day ties deterministically."""
    field: str
    observed_at: str         # ISO date
    value: float
    basis: str
    source_id: str = ""
    seq: int = 0


@dataclass
class BeliefSummary:
    """Typed statistical view of one tracked field."""
    field: str
    n: int
    persist: float
    ewma: float
    delta_per_day: float
    residual_std: float
    cusum_pos: float
    cusum_neg: float
    shifted: bool
    last_observed_at: str
    stale_days: "int | None"
    stale: bool
    bases: dict = field(default_factory=dict)
    basis: str = "missing"
    sources: int = 0


def _is_finite_num(v) -> bool:
    """A dated observation must be a finite real number — NaN/inf is a
    corrupted measurement, not a value (it poisons EWMA/slope forever
    and copysign fires a fabricated shift flag), and a bool is a flag,
    not a measurement."""
    return type(v) in (int, float) and math.isfinite(v)


def _ewma(values: list[float], alpha: float) -> float:
    m = values[0]
    for v in values[1:]:
        m = alpha * v + (1 - alpha) * m
    return m


def _slope(days: list[float], values: list[float]) -> float:
    """OLS slope of value on elapsed days (single predictor; the ridge
    penalty is immaterial at one regressor, so closed-form suffices)."""
    n = len(days)
    if n < 2:
        return 0.0
    mx, my = sum(days) / n, sum(values) / n
    sxx = sum((d - mx) ** 2 for d in days)
    if sxx < 1e-12:
        return 0.0
    return sum((d - mx) * (v - my) for d, v in zip(days, values)) / sxx


def _cusum(residuals: list[float], allowance: float, h: float):
    """Two-sided CUSUM on standardized persistence residuals.

    Each residual is normalized by the std of the residuals *before* it
    (expanding reference); the first two residuals carry no usable scale
    and are unscored. When the reference std is ~0 (a previously constant
    series), the first nonzero deviation fires immediately — a constant
    metric that moved is exactly what the flag exists for.

    Returns the PEAK (S_pos, S_neg) over the stream, not the terminal
    values: a one-time level shift re-zeros subsequent residuals and the
    accumulator decays, but the shift still happened — the peak is what
    the flag should remember."""
    s_pos = s_neg = peak_pos = peak_neg = 0.0
    for i, r in enumerate(residuals):
        if i < 2:
            continue  # need >=2 reference residuals for any scale
        ref = pstdev(residuals[:i])
        if ref > 1e-12:
            z = r / ref
        elif r != 0:
            z = math.copysign(h + allowance + 1.0, r)
        else:
            z = 0.0
        s_pos = max(0.0, s_pos + z - allowance)
        s_neg = max(0.0, s_neg - z - allowance)
        peak_pos = max(peak_pos, s_pos)
        peak_neg = max(peak_neg, s_neg)
    return peak_pos, peak_neg


def summarize(observations: list[Obs], today: "date | None" = None,
              alpha: float = ALPHA,
              cusum_allowance: float = CUSUM_ALLOWANCE,
              cusum_h: float = CUSUM_H,
              stale_days: int = STALE_DAYS) -> dict[str, BeliefSummary]:
    """Group observations by field and summarize each stream."""
    by_field: dict[str, list[Obs]] = {}
    for o in observations:
        by_field.setdefault(o.field, []).append(o)
    out = {}
    for name, obs in by_field.items():
        # a non-finite observation is not an observation: drop it here
        # too so a direct-Obs caller cannot poison the estimators
        obs = sorted((o for o in obs if math.isfinite(o.value)),
                     key=lambda o: (o.observed_at, o.seq))
        if not obs:
            continue
        days0 = date.fromisoformat(obs[0].observed_at)
        days = [(date.fromisoformat(o.observed_at) - days0).days
                for o in obs]
        values = [o.value for o in obs]
        residuals = [values[i] - values[i - 1]
                     for i in range(1, len(values))]
        s_pos, s_neg = _cusum(residuals, cusum_allowance, cusum_h)
        last = date.fromisoformat(obs[-1].observed_at)
        age = (today - last).days if today is not None else None
        bases = Counter(o.basis for o in obs)
        out[name] = BeliefSummary(
            field=name, n=len(obs),
            persist=values[-1],
            ewma=round(_ewma(values, alpha), 6),
            delta_per_day=round(_slope(days, values), 6),
            residual_std=(round(pstdev(residuals), 6)
                          if len(residuals) >= 2 else 0.0),
            cusum_pos=round(s_pos, 6), cusum_neg=round(s_neg, 6),
            shifted=bool(s_pos > cusum_h or s_neg > cusum_h),
            last_observed_at=obs[-1].observed_at,
            stale_days=age,
            stale=bool(age is not None and age > stale_days),
            bases=dict(bases),
            basis=(next(iter(bases)) if len(bases) == 1 else "mixed"),
            sources=len({o.source_id for o in obs if o.source_id}))
    return out


def _event_fields(event: dict) -> dict:
    fields = event.get("fields")
    if fields is None:
        return {}
    if not isinstance(fields, dict):
        raise ValueError(
            f"evidence fields must be an object "
            f"(event {event.get('id')})")
    return fields


def _required_text(event: dict, name: str) -> str:
    value = event.get(name)
    if not isinstance(value, str) or not value:
        raise ValueError(
            f"{event.get('kind')} event missing {name} "
            f"(event {event.get('id')})")
    return value


def metric_stream(events: list[dict],
                  metric_names: set[str] | None = None) -> list[Obs]:
    """Extract dated numeric observations from VentureWorkspace events.

    Sources, in ledger order:
      evidence.fields   -- per-field {value, basis, known_at, source_id}
      result            -- a preregistered metric's realized value
      outcomes.metrics  -- downstream named metrics (bookings, harm)
    Corrections supersede the claim text, not the numeric stream — a
    corrected field value that was wrong belongs to a correction's
    `replacement_claim`, which is prose; the operator-facing answer for
    superseded numbers is the correction event itself.

    metric_names=None (default): strict — ANY non-numeric evidence
    field value raises (integrity guard). With metric_names: only
    declared metric fields keep that guard; non-numeric values in
    undeclared fields are payload (review text, hashed author refs,
    coded id lists) and are skipped."""
    stream = []
    for seq, e in enumerate(events):
        if not isinstance(e, dict):
            raise ValueError("ledger event must be an object")
        kind = e.get("kind")
        if kind == "evidence":
            for name, entry in _event_fields(e).items():
                if not isinstance(entry, dict):
                    if metric_names is not None and \
                            name not in metric_names:
                        continue
                    raise ValueError(
                        f"evidence field {name!r} must be an object "
                        f"(event {e.get('id')})")
                v = entry.get("value")
                if not _is_finite_num(v):
                    if metric_names is not None and \
                            name not in metric_names:
                        continue
                    raise ValueError(
                        f"evidence field {name!r} has non-numeric "
                        f"value {v!r} (event {e.get('id')})")
                stream.append(Obs(
                    field=name,
                    observed_at=_required_text(e, "observed_at"),
                    value=float(v), basis=entry.get("basis", "missing"),
                    source_id=entry.get("source_id", ""), seq=seq))
        elif kind == "result":
            if not _is_finite_num(e.get("metric_value")):
                raise ValueError(
                    f"result metric {e.get('metric')!r} has "
                    f"non-finite value {e.get('metric_value')!r} "
                    f"(event {e.get('id')})")
            stream.append(Obs(
                field=_required_text(e, "metric"),
                observed_at=_required_text(e, "observed_at"),
                value=float(e["metric_value"]),
                basis=e.get("basis", "reported_by_source"),
                source_id=e.get("source_id", ""), seq=seq))
        elif kind == "outcomes":
            metrics = e.get("metrics")
            if metrics is None:
                metrics = {}
            if not isinstance(metrics, dict):
                raise ValueError(
                    f"outcomes metrics must be an object "
                    f"(event {e.get('id')})")
            for name, v in metrics.items():
                if not _is_finite_num(v):
                    raise ValueError(
                        f"outcome metric {name!r} has non-finite "
                        f"value {v!r} (event {e.get('id')})")
                stream.append(Obs(
                    field=name,
                    observed_at=_required_text(e, "observed_at"),
                    value=float(v),
                    basis=e.get("basis", "reported_by_source"),
                    source_id=e.get("source_id", ""), seq=seq))
    return stream
