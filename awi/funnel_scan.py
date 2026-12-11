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

import math
from collections import namedtuple

BreakProposal = namedtuple(
    "BreakProposal",
    ["name", "kind", "axis", "break_at", "gain", "gain_other",
     "spread", "spread_other", "err", "err0", "n", "decided",
     "per_episode"])

MIN_OBS = 6            # pooled min weeks each side of a break
EP_MIN_OBS = 3         # per-episode min weeks each side
PROMOTE_GAIN = 0.30    # pooled two-segment must cut SSE by >= this
SPREAD_MARGIN = 0.6    # winning axis needs >= this share of
                       # non-abstaining episode votes
IMP_MIN = 0.1          # episode abstains if no axis's split beats
                       # its flat SSE by >= this fraction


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


AXES3 = {"customers": "threshold", "week": "time_step",
         "exposure": "exposure"}


def scan_demand_break3(records,
                       promote_gain: float = PROMOTE_GAIN,
                       vote_share: float = SPREAD_MARGIN):
    """Three-axis generalization (awi-dec-v12): adds 'exposure'
    (cumulative leads — agent-controlled spend) to {customers,
    week}. The exposure axis matters because its crossing week is
    policy-controlled — spend variation decorrelates it from the
    calendar where the demand cap pins customers ~ mu*week.

    Same structure as scan_demand_break: pooled two-segment
    existence on the best axis, then a paired per-episode vote
    among all three pooled candidate breaks. kind in {"flat",
    "threshold", "exposure", "time_step", "ambiguous"}; decided
    "promote" only for a decisive axis winner.
    """
    eps = _episodes(records)
    xs = {"customers": [], "week": [], "exposure": []}
    ys = []
    for ep in eps:
        run = 0.0
        for r in ep:
            run += r.get("leads", r.get("ordered", 0.0))
            xs["customers"].append(r["customers"])
            xs["week"].append(r["week"])
            xs["exposure"].append(r.get("exposure", run))
            ys.append(r["demand"])
    n = len(ys)
    flat = _flat_sse(ys) if n >= 2 * MIN_OBS else float("inf")
    if flat == float("inf") or flat <= 0:
        return BreakProposal("DemandBreak3", "flat", "customers",
                             None, 0.0, 0.0, float("inf"),
                             float("inf"), flat, flat, n, "reject",
                             {})

    best, gains = {}, {}
    for ax, ax_xs in xs.items():
        b, sse = _best_break(ax_xs, ys, MIN_OBS)
        best[ax], gains[ax] = (b, sse), 1.0 - sse / flat
    gain = max(gains.values())
    if gain < promote_gain:
        decided = "defer" if gain >= promote_gain * 0.5 else "reject"
        return BreakProposal("DemandBreak3", "flat", "customers",
                             None, gain, 0.0, float("inf"),
                             float("inf"),
                             min(s for _, s in best.values()), flat,
                             n, decided, {})

    # axis attribution: range-NORMALIZED per-episode break
    # dispersion. Within one episode the axes are collinear — free
    # fits are identical (measured: imp 0.963 on all three). Across
    # episodes the CAUSAL axis's break lands at the same K while
    # proxy axes' breaks scatter with the trajectory. The earlier
    # failure was comparing raw IQRs across axes with different
    # units (customers IQR 16.8/350=5% actually beat week 3/30=10%);
    # normalize by each axis's pooled range. Episodes with no
    # detectable in-episode break abstain (non-crossers would
    # inject boundary noise).
    def _ep_xs(ep):
        run = 0.0
        out = {"customers": [], "week": [], "exposure": []}
        for r in ep:
            run += r.get("leads", r.get("ordered", 0.0))
            out["customers"].append(r["customers"])
            out["week"].append(r["week"])
            out["exposure"].append(r.get("exposure", run))
        return out

    breaks = {ax: [] for ax in xs}
    detail = {}
    for i, ep in enumerate(eps):
        ax_xs = _ep_xs(ep)
        ey = [r["demand"] for r in ep]
        se_flat = _flat_sse(ey)
        per = {}
        for ax in xs:
            b, s = _best_break(ax_xs[ax], ey, EP_MIN_OBS)
            per[ax] = (b, 1.0 - s / se_flat if se_flat > 0 else 0.0)
        detail[i] = {a: per[a][0] for a in per}
        if max(v[1] for v in per.values()) >= IMP_MIN:
            for ax in xs:
                if per[ax][0] is not None:
                    breaks[ax].append(per[ax][0])

    ranges = {ax: max(xs[ax]) - min(xs[ax]) or 1.0 for ax in xs}
    disp = {}
    for ax in xs:
        vals = sorted(breaks[ax])
        m = len(vals)
        if m < 3:
            disp[ax] = float("inf")
        else:
            q1, q3 = vals[int(0.25 * m)], vals[min(m - 1,
                                                  int(0.75 * m))]
            disp[ax] = (q3 - q1) / ranges[ax]
    ranked = sorted(disp.items(), key=lambda kv: kv[1])
    top_ax, top_d = ranked[0]
    second_ax, second_d = ranked[1]
    if top_d < float("inf") \
            and top_d <= vote_share * second_d:
        kind = AXES3[top_ax]
        decided = "promote"
        b_star, err = best[top_ax]
        g, g_o = gains[top_ax], max(
            g for a, g in gains.items() if a != top_ax)
        sp, sp_o = top_d, second_d
    else:
        kind = "ambiguous"
        top_ax = max(gains, key=gains.get)
        b_star, err = best[top_ax]
        g = gains[top_ax]
        g_o = max(g for a, g in gains.items() if a != top_ax)
        sp, sp_o = top_d, second_d
        decided = "defer"
    return BreakProposal("DemandBreak3", kind, top_ax, b_star,
                         g, g_o, sp, sp_o, err, flat, n, decided,
                         detail)


