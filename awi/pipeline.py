"""AWI machinery for Environment B (warehouse pipeline, awi-mech-v6).

scan_delivery_lag: conservation-identity scan on the (ordered,
arrived) flow pair — same fingerprint CLASS as economy settle_delay
(delayed pipeline) in a new ontology. A lag d is scored by residual
|arrived_t - ordered_{t-d}|; the true delay makes it ~zero.

PipeLagTransition: structural compose — the inbound-arrival
prediction is replaced by the discovered identity
arrived_{t+1} = ordered_{t+1-D}. Mirrors ConstructedTransition's
equation-compose pattern: the learned arrival association (what a
stale ridge encodes) is swapped for the mechanism equation.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

MAX_LAG = 8
MIN_OBS = 3

ARR_BIN = 10.0  # arrived units per bin
ARR_BMAX = 15


def to_arrived_bin(units: float) -> int:
    return min(ARR_BMAX, max(0, int(units / ARR_BIN)))


@dataclass
class LagProposal:
    name: str
    lag: int
    err: float
    err0: float
    n: int
    scores: dict = field(default_factory=dict)
    decided: str = "reject"
    runner_up_err: float = float("inf")


def _flow_pairs(records):
    """(ordered_t, arrived_t) series per episode. Accepts either raw
    warehouse records or pre-paired episode dicts (economy adapter,
    awi-mech-v23)."""
    if records and isinstance(records[0], dict) and "O" in records[0]:
        return records
    eps, cur = [], None
    for r in records:
        if r["week"] == 0:
            cur = {"O": [], "A": []}
            eps.append(cur)
        cur["O"].append(r["ordered"])
        cur["A"].append(r["arrived"])
    return eps


def scan_delivery_lag(records, max_lag: int = MAX_LAG) -> LagProposal:
    """Recover inbound pipeline delay: order at week m lands at m+D.
    err(d) = mean |arrived_m - ordered_{m-d}| over weeks where the
    arrival is identifiable — at true D the residual is ~0."""
    eps = _flow_pairs(records)
    resid = {d: [] for d in range(0, max_lag + 1)}
    for ep in eps:
        O, A = ep["O"], ep["A"]
        for m in range(len(A)):
            for d in resid:
                j = m - d
                if j >= 0:
                    resid[d].append(abs(A[m] - O[j]))
    errs, ns = {}, {}
    for d, v in resid.items():
        errs[d] = float(np.mean(v)) if v else float("inf")
        ns[d] = len(v)
    d_star = min(errs, key=errs.get)
    second = min((e for d, e in errs.items() if d != d_star),
                 default=float("inf"))
    promote = (d_star > 0 and ns.get(d_star, 0) >= MIN_OBS
               and errs[d_star] <= errs[0] * 0.6)
    decided = ("defer" if promote and second <= errs[d_star] * 1.2 + 1e-9
               else "promote" if promote else "reject")
    return LagProposal(
        name="DeliveryLag", lag=d_star if decided != "reject" else 0,
        err=errs[d_star], err0=errs[0], n=ns.get(d_star, 0),
        scores=errs, decided=decided, runner_up_err=second)


# --- v8: relaxed (relative-dip) detection gate ------------------------------
#
# The exact-conservation gate (err <= 0.6 * err0) is calibrated to
# deterministic identities and rejects jittered mechanisms whose
# residual dip is real but imperfect (v7: argmin localized 6/6,
# promote 0/6). The relaxed gate asks a different question: is the
# best lag's residual a clear DIP versus its peers?
#
#   ratio = err[d*] / mean(err[d] for d != d*)
#   promote iff ratio <= 0.5 and d* > 0
#   defer   iff ratio <= 0.7 and d* > 0
#   reject  otherwise
#
# j_hat = contiguous dip width around argmin (err <= 1.3 * err[d*])
# minus 1 — the estimated jitter support width.

def relaxed_gate(scores, promote_ratio=0.5, defer_ratio=0.7):
    """Apply the relative-dip gate to a {lag: err} score dict.
    Returns (decided, d_star, ratio, j_hat)."""
    d_star = min(scores, key=scores.get)
    peers = [e for k, e in scores.items() if k != d_star]
    ratio = scores[d_star] / (float(np.mean(peers)) if peers
                              else float("inf"))
    if d_star <= 0 or ratio > defer_ratio:
        return "reject", 0, ratio, 0
    thr = 1.3 * scores[d_star]
    lo, hi = d_star, d_star
    while lo - 1 in scores and scores[lo - 1] <= thr:
        lo -= 1
    while hi + 1 in scores and scores[hi + 1] <= thr:
        hi += 1
    j_hat = max(0, hi - lo)
    decided = "promote" if ratio <= promote_ratio else "defer"
    return decided, d_star, ratio, j_hat


def scan_delivery_lag_relaxed(records, max_lag: int = MAX_LAG):
    """v8 detector: same flow-residual scoring as scan_delivery_lag,
    relaxed relative-dip promotion + jitter-support estimate."""
    base = scan_delivery_lag(records, max_lag)
    decided, d_star, ratio, j_hat = relaxed_gate(base.scores)
    return LagProposal(
        name="DeliveryLagRelaxed", lag=d_star, err=base.err,
        err0=base.err0, n=base.n, scores=base.scores,
        decided=decided,
        runner_up_err=ratio), j_hat


# --- v9: joint (d,j) window-assignment detector -----------------------------
#
# Under a jittered delay t+D+U{0..j}, NO single-lag residual reaches
# zero — the per-lag dip dilutes with support width (v7/v8). The
# conserved quantity that survives: EVERY ORDER LANDS ONCE inside
# its window [m+d, m+d+j]. Score each (d,j) by unmatched flow mass
# under greedy earliest-deadline matching — optimal for nested
# intervals. At the true (d,j) the residual is ~0 regardless of j.

def _window_match_resid(O, A, d, j, w_lo: int = 0):
    """Unmatched order+arrival mass fraction under window (d,j).
    Orders processed by earliest deadline; each claims arrival mass
    in [m+d, m+d+j], earliest week first. Only orders whose window
    closes inside the episode are scored (boundary orders may not
    have landed yet under ANY hypothesis). w_lo: score only arrivals
    at weeks >= w_lo and only orders whose window reaches the scored
    band — the segmented-scan burn-in for nonstationary probes."""
    W = len(A)
    claimed = [0.0] * W
    unclaimed = 0.0
    order_weeks = sorted((m for m in range(len(O)) if O[m] > 1e-9
                          and m + d + j <= W - 1
                          and m + d + j >= w_lo),
                         key=lambda m: m + d + j)
    for m in order_weeks:
        need = O[m]
        for t in range(max(m + d, w_lo), m + d + j + 1):
            if need <= 1e-9:
                break
            take = min(need, A[t] - claimed[t])
            if take > 0.0:
                claimed[t] += take
                need -= take
        unclaimed += max(0.0, need)
    total_ord = sum(O[m] for m in order_weeks)
    unclaimed_arr = sum(max(0.0, A[t] - claimed[t])
                        for t in range(w_lo, W))
    denom = max(1e-9, total_ord + sum(A[w_lo:]))
    return (unclaimed + unclaimed_arr) / denom


def _window_match_parts(O, A, d, j, w_lo: int = 0):
    """As _window_match_resid but returns the components —
    (unclaimed_order, unclaimed_arrival, total_scored_order,
    total_scored_arrival) — so the leak-aware scan can forgive
    order-side mass without forgiving arrival-side mass."""
    W = len(A)
    claimed = [0.0] * W
    unclaimed = 0.0
    order_weeks = sorted((m for m in range(len(O)) if O[m] > 1e-9
                          and m + d + j <= W - 1
                          and m + d + j >= w_lo),
                         key=lambda m: m + d + j)
    for m in order_weeks:
        need = O[m]
        for t in range(max(m + d, w_lo), m + d + j + 1):
            if need <= 1e-9:
                break
            take = min(need, A[t] - claimed[t])
            if take > 0.0:
                claimed[t] += take
                need -= take
        unclaimed += max(0.0, need)
    total_ord = sum(O[m] for m in order_weeks)
    unclaimed_arr = sum(max(0.0, A[t] - claimed[t])
                        for t in range(w_lo, W))
    return unclaimed, unclaimed_arr, total_ord, sum(A[w_lo:])


def scan_delivery_window_leaky(records, max_lag: int = MAX_LAG,
                               max_jitter: int = 5,
                               promote_resid: float = 0.15,
                               margin: float = 0.5,
                               p_grid=(0.0, 0.05, 0.1, 0.15, 0.2,
                                       0.25, 0.3, 0.4, 0.5)):
    """Broken-conservation detector (awi-mech-v20): each booked order
    lands w.p. 1-p, else never arrives. Scores (d,j,p): order mass
    unmatched up to fraction p is free (dropped, not misassigned),
    arrival mass is NEVER free — a wrong lag leaves landed arrivals
    unmatched, so leakage can't buy a false lag.
    Parsimony: prefer the least-leakage tier (min p), then min j,
    then argmin residual. Returns (LagProposal, j_hat, p_hat, grid)."""
    eps = _flow_pairs(records)
    grid = {}
    for d in range(0, max_lag + 1):
        for j in range(0, max_jitter + 1):
            parts = [_window_match_parts(ep["O"], ep["A"], d, j)
                     for ep in eps]
            for p in p_grid:
                rs = [(max(0.0, uo - p * to) + ua)
                      / max(1e-9, to + ta)
                      for uo, ua, to, ta in parts]
                grid[(d, j, p)] = (float(np.mean(rs)) if rs
                                   else float("inf"))
    # Fit-quality-aware parsimony: a borderline no-leak explanation
    # must not beat a near-perfect leaky one. Restrict the parsimony
    # tiers to cells within 2x of the global best residual, THEN
    # prefer min p, min j, argmin — the least hidden machinery among
    # explanations that actually fit.
    low = [k for k, v in grid.items() if v <= promote_resid]
    if low:
        r_star = min(grid.values())
        cand = [k for k in low if grid[k] <= 2.0 * r_star + 1e-9]
        p_min = min(p for _, _, p in cand)
        tier = [k for k in cand if k[2] == p_min]
        j_min = min(j for _, j, _ in tier)
        tier = [k for k in tier if k[1] == j_min]
        d_star, j_star, p_star = min(tier, key=grid.get)
    else:
        d_star, j_star, p_star = min(grid, key=grid.get)
    best = grid[(d_star, j_star, p_star)]
    mis = [v for (d, j, p), v in grid.items()
           if d > d_star + j_star or d + j < d_star]
    mis_best = min(mis) if mis else float("inf")
    promote = (d_star > 0 and best <= promote_resid
               and best <= margin * mis_best)
    decided = ("promote" if promote
               else "defer" if best <= promote_resid * 1.5
               else "reject")
    return (LagProposal(
                name="DeliveryWindowLeaky", lag=d_star, err=best,
                err0=grid.get((0, 0, 0.0), float("inf")), n=len(eps),
                scores={f"{d}+{j}+{p}": v for (d, j, p), v
                        in grid.items()},
                decided=decided,
                runner_up_err=mis_best),
            j_star, p_star, grid)


def scan_delivery_window(records, max_lag: int = MAX_LAG,
                         max_jitter: int = 5,
                         promote_resid: float = 0.15,
                         margin: float = 0.5,
                         w_lo: int = 0):
    """Joint (d,j) detector. Returns (LagProposal, j_hat, grid)."""
    return _scan_window_eps(_flow_pairs(records), max_lag, max_jitter,
                            promote_resid, margin, w_lo)


def _scan_window_eps(eps, max_lag, max_jitter, promote_resid, margin,
                     w_lo):
    grid = {}
    for d in range(0, max_lag + 1):
        for j in range(0, max_jitter + 1):
            rs = [_window_match_resid(ep["O"], ep["A"], d, j, w_lo)
                  for ep in eps]
            grid[(d, j)] = float(np.mean(rs)) if rs else float("inf")
    # Parsimony selection: matching only tests CONTAINMENT, so wider
    # windows always score ~0 (any [d,d+j] containing the true
    # support matches). The true support is the NARROWEST window
    # that still matches — pick min jitter width j among low-resid
    # cells, then argmin residual within that tier.
    low = [(d, j) for (d, j), v in grid.items() if v <= promote_resid]
    if low:
        j_min = min(j for _, j in low)
        tier = [(d, j) for (d, j) in low if j == j_min]
        d_star, j_star = min(tier, key=grid.get)
    else:
        d_star, j_star = min(grid, key=grid.get)
    best = grid[(d_star, j_star)]
    # misaligned comparison: best cell whose support does not
    # overlap the winner's [d*, d*+j*]
    mis = [v for (d, j), v in grid.items()
           if d > d_star + j_star or d + j < d_star]
    mis_best = min(mis) if mis else float("inf")
    promote = (d_star > 0 and best <= promote_resid
               and best <= margin * mis_best)
    decided = ("promote" if promote
               else "defer" if best <= promote_resid * 1.5
               else "reject")
    return (LagProposal(
                name="DeliveryWindow", lag=d_star, err=best,
                err0=grid.get((0, 0), float("inf")), n=len(eps),
                scores={f"{d}+{j}": v for (d, j), v in grid.items()},
                decided=decided,
                runner_up_err=mis_best),
            j_star, grid)


def _episodes(records):
    eps, cur = [], None
    for r in records:
        if r["week"] == 0:
            cur = []
            eps.append(cur)
        cur.append(r)
    return eps


def scan_delivery_window_segments(records, split_week: int,
                                  max_lag: int = MAX_LAG,
                                  max_jitter: int = 5):
    """Nonstationarity disambiguator (awi-mech-v13): window-scan the
    early and late regimes of the probe separately. A stationary
    mechanism recovers the same (d,j) in both; a mid-episode step
    D0->D1 promotes at different lags per half — the whole-probe
    scan cannot distinguish that from stationary jitter covering the
    same support, the halves can.

    Early: records truncated at split_week (pre-step landings only).
    Late: FULL order history with arrivals scored only at weeks >=
    split_week + max_lag — pre-step bookings keep their context (they
    are real observable history) but their landings, which all occur
    by split + max_lag, are excluded from scoring."""
    eps_early, eps_late = [], []
    for ep in _episodes(records):
        eps_early.append(
            {"O": [r["ordered"] for r in ep[:split_week]],
             "A": [r["arrived"] for r in ep[:split_week]]})
        eps_late.append(
            {"O": [r["ordered"] for r in ep],
             "A": [r["arrived"] for r in ep]})
    early = _scan_window_eps(eps_early, max_lag, max_jitter,
                             0.15, 0.5, 0)
    late = _scan_window_eps(eps_late, max_lag, max_jitter,
                            0.15, 0.5, split_week + max_lag)
    out = {"early": early, "late": late}
    lo_p, lo_j, _ = early
    hi_p, hi_j, _ = late
    out["drift"] = (lo_p.decided == "promote"
                    and hi_p.decided == "promote"
                    and lo_p.lag != hi_p.lag)
    return out


def _window_match_resid_cond(O, A, d_f, d_s, thr, j=0, w_lo=0):
    """Conditional-window matching (awi-mech-v14/v16): order m's
    window is [m+d_f, m+d_f+j] when O[m] >= thr, [m+d_s, m+d_s+j]
    otherwise — a width-j window per lane (j>0 = jittered lanes,
    awi-mech-v16). Each order's lane is observable — under the true
    (d_f,d_s,j) arrivals stay attributable."""
    W = len(A)
    claimed = [0.0] * W
    unclaimed = 0.0
    order_weeks = sorted(
        (m for m in range(len(O)) if O[m] > 1e-9),
        key=lambda m: m + (d_f if O[m] >= thr else d_s))
    scored = [m for m in order_weeks
              if m + (d_f if O[m] >= thr else d_s) + j <= W - 1
              and m + (d_f if O[m] >= thr else d_s) + j >= w_lo]
    for m in scored:
        d = d_f if O[m] >= thr else d_s
        need = O[m]
        for t in range(max(m + d, w_lo), m + d + j + 1):
            if need <= 1e-9:
                break
            take = min(need, A[t] - claimed[t])
            if take > 0.0:
                claimed[t] += take
                need -= take
        unclaimed += max(0.0, need)
    total_ord = sum(O[m] for m in scored)
    unclaimed_arr = sum(max(0.0, A[t] - claimed[t])
                        for t in range(w_lo, W))
    denom = max(1e-9, total_ord + sum(A[w_lo:]))
    return (unclaimed + unclaimed_arr) / denom


def _window_match_parts_cond(O, A, d_f, d_s, thr, j=0, w_lo=0):
    """Conditional-matching components — same matching as
    _window_match_resid_cond, returns (unclaimed_order,
    unclaimed_arrival, total_scored_order, total_scored_arrival) so
    the lane-aware leaky scan can forgive order-side mass only."""
    W = len(A)
    claimed = [0.0] * W
    unclaimed = 0.0
    order_weeks = sorted(
        (m for m in range(len(O)) if O[m] > 1e-9),
        key=lambda m: m + (d_f if O[m] >= thr else d_s))
    scored = [m for m in order_weeks
              if m + (d_f if O[m] >= thr else d_s) + j <= W - 1
              and m + (d_f if O[m] >= thr else d_s) + j >= w_lo]
    for m in scored:
        d = d_f if O[m] >= thr else d_s
        need = O[m]
        for t in range(max(m + d, w_lo), m + d + j + 1):
            if need <= 1e-9:
                break
            take = min(need, A[t] - claimed[t])
            if take > 0.0:
                claimed[t] += take
                need -= take
        unclaimed += max(0.0, need)
    total_ord = sum(O[m] for m in scored)
    unclaimed_arr = sum(max(0.0, A[t] - claimed[t])
                        for t in range(w_lo, W))
    return unclaimed, unclaimed_arr, total_ord, sum(A[w_lo:])


def _scan_cond_eps(eps, thr, max_lag, max_jitter, promote_resid,
                   margin, w_lo):
    grid = {}
    for d_f in range(1, max_lag + 1):
        for d_s in range(1, max_lag + 1):
            for j in range(0, max_jitter + 1):
                rs = [_window_match_resid_cond(ep["O"], ep["A"],
                                              d_f, d_s, thr, j, w_lo)
                      for ep in eps]
                grid[(d_f, d_s, j)] = float(np.mean(rs)) \
                    if rs else float("inf")
    # parsimony: min j among low-resid cells, then argmin
    low = [(a, b, j) for (a, b, j), v in grid.items()
           if v <= promote_resid]
    if low:
        j_min = min(j for _, _, j in low)
        tier = [(a, b, j) for a, b, j in low if j == j_min]
        d_star = min(tier, key=grid.get)
    else:
        d_star = min(grid, key=grid.get)
    best = grid[d_star]
    mis = [v for (a, b, j), v in grid.items() if a == b]
    mis_best = min(mis) if mis else float("inf")
    promote = (d_star[0] != d_star[1] and best <= promote_resid
               and best <= margin * mis_best)
    decided = ("promote" if promote
               else "defer" if best <= promote_resid * 1.5
               else "reject")
    return (LagProposal(
                name="CondWindow", lag=d_star[1], err=best,
                err0=grid.get((d_star[0], d_star[0], 0), float("inf")),
                n=len(eps), decided=decided, runner_up_err=mis_best,
                scores={f"{a}+{b}+{j}": v
                        for (a, b, j), v in grid.items()}),
            (d_star[0], d_star[1]), d_star[2], grid)


def scan_delivery_window_conditional(records, thr: float,
                                     max_lag: int = MAX_LAG,
                                     max_jitter: int = 0,
                                     promote_resid: float = 0.15,
                                     margin: float = 0.5):
    """Bimodal-delay detector: grid over (d_fast, d_slow) lane windows
    conditioned on order size; max_jitter>0 adds a shared lane width j
    (awi-mech-v16 compound). Returns (LagProposal with lag=d_slow,
    pair (d_f,d_s), j_hat, grid)."""
    return _scan_cond_eps(_flow_pairs(records), thr, max_lag,
                          max_jitter, promote_resid, margin, 0)


def scan_delivery_conditional_segments(records, thr: float,
                                       split_week: int,
                                       max_lag: int = MAX_LAG,
                                       max_jitter: int = 0):
    """Lane-conditional drift detector (awi-mech-v22): conditional
    scan per half-probe. A lane-masked step (the OTHER lane's shared
    support hides it from the pooled segment scan — v22 smoke) shows
    here as different lane pairs per half: early (2,5) vs late (2,6).

    Early: truncated at split_week. Late: full order history, scored
    from split_week + max_lag (pre-step bookings have landed)."""
    eps_early, eps_late = [], []
    for ep in _episodes(records):
        eps_early.append(
            {"O": [r["ordered"] for r in ep[:split_week]],
             "A": [r["arrived"] for r in ep[:split_week]]})
        eps_late.append(
            {"O": [r["ordered"] for r in ep],
             "A": [r["arrived"] for r in ep]})
    early = _scan_cond_eps(eps_early, thr, max_lag, max_jitter,
                           0.15, 0.5, 0)
    late = _scan_cond_eps(eps_late, thr, max_lag, max_jitter,
                          0.15, 0.5, split_week + max_lag)
    lo_p, lo_pair, lo_j, _ = early
    hi_p, hi_pair, hi_j, _ = late
    # The drift signal is the halves DISAGREEING, not each half's
    # promote confidence: a real step on a sparse lane leaves the
    # late half's argmin moved but its margin thin (defer-level).
    # Requiring two promotes loses that signal; requiring only that
    # neither half rejects keeps a specificity floor.
    half_ok = lambda p: p.decided in ("promote", "defer")
    drift = (half_ok(lo_p) and half_ok(hi_p)
             and (lo_pair != hi_pair or lo_j != hi_j))
    return {"early": early, "late": late, "drift": drift}


def scan_delivery_conditional_leaky(records, thr: float,
                                    max_lag: int = MAX_LAG,
                                    max_jitter: int = 0,
                                    promote_resid: float = 0.15,
                                    margin: float = 0.5,
                                    p_grid=(0.0, 0.05, 0.1, 0.15,
                                            0.2, 0.25, 0.3, 0.4,
                                            0.5)):
    """Lane-aware leakage (awi-mech-v22): the pooled leaky scan
    forgives what lane-aware matching would explain — jittered
    conditional lanes read as drops. (d_f,d_s,j,p) grid; arrival mass
    never free; fit-quality-aware parsimony as in the pooled version.
    Returns (LagProposal, pair, j_hat, p_hat, grid)."""
    eps = _flow_pairs(records)
    grid = {}
    for d_f in range(1, max_lag + 1):
        for d_s in range(1, max_lag + 1):
            for j in range(0, max_jitter + 1):
                parts = [_window_match_parts_cond(ep["O"], ep["A"],
                                                  d_f, d_s, thr, j)
                         for ep in eps]
                for p in p_grid:
                    rs = [(max(0.0, uo - p * to) + ua)
                          / max(1e-9, to + ta)
                          for uo, ua, to, ta in parts]
                    grid[(d_f, d_s, j, p)] = (
                        float(np.mean(rs)) if rs else float("inf"))
    low = [k for k, v in grid.items() if v <= promote_resid]
    if low:
        r_star = min(grid.values())
        cand = [k for k in low if grid[k] <= 2.0 * r_star + 1e-9]
        p_min = min(p for *_, p in cand)
        tier = [k for k in cand if k[3] == p_min]
        j_min = min(j for _, _, j, _ in tier)
        tier = [k for k in tier if k[2] == j_min]
        d_f, d_s, j_star, p_star = min(tier, key=grid.get)
    else:
        d_f, d_s, j_star, p_star = min(grid, key=grid.get)
    best = grid[(d_f, d_s, j_star, p_star)]
    mis = [v for (a, b, j, p), v in grid.items()
           if a == b and p == p_star]
    mis_best = min(mis) if mis else float("inf")
    promote = (d_f != d_s and best <= promote_resid
               and best <= margin * mis_best)
    decided = ("promote" if promote
               else "defer" if best <= promote_resid * 1.5
               else "reject")
    return (LagProposal(
                name="CondLeaky", lag=d_s, err=best,
                err0=grid.get((d_f, d_f, 0, 0.0), float("inf")),
                n=len(eps), decided=decided, runner_up_err=mis_best,
                scores={f"{a}+{b}+{j}+{p}": v
                        for (a, b, j, p), v in grid.items()}),
            (d_f, d_s), j_star, p_star, grid)


class PipeLagConditional:
    """Conditional-delay compose (awi-mech-v14): order booked at m
    lands at m+d_f if it was large (>= thr), m+d_s if small. Predicts
    arrived_{t+1} = O[w-d_f]*1[O[w-d_f]>=thr]
                  + O[w-d_s]*1[O[w-d_s]<thr]."""

    def __init__(self, d_fast: int, d_slow: int, thr: float):
        self.d_f, self.d_s, self.thr = d_fast, d_slow, thr

    @classmethod
    def fit(cls, records, d_fast: int, d_slow: int, thr: float):
        return cls(d_fast, d_slow, thr)

    def next_units(self, r, ctx=None):
        hist = (ctx or {}).get("ord_seq", r["ord_seq"])
        w = r["week"] + 1
        val = 0.0
        m_f, m_s = w - self.d_f, w - self.d_s
        if 0 <= m_f < len(hist) and hist[m_f] >= self.thr:
            val += hist[m_f]
        if 0 <= m_s < len(hist) and hist[m_s] < self.thr:
            val += hist[m_s]
        return val

    def next_bin(self, r, ctx=None):
        return to_arrived_bin(self.next_units(r, ctx))


class PipeLagConditionalJitter:
    """Conditional+jitter compound compose (awi-mech-v16): order m
    booked large lands at m+d_f+U{0..j}, small at m+d_s+U{0..j}.
    Candidates for arrival at w: per lane, m in [w-d-j, w-d] whose
    size matches the lane — modal bin over enumerated configs."""

    def __init__(self, d_fast: int, d_slow: int, thr: float,
                 jitter: int):
        self.d_f, self.d_s, self.thr, self.jitter = \
            d_fast, d_slow, thr, jitter

    @classmethod
    def fit(cls, records, d_fast, d_slow, thr, jitter):
        return cls(d_fast, d_slow, thr, jitter)

    def next_units(self, r, ctx=None):
        hist = (ctx or {}).get("ord_seq", r["ord_seq"])
        w = r["week"] + 1
        j, p = self.jitter, 1.0 / (self.jitter + 1)
        cand = []
        for m in range(max(0, w - self.d_f - j),
                       min(len(hist), w - self.d_f + 1)):
            if hist[m] >= self.thr and w - m - self.d_f <= j:
                cand.append((hist[m], p))
        for m in range(max(0, w - self.d_s - j),
                       min(len(hist), w - self.d_s + 1)):
            if 0 < hist[m] < self.thr and w - m - self.d_s <= j:
                cand.append((hist[m], p))
        bin_mass = {}
        n = len(cand)
        for mask in range(1 << n):
            val, pr = 0.0, 1.0
            for k, (o, pk) in enumerate(cand):
                if mask >> k & 1:
                    val += o
                    pr *= pk
                else:
                    pr *= (1.0 - pk)
            b = to_arrived_bin(val)
            bin_mass[b] = bin_mass.get(b, 0.0) + pr
        best = max(bin_mass.items(), key=lambda kv: (kv[1], kv[0]))
        return best[0] * ARR_BIN

    def next_bin(self, r, ctx=None):
        return int(self.next_units(r, ctx) / ARR_BIN)


def _ep_argmin_dj(ep, max_lag, max_jitter, promote_resid=0.15):
    """Per-episode (d,j) argmin with min-j parsimony — same selection
    rule as the pooled scan."""
    rs = {(d, j): _window_match_resid(ep["O"], ep["A"], d, j)
          for d in range(1, max_lag + 1)
          for j in range(0, max_jitter + 1)}
    low = [k for k, v in rs.items() if v <= promote_resid]
    if low:
        j_min = min(j for _, j in low)
        tier = [k for k in low if k[1] == j_min]
        d_hat, j_hat = min(tier, key=rs.get)
    else:
        d_hat, j_hat = min(rs, key=rs.get)
    return d_hat, j_hat, rs[(d_hat, j_hat)]


def scan_delivery_lanes(records, max_lag: int = MAX_LAG,
                        promote_resid: float = 0.15,
                        max_jitter: int = 0):
    """Latent-lane detector (awi-mech-v17/v18): each episode is
    internally consistent under ONE (d,j) — score per-episode argmin
    over the window grid. Latent mixture: most episodes clean AND
    their argmin lags split into >=2 supported clusters. Uniform
    jitter leaves every episode's residual elevated (the full spread
    shows inside every episode) -> few clean -> reject.
    max_jitter>0 (v18): per-episode (d,j) pairs — lanes carry jitter."""
    eps = _flow_pairs(records)
    per_ep = []
    for ep in eps:
        rs = {(d, j): _window_match_resid(ep["O"], ep["A"], d, j)
              for d in range(1, max_lag + 1)
              for j in range(0, max_jitter + 1)}
        low = [k for k, v in rs.items() if v <= promote_resid]
        if low:
            j_min = min(j for _, j in low)
            tier = [k for k in low if k[1] == j_min]
            d_hat, j_hat = min(tier, key=rs.get)
        else:
            d_hat, j_hat = min(rs, key=rs.get)
        # lane margin: winner's edge over every other LANE at its own
        # width. A true-lane episode's data genuinely does not fit the
        # other lanes (margin ~0.5); a uniform-jitter episode's argmin
        # is a flat-landscape slice of one shared support (margin ~0).
        alt = min((rs[(d, j_hat)] for d in range(1, max_lag + 1)
                   if d != d_hat), default=float("inf"))
        margin = alt - rs[(d_hat, j_hat)]
        per_ep.append({"d": d_hat, "j": j_hat, "resid": rs[(d_hat, j_hat)],
                       "margin": margin})
    clean = [e for e in per_ep if e["resid"] <= promote_resid]
    frac_clean = len(clean) / max(1, len(per_ep))
    shares = {}
    for e in clean:
        shares[e["d"]] = shares.get(e["d"], 0) + 1
    lanes = sorted(d for d, n in shares.items()
                   if n >= max(2, int(0.25 * max(1, len(clean)))))
    j_mode = (int(np.median([e["j"] for e in clean])) if clean else 0)
    med_margin = (float(np.median([e["margin"] for e in clean]))
                  if clean else 0.0)
    decided = ("promote"
               if (frac_clean >= 0.6 and len(lanes) >= 2
                   and med_margin >= promote_resid)
               else "defer" if frac_clean >= 0.6 and lanes
               else "reject")
    return (LagProposal(
                name="LaneMix", lag=lanes[0] if lanes else 0,
                err=frac_clean, err0=0.0, n=len(eps),
                decided=decided, runner_up_err=med_margin,
                scores={str(d): n for d, n in shares.items()}),
            lanes, j_mode, per_ep)


_SKIP_ACTIONS = (5, 9)     # RAISE (amount hidden), KILL (terminal)


def economy_flow_pairs(records):
    """Economy-ontology adapter (awi-mech-v23): map economy records to
    the warehouse (O, A) flow-pair format so the window-matching
    detector family runs on settle-lag data.

    O[m] = rev_seq[m] — revenue BILLED at month m (the "order").
    A[t] = realized cash inflow at t = cash_next - cash_t + burn_next
    + spend — DERIVED, not directly observed: it is None on RAISE /
    KILL / gated transitions (arrival channel has holes -> A=0,
    M[t]=False)."""
    eps, cur = [], None
    for r in records:
        if r["t"] == 0:
            cur = {"O": [], "A": [], "M": []}
            eps.append(cur)
        cur["O"] = list(r["rev_seq"])
        ok = not (r["action"] in _SKIP_ACTIONS or r["gated"])
        cur["M"].append(ok)
        cur["A"].append(float(r["cash_next"] - r["cash_t"]
                              + r["burn_next"] + r["spend"])
                        if ok else 0.0)
    # pad O to the arrival axis length (O accumulates only through t)
    for ep in eps:
        while len(ep["O"]) < len(ep["A"]):
            ep["O"].append(0.0)
    return eps


def _window_match_resid_masked(O, A, M, d, j, w_lo: int = 0):
    """Masked variant of _window_match_resid (awi-mech-v24): M[t]=False
    marks an UNVERIFIABLE arrival week (channel hole), which is
    different from A[t]=0 (verified no arrival). An order is scored
    only if its whole claim window is verifiable — mass that could
    have landed on a masked week is unverifiable, not unmatched.
    Masked weeks contribute no arrival mass to either side."""
    W = len(A)
    claimed = [0.0] * W
    unclaimed = 0.0
    order_weeks = sorted((m for m in range(len(O)) if O[m] > 1e-9
                          and m + d + j <= W - 1
                          and m + d + j >= w_lo
                          and all(M[t] for t in
                                  range(max(m + d, w_lo),
                                        m + d + j + 1))),
                         key=lambda m: m + d + j)
    for m in order_weeks:
        need = O[m]
        for t in range(max(m + d, w_lo), m + d + j + 1):
            if need <= 1e-9:
                break
            take = min(need, A[t] - claimed[t])
            if take > 0.0:
                claimed[t] += take
                need -= take
        unclaimed += max(0.0, need)
    total_ord = sum(O[m] for m in order_weeks)
    unclaimed_arr = sum(max(0.0, A[t] - claimed[t])
                        for t in range(w_lo, W) if M[t])
    denom = max(1e-9, total_ord
                + sum(A[t] for t in range(w_lo, W) if M[t]))
    return (unclaimed + unclaimed_arr) / denom, len(order_weeks)


def scan_delivery_window_masked(records, max_lag: int = MAX_LAG,
                                max_jitter: int = 3,
                                promote_resid: float = 0.15,
                                margin: float = 0.5,
                                min_scored: int = 4):
    """Hole-tolerant joint (d,j) detector (awi-mech-v24). Episodes may
    carry a validity mask M (economy_flow_pairs); missing M -> all
    True (warehouse-compatible). Defers when fewer than min_scored
    orders are verifiable under the candidate window — the evidence
    floor. Returns (LagProposal, j_hat, scored_frac, grid)."""
    eps = _flow_pairs(records)
    grid, scored = {}, {}
    for d in range(0, max_lag + 1):
        for j in range(0, max_jitter + 1):
            rs, ns = [], []
            for ep in eps:
                M = ep.get("M") or [True] * len(ep["A"])
                r, n = _window_match_resid_masked(
                    ep["O"], ep["A"], M, d, j)
                rs.append(r)
                ns.append(n)
            grid[(d, j)] = float(np.mean(rs)) if rs else float("inf")
            scored[(d, j)] = float(np.mean(ns)) if ns else 0.0
    # same parsimony as _scan_window_eps: containment only, so the
    # true support is the NARROWEST matching window — min j among
    # low-resid cells, then argmin.
    low = [(d, j) for (d, j), v in grid.items() if v <= promote_resid]
    if low:
        j_min = min(j for _, j in low)
        tier = [(d, j) for (d, j) in low if j == j_min]
        d_star, j_star = min(tier, key=grid.get)
    else:
        d_star, j_star = min(grid, key=grid.get)
    best = grid[(d_star, j_star)]
    mis = [v for (d, j), v in grid.items()
           if d > d_star + j_star or d + j < d_star]
    mis_best = min(mis) if mis else float("inf")
    enough = scored[(d_star, j_star)] >= min_scored
    promote = (d_star > 0 and best <= promote_resid
               and best <= margin * mis_best and enough)
    decided = ("promote" if promote
               else "defer" if best <= promote_resid * 1.5
               else "reject")
    return (LagProposal(
                name="DeliveryWindowMasked", lag=d_star, err=best,
                err0=grid.get((0, 0), float("inf")), n=len(eps),
                scores={f"{d}+{j}": v for (d, j), v in grid.items()},
                decided=decided,
                runner_up_err=mis_best),
            j_star, scored[(d_star, j_star)], grid)


def classify_delivery(records, thr: float = 18.0,
                      split_week: int | None = None,
                      max_jitter: int = 3):
    """Unified mechanism-CLASS detector (awi-mech-v21): the v9-v20
    scans each answer one decomposition; the mechanism class emerges
    from their disagreement pattern. Every scan runs — compounds are
    flag UNIONS, not either/or.

    Specific scans (lanes/conditional/drift/leaky) fire flags; the
    whole-window baseline only fires when nothing specific explained
    the data — on conditional/latent/drift data its promote is the
    containment artifact (a covering window is not the mechanism).

    Returns {"class": "+".join(flags), "flags", "detail"}. Classes:
    stationary, jitter, conditional(+jitter), latent(+jitter),
    drift, leaky(+jitter), and unions thereof."""
    flags, detail = [], {}
    lprop, lanes, j_mode, _ = scan_delivery_lanes(
        records, max_jitter=max_jitter)
    detail["lanes"] = {"lanes": lanes, "j": j_mode,
                       "decided": lprop.decided}
    if lprop.decided == "promote":
        flags.append("latent")
        if j_mode > 0:
            flags.append("jitter")
    cprop, pair, cj, _ = scan_delivery_window_conditional(
        records, thr=thr, max_jitter=max_jitter)
    detail["conditional"] = {"pair": list(pair), "j": cj,
                             "decided": cprop.decided}
    cond_ok = cprop.decided == "promote"
    if cond_ok:
        flags.append("conditional")
        if cj > 0:
            flags.append("jitter")
    # Drift + leakage run LANE-AWARE when a covariate explains the
    # bimodal delay: the pooled matchers' unmatched mass is lane-
    # confounded (v22: pooled leaky false-fires on jittered lanes;
    # pooled segments can't see a step on one lane — the other lane's
    # shared support masks it).
    if cond_ok:
        if split_week is not None:
            cseg = scan_delivery_conditional_segments(
                records, thr=thr, split_week=split_week,
                max_jitter=max_jitter)
            lo_p, lo_pair, lo_j, _ = cseg["early"]
            hi_p, hi_pair, hi_j, _ = cseg["late"]
            detail["segments"] = {
                "early": [list(lo_pair), lo_j, lo_p.decided],
                "late": [list(hi_pair), hi_j, hi_p.decided],
                "drift": cseg["drift"], "lane_aware": True}
            if cseg["drift"]:
                flags.append("drift")
        clprop, clpair, clj, clp, _ = \
            scan_delivery_conditional_leaky(
                records, thr=thr, max_jitter=max_jitter)
        detail["leaky"] = {"pair": list(clpair), "j": clj,
                           "p": clp, "decided": clprop.decided,
                           "lane_aware": True}
        if clprop.decided == "promote" and clp > 0:
            flags.append("leaky")
    else:
        if split_week is not None:
            seg = scan_delivery_window_segments(
                records, split_week=split_week,
                max_jitter=max_jitter)
            lo_p, lo_j, _ = seg["early"]
            hi_p, hi_j, _ = seg["late"]
            detail["segments"] = {
                "early": [lo_p.lag, lo_j, lo_p.decided],
                "late": [hi_p.lag, hi_j, hi_p.decided],
                "drift": seg["drift"]}
            if seg["drift"]:
                flags.append("drift")
                if lo_j > 0 or hi_j > 0:
                    flags.append("jitter")
        kprop, kj, kp, _ = scan_delivery_window_leaky(
            records, max_jitter=max_jitter)
        detail["leaky"] = {"d": kprop.lag, "j": kj, "p": kp,
                           "decided": kprop.decided}
        if kprop.decided == "promote" and kp > 0:
            flags.append("leaky")
            if kj > 0:
                flags.append("jitter")
    prop, j_hat, _ = scan_delivery_window(records,
                                          max_jitter=max_jitter)
    detail["window"] = {"d": prop.lag, "j": j_hat,
                        "decided": prop.decided}
    if not flags and prop.decided == "promote":
        flags.append("stationary" if j_hat == 0 else "jitter")
    cls = "+".join(dict.fromkeys(flags)) if flags else "undetected"
    return {"class": cls, "flags": sorted(set(flags)),
            "detail": detail}


class PipeLagLaneJitterAdaptive:
    """Deployable latent lane+jitter compose (awi-mech-v18): per
    record, run the (d,j) argmin over the episode's realized prefix
    (orders + arrivals through week t), then modal-bin predict."""

    def __init__(self, lanes, max_jitter=3):
        self.lanes = list(lanes)
        self.max_jitter = max_jitter

    @classmethod
    def fit(cls, records, lanes, max_jitter=3):
        return cls(lanes, max_jitter)

    def next_units(self, r, ctx=None):
        c = ctx or {}
        hist_o = c.get("ord_seq", r["ord_seq"])
        hist_a = c.get("arr_seq", r.get("arr_seq") or [])
        ep = {"O": hist_o, "A": hist_a}
        lanes = self.lanes or list(range(1, MAX_LAG + 1))
        rs = {(d, j): _window_match_resid(ep["O"], ep["A"], d, j)
              for d in lanes for j in range(self.max_jitter + 1)}
        d_hat, j_hat = min(rs, key=rs.get)
        jit = PipeLagJitter(d_hat, j_hat)
        return jit.next_units(r, ctx)

    def next_bin(self, r, ctx=None):
        return int(self.next_units(r, ctx) / ARR_BIN)


class PipeLagLaneOracle:
    """Oracle arm: reads the episode's hidden lane_delay field."""

    def next_units(self, r, ctx=None):
        d = r.get("lane_delay") or 1
        hist = (ctx or {}).get("ord_seq", r["ord_seq"])
        idx = r["week"] + 1 - d
        return hist[idx] if 0 <= idx < len(hist) else 0.0

    def next_bin(self, r, ctx=None):
        return to_arrived_bin(self.next_units(r, ctx))


