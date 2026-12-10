"""Threshold/regime fingerprint scans for the funnel ontology
(awi-mech-v25).

A new fingerprint class: demand capacity switches level once the
hidden state (installed base) crosses a threshold K. Observable
record: (week, customers, demand, signups, leads) per week; the
switch itself is hidden.

Identifiability: under roughly-affine customer growth, customers and
week are correlated, so a reputation cliff and a calendar demand
step both look like a break and pooled-SSE axis comparison is weak
(measured: 0.909 vs 0.893 — nearly tied). They separate only across
episodes: a customers-axis break lands at the same K in every
episode while its week position varies with the spend trajectory; a
week-axis break lands at the same week while its customer position
varies. scan_demand_break therefore (a) tests break EXISTENCE on
pooled two-segment SSE, then (b) classifies the axis by a PAIRED
per-episode vote — each episode is split at the pooled customers
break vs the pooled week break and the axis explaining more
episodes wins (per-episode free-fit dispersion was tried first and
is too noisy: single-episode two-segment overfits, measured
customers breaks 44-68 around a true ~45). Requires a probe that
varies spend rate ACROSS episodes (per-episode constant rate), else
the axes are unidentifiable by construction.
"""
from __future__ import annotations

from collections import namedtuple

BreakProposal = namedtuple(
    "BreakProposal",
    ["name", "kind", "axis", "break_at", "gain", "gain_other",
     "spread", "spread_other", "err", "err0", "n", "decided",
     "per_episode"])

MIN_OBS = 6            # pooled min weeks each side of a break
EP_MIN_OBS = 3         # per-episode min weeks each side
PROMOTE_GAIN = 0.30    # pooled two-segment must cut SSE by >= this
SPREAD_MARGIN = 0.7    # winning axis needs >= this share of
                       # decisive episode votes


def _episodes(records):
    eps, cur = [], None
    for r in records:
        if r["week"] == 0:
            cur = []
            eps.append(cur)
        cur.append(r)
    return eps


def _sse(xs, ys, b, min_obs):
    lo = [y for x, y in zip(xs, ys) if x < b]
    hi = [y for x, y in zip(xs, ys) if x >= b]
    if len(lo) < min_obs or len(hi) < min_obs:
        return float("inf")
    m_lo = sum(lo) / len(lo)
    m_hi = sum(hi) / len(hi)
    return (sum((y - m_lo) ** 2 for y in lo)
            + sum((y - m_hi) ** 2 for y in hi))


def _best_break(xs, ys, min_obs):
    cands = sorted(set(xs))
    best_b, best_s = None, float("inf")
    for b in cands:
        s = _sse(xs, ys, b, min_obs)
        if s < best_s:
            best_b, best_s = b, s
    return best_b, best_s


def _flat_sse(ys):
    m = sum(ys) / len(ys)
    return sum((y - m) ** 2 for y in ys)


def scan_demand_break(records,
                      promote_gain: float = PROMOTE_GAIN,
                      spread_margin: float = SPREAD_MARGIN):
    """Classify the demand-regime fingerprint.

    kind in {"flat", "threshold", "time_step", "ambiguous"}:
      "threshold": break exists; per-episode breaks are tight on the
        customers axis (reputation cliff travels with installed
        base).
      "time_step": break exists; tight on the week axis (calendar
        regime — the confound the customers fit must not absorb).
      "ambiguous": break exists but neither axis is decisively
        tighter.
      "flat": no axis clears the gain floor.
    decided "promote" only for threshold/time_step; the cell verdict
    distinguishes which kind promoted.
    """
    eps = _episodes(records)
    xs_c, xs_w, ys = [], [], []
    for ep in eps:
        for r in ep:
            xs_c.append(r["customers"])
            xs_w.append(r["week"])
            ys.append(r["demand"])
    n = len(ys)
    flat = _flat_sse(ys) if n >= 2 * MIN_OBS else float("inf")
    if flat == float("inf") or flat <= 0:
        return BreakProposal("DemandBreak", "flat", "customers",
                             None, 0.0, 0.0, float("inf"),
                             float("inf"), flat, flat, n, "reject",
                             {})

    # existence: pooled two-segment on the better axis
    b_c, sse_c = _best_break(xs_c, ys, MIN_OBS)
    b_w, sse_w = _best_break(xs_w, ys, MIN_OBS)
    gain_c = 1.0 - sse_c / flat
    gain_w = 1.0 - sse_w / flat
    gain = max(gain_c, gain_w)
    if gain < promote_gain:
        decided = "defer" if gain >= promote_gain * 0.5 else "reject"
        return BreakProposal("DemandBreak", "flat", "customers",
                             None, gain_c, gain_w, float("inf"),
                             float("inf"),
                             min(sse_c, sse_w), flat, n, decided, {})

    # axis attribution: paired per-episode vote between the POOLED
    # candidate breaks. Per-episode free-fit breaks are too noisy for
    # a dispersion test (measured: customers breaks 44-68 around a
    # true ~45 — single-episode two-segment overfits); instead each
    # episode is scored under both pooled hypotheses, and the axis
    # whose break explains more episodes wins. A customers-threshold
    # wins episodes whose crossing week is early/late (pooled week
    # break mispredicts them); a time-step wins by symmetry.
    wins_c = wins_w = ties = 0
    detail = {}
    for i, ep in enumerate(eps):
        cx = [r["customers"] for r in ep]
        wx = [r["week"] for r in ep]
        ey = [r["demand"] for r in ep]
        se_c = _sse(cx, ey, b_c, EP_MIN_OBS)
        se_w = _sse(wx, ey, b_w, EP_MIN_OBS)
        detail[i] = (se_c, se_w)
        if se_c == se_w == float("inf"):
            ties += 1
        elif se_c <= se_w:
            wins_c += 1
        else:
            wins_w += 1
    decisive = wins_c + wins_w
    if decisive and wins_c >= spread_margin * decisive:
        kind, axis, b_star = "threshold", "customers", b_c
        g, g_o, err = gain_c, gain_w, sse_c
        sp, sp_o = float(wins_c), float(wins_w)
    elif decisive and wins_w >= spread_margin * decisive:
        kind, axis, b_star = "time_step", "week", b_w
        g, g_o, err = gain_w, gain_c, sse_w
        sp, sp_o = float(wins_w), float(wins_c)
    else:
        kind = "ambiguous"
        axis = "customers" if gain_c >= gain_w else "week"
        b_star = b_c if gain_c >= gain_w else b_w
        g, g_o = gain_c, gain_w
        sp, sp_o = float(wins_c), float(wins_w)
        err = min(sse_c, sse_w)

    decided = "promote" if kind in ("threshold", "time_step") \
        else "defer"
    return BreakProposal(
        "DemandBreak", kind, axis, b_star, g, g_o, sp, sp_o,
        err, flat, n, decided, detail)