DECAYS = (0.70, 0.80, 0.85, 0.90, 0.95)


def scan_adstock_threshold(records,
                           decays=DECAYS,
                           promote_gain: float = PROMOTE_GAIN,
                           axis_margin: float = 1.1):
    """Decayed awareness-stock threshold (awi-mech-v26 / dec-v13).

    The hidden mechanism: A_t = decay*A_{t-1} + leads_t; demand flips
    to mu_hi while A >= K (optionally hysteresis band). The agent
    knows its own leads but NOT the decay — reconstruct the stock
    under each candidate decay, fit the two-segment break on the
    (A_hat, demand) plane, and let the best decay compete against
    the calendar confound (week-axis break). The decision channel is
    different from a permanent threshold: regime REVERTS when spend
    stops, so anticipation transforms are punished and maintenance
    is what pays.
    """
    eps = _episodes(records)
    xs_w, ys = [], []
    for ep in eps:
        for r in ep:
            xs_w.append(r["week"])
            ys.append(r["demand"])
    n = len(ys)
    flat = _flat_sse(ys) if n >= 2 * MIN_OBS else float("inf")
    if flat == float("inf") or flat <= 0:
        return BreakProposal("Adstock", "flat", "adstock", None,
                             0.0, 0.0, float("inf"), float("inf"),
                             flat, flat, n, "reject", {})

    # per-decay reconstruction + pooled break on the A_hat axis
    best = None          # (sse, decay, break_at)
    grids = {}
    for d in decays:
        xs_a = []
        for ep in eps:
            a = 0.0
            for r in ep:
                a = d * a + r.get("leads", r.get("ordered", 0.0))
                xs_a.append(a)
        b, sse = _best_break(xs_a, ys, MIN_OBS)
        grids[d] = (b, sse)
        if best is None or sse < best[0]:
            best = (sse, d, b)
    sse_a, d_star, b_a = best
    gain_a = 1.0 - sse_a / flat

    # calendar confound: pooled break on the week axis
    b_w, sse_w = _best_break(xs_w, ys, MIN_OBS)
    gain_w = 1.0 - sse_w / flat

    promote = (gain_a >= promote_gain
               and sse_a <= sse_w / max(axis_margin, 1e-9))
    decided = ("promote" if promote
               else "defer" if gain_a >= promote_gain * 0.5
               else "reject")
    kind = ("adstock" if promote
            else "flat" if decided == "reject" else "ambiguous")

    # regime-level estimates under the winning (decay, break): the
    # decision transform's profitability gate needs them — sustain
    # iff maintenance cost < observed uplift
    xs_a = []
    for ep in eps:
        a = 0.0
        for r in ep:
            a = d_star * a + r.get("leads", r.get("ordered", 0.0))
            xs_a.append(a)
    lo = [y for x, y in zip(xs_a, ys) if x < b_a]
    hi = [y for x, y in zip(xs_a, ys) if x >= b_a]
    mu_lo_hat = sum(lo) / len(lo) if lo else None
    mu_hi_hat = sum(hi) / len(hi) if hi else None

    # hysteresis band estimate (awi-dec-v14): regime membership is
    # observed via demand vs the segment midpoint, so each episode's
    # lo->hi transition marks an ENTRY level (~K_up) and each hi->lo
    # transition an EXIT level (~K_down). The pooled single break
    # lands ~K_down under hysteresis (lowest SSE: everything below
    # K_down is always-lo), so a sustain-at-break transform can sit
    # in the band and never re-enter — entry and exit levels must
    # be estimated separately. Requires lapse/re-entry events in
    # the records (spend diversity again); none observed -> 0 band
    # and the transform degrades to single-K.
    entries, exits = [], []
    if mu_lo_hat is not None and mu_hi_hat is not None:
        mid = 0.5 * (mu_lo_hat + mu_hi_hat)
        i = 0
        for ep in eps:
            a = 0.0
            prev_hi = False
            for r in ep:
                # env checks the regime on the PRE-order stock: A
                # before this week's leads land — the level that
                # actually caused this week's demand regime
                is_hi = ys[i] >= mid
                i += 1
                if is_hi and not prev_hi:
                    entries.append(a)
                elif not is_hi and prev_hi:
                    exits.append(a)
                prev_hi = is_hi
                a = d_star * a + r.get("leads",
                                       r.get("ordered", 0.0))

    def _med(v):
        v = sorted(v)
        return v[len(v) // 2] if v else None

    k_up_hat = _med(entries)
    k_dn_hat = _med(exits)
    band_hat = (max(0.0, k_up_hat - k_dn_hat)
                if k_up_hat is not None and k_dn_hat is not None
                else 0.0)
    return BreakProposal(
        "Adstock", kind, "adstock", b_a, gain_a, gain_w,
        float(d_star), 0.0, sse_a, flat, n, decided,
        {"decays": {d: v for d, v in grids.items()},
         "decay_star": d_star, "week_break": b_w,
         "mu_lo_hat": mu_lo_hat, "mu_hi_hat": mu_hi_hat,
         "k_up_hat": k_up_hat, "k_dn_hat": k_dn_hat,
         "band_hat": band_hat,
         "n_entries": len(entries), "n_exits": len(exits)})


PERIODS = (3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 16.0)


def scan_demand_season(records,
                       periods=PERIODS,
                       promote_gain: float = PROMOTE_GAIN,
                       axis_margin: float = 1.1):
    """Seasonal/periodic demand (awi-mech-v26 / dec-v15).

    The hidden mechanism: mu_t = mu * (1 + amp*sin(2*pi*(t+phi)/P)).
    A THIRD fingerprint class — periodic structure, not a point
    discontinuity: the fingerprint is multi-modal on the calendar
    axis, which a single break cannot fit. Detection: per-period
    linear fit of (a, b*sin(wt), c*cos(wt)) — phase-free via the
    quadrature pair — pooled across episodes; the best period must
    beat BOTH flat and the best single week-break (the step
    confound carries low-frequency power). Returns amp_hat, phi_hat
    (in weeks) and mu_hat so a decision transform can forecast
    next-week demand and order for it through the pipeline delay.
    """
    eps = _episodes(records)
    xs_w, ys = [], []
    for ep in eps:
        for r in ep:
            xs_w.append(r["week"])
            ys.append(r["demand"])
    n = len(ys)
    flat = _flat_sse(ys) if n >= 2 * MIN_OBS else float("inf")
    if flat == float("inf") or flat <= 0:
        return BreakProposal("Season", "flat", "week", None,
                             0.0, 0.0, float("inf"), float("inf"),
                             flat, flat, n, "reject", {})

    b_w, sse_w = _best_break(xs_w, ys, MIN_OBS)

    best = None            # (sse, period, a, b, c)
    grids = {}
    for p in periods:
        w = 2.0 * math.pi / p
        # columns: [1, sin(wt), cos(wt)]
        ata = [[0.0] * 3 for _ in range(3)]
        aty = [0.0] * 3
        for x, y in zip(xs_w, ys):
            row = [1.0, math.sin(w * x), math.cos(w * x)]
            for j in range(3):
                aty[j] += row[j] * y
                for k in range(3):
                    ata[j][k] += row[j] * row[k]
        coef = _solve3(ata, aty)
        if coef is None:
            continue
        a, sb, cb = coef
        sse = 0.0
        for x, y in zip(xs_w, ys):
            f = a + sb * math.sin(w * x) + cb * math.cos(w * x)
            sse += (y - f) ** 2
        grids[p] = sse
        if best is None or sse < best[0]:
            best = (sse, p, a, sb, cb)
    if best is None:
        return BreakProposal("Season", "flat", "week", None,
                             0.0, 0.0, float("inf"), float("inf"),
                             flat, flat, n, "reject", {})
    sse_s, p_star, a_hat, sb, cb = best
    gain_s = 1.0 - sse_s / flat
    gain_w = 1.0 - sse_w / flat

    promote = (gain_s >= promote_gain
               and sse_s <= min(flat, sse_w)
                  / max(axis_margin, 1e-9))
    decided = ("promote" if promote
               else "defer" if gain_s >= promote_gain * 0.5
               else "reject")
    kind = ("season" if promote
            else "flat" if decided == "reject" else "ambiguous")

    # parameter recovery: a + sb*sin + cb*cos = a*(1 + A*sin(wt+d))
    amp_hat = math.hypot(sb, cb) / a_hat if a_hat else None
    phi_hat = (math.atan2(cb, sb) * p_star
               / (2.0 * math.pi)) % p_star
    return BreakProposal(
        "Season", kind, "week", p_star, gain_s, gain_w,
        float(p_star), 0.0, sse_s, flat, n, decided,
        {"periods": {p: v for p, v in grids.items()},
         "period_star": p_star, "week_break": b_w,
         "mu_hat": a_hat, "amp_hat": amp_hat, "phi_hat": phi_hat,
         "sin_coef": sb, "cos_coef": cb})


def _solve3(ata, aty):
    """3x3 normal-equation solve, Gaussian elimination with partial
    pivot; None if singular."""
    m = [row[:] + [b] for row, b in zip(ata, aty)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return None
        m[col], m[piv] = m[piv], m[col]
        for r in range(3):
            if r != col:
                f = m[r][col] / m[col][col]
                for c in range(col, 4):
                    m[r][c] -= f * m[col][c]
    return [m[r][3] / m[r][r] for r in range(3)]