class PipeLagLaneAdaptive:
    """Deployable latent-lane compose (awi-mech-v17): infer the
    episode's lane online from realized (order, arrival) pairs —
    candidates' window residuals over history, argmin — then predict
    next week's arrival from that lane. Uses only observable
    history; the lane marker stays hidden."""

    def __init__(self, lanes):
        self.lanes = list(lanes)

    @classmethod
    def fit(cls, records, lanes):
        return cls(lanes)

    def _lane(self, r, hist_o, hist_a):
        best, bres = self.lanes[0], float("inf")
        for d in self.lanes:
            err, n = 0.0, 0
            for w in range(len(hist_a)):
                m = w - d
                if 0 <= m < len(hist_o):
                    err += abs(hist_a[w] - hist_o[m])
                    n += 1
            if n and err / n < bres:
                best, bres = d, err / n
        return best

    def next_units(self, r, ctx=None):
        c = ctx or {}
        hist_o = c.get("ord_seq", r["ord_seq"])
        hist_a = c.get("arr_seq", r.get("arr_seq") or [])
        d = self._lane(r, hist_o, hist_a)
        idx = r["week"] + 1 - d
        return hist_o[idx] if 0 <= idx < len(hist_o) else 0.0

    def next_bin(self, r, ctx=None):
        return to_arrived_bin(self.next_units(r, ctx))


class PipeLagStepJitter:
    """Compound compose (awi-mech-v15): step D0->D1 at `step` AND
    jitter U{0..j} co-active. Order booked at m lands at m+d(m)+U{0,j}.
    Candidates for arrival at w: m in [w-d0-j, w-d0] with m < step,
    plus m in [w-d1-j, w-d1] with m >= step — each contributes with
    prob 1/(j+1) when its draw lands exactly on w. Modal bin over the
    enumerated configuration, same 0/1-loss argument as
    PipeLagJitter."""

    def __init__(self, d0: int, d1: int, step: int, jitter: int):
        self.d0, self.d1, self.step, self.jitter = d0, d1, step, jitter

    @classmethod
    def fit(cls, records, d0, d1, step, jitter):
        return cls(d0, d1, step, jitter)

    def next_units(self, r, ctx=None):
        hist = (ctx or {}).get("ord_seq", r["ord_seq"])
        w = r["week"] + 1
        j, p = self.jitter, 1.0 / (self.jitter + 1)
        cand = []
        for m in range(max(0, w - self.d0 - j),
                       min(len(hist), w - self.d0 + 1)):
            if m < self.step and hist[m] > 0 and \
                    w - m - self.d0 <= j:
                cand.append((hist[m], p))
        for m in range(max(self.step, w - self.d1 - j),
                       min(len(hist), w - self.d1 + 1)):
            if hist[m] > 0 and w - m - self.d1 <= j:
                cand.append((hist[m], p))
        bin_mass = {}
        n = len(cand)
        for mask in range(1 << n):
            val, pr = 0.0, 1.0
            for k, (o, pk) in enumerate(cand):
                if mask >> k & 1:
                    val += o
                    pr *= pk
                else:
                    pr *= (1.0 - pk)
            b = to_arrived_bin(val)
            bin_mass[b] = bin_mass.get(b, 0.0) + pr
        best = max(bin_mass.items(), key=lambda kv: (kv[1], kv[0]))
        return best[0] * ARR_BIN

    def next_bin(self, r, ctx=None):
        return int(self.next_units(r, ctx) / ARR_BIN)


class PipeLagStep:
    """Step-delay compose (awi-mech-v13): order booked at week m
    arrives at m + d(m), d(m) = d0 for m < step, d1 for m >= step —
    in-flight orders keep their booked arrival week. Predicts
    arrived_{t+1} by summing the (at most one) order from each regime
    scheduled to land then."""

    def __init__(self, d0: int, d1: int, step: int):
        self.d0, self.d1, self.step = d0, d1, step

    @classmethod
    def fit(cls, records, d0: int, d1: int, step: int):
        return cls(d0, d1, step)

    def next_units(self, r, ctx=None):
        hist = (ctx or {}).get("ord_seq", r["ord_seq"])
        w = r["week"] + 1
        val = 0.0
        m0, m1 = w - self.d0, w - self.d1
        if 0 <= m0 < len(hist) and m0 < self.step:
            val += hist[m0]
        if self.step <= m1 < len(hist):
            val += hist[m1]
        return val

    def next_bin(self, r, ctx=None):
        return to_arrived_bin(self.next_units(r, ctx))


class PipeLagRamp:
    """Ramp-delay compose (awi-mech-v19): order booked at week m
    arrives at m + d(m), d(m) = d0 for m < step, then
    min(d1, d0 + (m - step) // ramp) for m >= step — a staircase of
    micro-regimes. Predicts arrived_{t+1} by summing every booked
    order whose arrival week lands at t+1."""

    def __init__(self, d0: int, d1: int, step: int, ramp: int):
        self.d0, self.d1, self.step, self.ramp = d0, d1, step, ramp

    @classmethod
    def fit(cls, records, d0: int, d1: int, step: int, ramp: int):
        return cls(d0, d1, step, ramp)

    def _delay(self, m: int) -> int:
        if m < self.step:
            return self.d0
        return int(min(self.d1, self.d0 + (m - self.step) // self.ramp))

    def next_units(self, r, ctx=None):
        hist = (ctx or {}).get("ord_seq", r["ord_seq"])
        w = r["week"] + 1
        return sum(q for m, q in enumerate(hist)
                   if m + self._delay(m) == w)

    def next_bin(self, r, ctx=None):
        return to_arrived_bin(self.next_units(r, ctx))


def _wh_features(r):
    return np.array([r["on_hand"] / 200.0, r["sales"] / 50.0,
                     r["demand"] / 50.0, r["ordered"] / 50.0,
                     r["arrived"] / 50.0, r["week"] / 26.0, 1.0])


def _targetable(records):
    """Records whose next_arrived is known (not episode-final)."""
    return [r for r in records if r.get("next_arrived") is not None]


class RidgeWarehouse:
    """Plain ridge on record features -> next week's arrived bin.
    A stale fit on D=1 data learns arrived_{t+1} ~ ordered_t; under a
    shifted pipeline delay that association is systematically wrong —
    the load-bearing surface for the mechanism."""

    B = ARR_BMAX + 1

    def __init__(self, w):
        self.w = w

    @staticmethod
    def to_bin(units):
        return to_arrived_bin(units)

    @classmethod
    def fit(cls, records, lam: float = 1.0):
        recs = _targetable(records)
        X = np.stack([_wh_features(r) for r in recs])
        Y = np.array([cls.to_bin(r["next_arrived"]) for r in recs])
        A = X.T @ X + lam * np.eye(X.shape[1])
        w = np.linalg.solve(A, X.T @ Y)
        return cls(w)

    def next_bin(self, r, ctx=None):
        return int(np.clip(round(_wh_features(r) @ self.w), 0,
                           self.B - 1))

    def next_units(self, r, ctx=None):
        return self.next_bin(r) * ARR_BIN


class PersistWarehouse:
    """arrived_{t+1} = arrived_t (observed inflow persists)."""

    def next_bin(self, r, ctx=None):
        return to_arrived_bin(r["arrived"])

    def next_units(self, r, ctx=None):
        return r["arrived"]


class PipeLagTransition:
    """Structural compose: arrived_{t+1} = ordered_{t+1-D} — the
    discovered pipeline identity, an exact equation where the stale
    ridge only had a lag-1 association."""

    def __init__(self, lag):
        self.lag = lag

    @classmethod
    def fit(cls, records, lag: int):
        return cls(lag)

    def next_units(self, r, ctx=None):
        d = self.lag
        hist = (ctx or {}).get("ord_seq", r["ord_seq"])
        # arrived_{t+1} = ordered_{t+1-D}: index t+1-D in ord_seq
        # (ord_seq[k] = order placed during week k)
        idx = r["week"] + 1 - d
        return hist[idx] if 0 <= idx < len(hist) else 0.0

    def next_bin(self, r, ctx=None):
        return to_arrived_bin(self.next_units(r, ctx))


class PipeLagJitter:
    """Jitter-law compose (awi-mech-v7): under a stochastic delay
    t+D+U{0..j}, next week's arrival is a sum over the last j+1 weeks'
    orders gated by independent jitter draws:
        arrived_{t+1} = sum_{k=0..j} ordered_{t+1-D-k} * 1[k_{..}=k]
    Enumerates the 2^{j+1} arrival configurations with their
    probabilities and returns the MODAL bin — the Bayes predictor for
    bin-miss (the expectation is optimal only under squared error and
    loses on 0/1 loss; measured in the v7 unit test)."""

    def __init__(self, lag, jitter, probs=None):
        self.lag = lag
        self.jitter = jitter
        self.probs = probs or [1.0 / (jitter + 1)] * (jitter + 1)

    @classmethod
    def fit(cls, records, lag: int, jitter: int):
        return cls(lag, jitter)

    def next_units(self, r, ctx=None):
        """Modal arrival value (units) over enumerated jitter configs."""
        hist = (ctx or {}).get("ord_seq", r["ord_seq"])
        cand = []
        for k, p in enumerate(self.probs):
            idx = r["week"] + 1 - self.lag - k
            cand.append((hist[idx] if 0 <= idx < len(hist) else 0.0, p))
        # each candidate either contributes its full order (its jitter
        # draw equals k) or nothing; independent draws
        bin_mass = {}
        n = len(cand)
        for mask in range(1 << n):
            val, pr = 0.0, 1.0
            for k, (o, p) in enumerate(cand):
                if mask >> k & 1:
                    val += o
                    pr *= p
                else:
                    pr *= (1.0 - p)
            b = to_arrived_bin(val)
            bin_mass[b] = bin_mass.get(b, 0.0) + pr
        best = max(bin_mass.items(), key=lambda kv: (kv[1], kv[0]))
        return best[0] * ARR_BIN

    def next_bin(self, r, ctx=None):
        return int(self.next_units(r, ctx) / ARR_BIN)


def expected_inbound(ord_seq, t, d, j, K):
    """E[arrival mass during weeks t+1 .. t+K] under the jitter law
    U{0..j} at delay d. Only orders already placed (weeks <= t)
    contribute — computable from ord_seq without oracle access.
    Deep-queue credit for the reorder policy (awi-mech-v10)."""
    p = 1.0 / (j + 1)
    tot = 0.0
    for m, o in enumerate(ord_seq):
        if m > t or o <= 0.0:
            continue
        for k in range(j + 1):
            if t + 1 <= m + d + k <= t + K:
                tot += p * o
    return tot


def validate_warehouse(base, candidate, records, ctx=None):
    """TEST stage: candidate promotes only if it does not regress vs
    base on held-out next-arrived bins."""
    bm = cm = n = 0
    for r in _targetable(records):
        real = to_arrived_bin(r["next_arrived"])
        bm += base.next_bin(r) != real
        cm += candidate.next_bin(r, ctx(r) if ctx else None) != real
        n += 1
    n = max(1, n)
    return {"promote": bool(cm <= bm), "base_miss": bm / n,
            "cand_miss": cm / n}
