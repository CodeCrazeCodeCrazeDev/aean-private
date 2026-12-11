"""AWI model constructor — mechanism library + detection + composition.

Finite candidate grammar (mandate §5 — no code generation):
    SettlementDelay(d), d in 0..MAX_LAG — billed revenue reaches cash d
    months late. Detection exploits the cash accounting identity:

        inflow_t = cash_{t+1} - cash_t + burn_{t+1} + spend_t
                 = revenue_{t-D}          (under the true delay D)

    err(d) = median |inflow_t - revenue_{t-d}|  over identifiable
             transitions (RAISE / KILL / gated months excluded — inflow
             there is not identifiable from observable quantities).

Composition (ConstructedTransition): keep the base ridge for every field
except cash, which is predicted by the discovered accounting equation
    cash_{t+1} = cash_t - spend_t + rev_{t-d*} - burn_t(+)
in normalized feature units, re-binned. A structural compose, not a
feature stack — the mechanism becomes part of the transition function.
LagFeatureRidge is the alternative compose: same data, lag columns added
to the ridge design matrix instead of a hardwired equation.
"""
import numpy as np
import torch
from dataclasses import dataclass, field

from belief.forecaster import RidgeTransition, _features_one, featurize
from env.economy import N_STATE_FIELDS, BINS_PER_FIELD

F, B = N_STATE_FIELDS, BINS_PER_FIELD
_FIELD_OFFSETS = np.arange(F) * B

MAX_LAG = 6
PROMOTE_MAX = 0.6          # err(d*) must beat err(0) by this factor
MIN_SETTLEMENT_OBSERVATIONS = 3  # basic evidence floor, not a confidence guarantee
SETTLEMENT_TIE_FRACTION = 0.2
_SKIP_ACTIONS = (5, 9)     # RAISE (amount hidden), KILL (terminal)


def _inflow(rec: dict) -> float | None:
    """Realized cash inflow for this transition, or None if not
    identifiable from observable quantities."""
    if rec["action"] in _SKIP_ACTIONS or rec["gated"]:
        return None
    return (rec["cash_next"] - rec["cash_t"] + rec["burn_next"]
            + rec["spend"])


def scan_settle_lag(records: list, max_lag: int = MAX_LAG) -> "MechanismProposal":
    """Recommend a delay only with enough evidence and a separated best fit.

    Exact ties (including zero), near ties within 20%, and roundoff-sized
    differences defer. The evidence floor counts usable transitions, not
    independent experiments. 'promote' is a research recommendation only;
    held-out prediction/decision checks and authority remain separate gates.
    """
    if type(max_lag) is not int or not 0 <= max_lag <= MAX_LAG:
        raise ValueError('max_lag must be an integer within the finite grammar')
    rows = []
    scale = 0.0
    for rec in records:
        inf = _inflow(rec)
        if inf is not None:
            t, revenues = rec['t'], rec['rev_seq']
            if type(t) is not int or t < 0 or len(revenues) <= t:
                raise ValueError('complete nonnegative observation time/history required')
            candidates = [revenues[t-d] if t >= d else 0.0 for d in range(max_lag+1)]
            if not np.isfinite(inf) or not all(np.isfinite(v) for v in candidates):
                raise ValueError('nonfinite settlement evidence')
            scale = max(scale, abs(inf), *(abs(v) for v in candidates))
            rows.append((rec, inf))
    errs = {}
    for d in range(max_lag + 1):
        es = []
        for rec, inf in rows:
            idx = rec["t"] - d
            rev = rec["rev_seq"][idx] if idx >= 0 else 0.0
            es.append(abs(inf - rev))
        errs[d] = float(np.median(es)) if es else float("inf")
    d_star = min(errs, key=errs.get)
    promote = (d_star > 0 and errs[0] > 0
               and errs[d_star] <= errs[0] * PROMOTE_MAX)
    second = min((e for d, e in errs.items() if d != d_star),
                 default=float("inf"))
    # Scale with the measured quantities rather than a currency-dependent
    # absolute epsilon. <= includes exact zero and the 20% boundary.
    roundoff = 64 * np.finfo(float).eps * scale
    tied = bool(np.isfinite(second) and second-errs[d_star] <=
                SETTLEMENT_TIE_FRACTION*errs[d_star]+roundoff)
    if len(rows) < MIN_SETTLEMENT_OBSERVATIONS:
        decided, reason = "defer", "insufficient_observations"
    elif tied:
        decided, reason = "defer", "ambiguous_delay"
    elif promote:
        decided, reason = "promote", "separated_delay_candidate"
    else:
        decided, reason = "reject", "no_supported_delay"
    return MechanismProposal(
        name="SettlementDelay", lag=d_star,
        err=errs[d_star], err0=errs[0], n=len(rows), scores=errs,
        decided=decided, runner_up_err=second, reason=reason)


@dataclass
class MechanismProposal:
    name: str
    lag: int
    err: float
    err0: float
    n: int
    scores: dict = field(default_factory=dict)
    decided: str = "reject"    # promote | defer | reject
    basis: str = "inferred"    # detected from residuals, never ground truth
    runner_up_err: float = float("inf")
    reason: str = ""


def _cash_bin(cash_norm: float) -> int:
    return min(B - 1, max(0, int(cash_norm * B)))


class ConstructedTransition:
    """Base ridge + discovered mechanism wired into the cash field.

    Predicts cash_{t+1} = cash_t - spend + rev_{t-lag} - burn_t using
    CURRENT observed burn (burn is slow-moving; persistence approx).
    For RAISE months the inflow is unidentifiable -> cash falls back to
    the base ridge. All other fields come from the base ridge unchanged.
    """

    def __init__(self, base: RidgeTransition, lag: int):
        self.base = base
        self.lag = lag

    def next_bins(self, obs, a, p, ctx: dict | None = None):
        nb = self.base.next_bins(obs, a, p)
        if self.lag <= 0 or a == 5:
            return nb
        ctx = ctx or {}
        feat = ctx.get("feat")
        rev_hist = ctx.get("rev_hist", [])
        if feat is None:
            return nb
        cash_t = feat[0] * 5.0                    # obs feat 0 = cash/5
        burn_t = feat[7] * 2.0                    # obs feat 7 = burn/2
        t = len(rev_hist)                         # decision month
        idx = t - self.lag
        rev_lag = rev_hist[idx] if 0 <= idx < len(rev_hist) else 0.0
        spend = cash_t * p[0] if a in (1, 2, 6) else 0.0
        cash_next = cash_t - spend + rev_lag - burn_t
        nb[0] = _cash_bin(cash_next / 5.0)
        return nb


def _lag_features(rev_hist: list, lags) -> np.ndarray:
    """Lagged billed revenue (normalized /5) known at decision time.

    rev_hist has length t (months 0..t-1); feature for lag l is the
    revenue billed during month t-l."""
    t = len(rev_hist)
    return np.array([(rev_hist[t - l] / 5.0 if t - l >= 0 else 0.0)
                     for l in lags], dtype=float)


class LagFeatureRidge:
    """Alternative compose: ridge refit with lagged-revenue columns
    appended to the design matrix (feature stack, not equation).
    All candidate lags are provided; the fit weights them."""

    _LAGS = tuple(range(1, MAX_LAG + 1))

    def __init__(self, W, lags):
        self.W = W
        self.lags = lags

    @classmethod
    def fit(cls, records: list, pairs: list, lam: float = 1.0):
        X, _, Y = featurize(pairs)
        E = np.stack([
            _lag_features(r["rev_seq"][:r["t"]], cls._LAGS)
            for r in records])
        Xb = np.hstack([X, E, np.ones((len(X), 1))])
        A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
        W = [np.linalg.solve(A, Xb.T @ np.eye(B)[Y[:, f]])
             for f in range(F)]
        return cls(W, cls._LAGS)

    def next_bins(self, obs, a, p, ctx: dict | None = None):
        x = _features_one(obs, a, p)[:-1]          # strip base bias
        ctx = ctx or {"rev_hist": []}
        xb = np.concatenate(
            [x, _lag_features(ctx["rev_hist"], self.lags), [1.0]])
        return np.array([(xb @ self.W[f]).argmax() for f in range(F)])


# ================= second mechanism family: action latency =================
#
# price_latency_months: commanded price (obs field 10 = price/3) takes
# effect L months late; market responds to effective price. No cash
# accounting identity — the signature is statistical: commanded-price
# changes at month k shift revenue at month k+L. Detection pools
# per-episode (Δprice_k, Δrevenue_{k+l}) cross-correlation; the settle
# scan does NOT fire on this signature (cash inflow stays instant), so
# the two mechanisms are separable — a specificity control.

def _episodes(records):
    eps, cur = [], None
    for r in records:
        if r["t"] == 0:
            cur = {"P": [], "R": [], "A": [], "C": []}
            eps.append(cur)
        cur["P"].append(r["feat"][10] * 3.0)      # commanded price
        cur["R"].append(r["rev_seq"][r["t"]])     # billed revenue
        cur["A"].append(r["action"])              # realized action
        cur["C"].append(r["feat"][12] * 5.0)      # customers level
    return eps


def scan_price_latency(records, max_lag: int = MAX_LAG,
                       min_corr: float = 0.02) -> MechanismProposal:
    """Recover price-action latency: a PRICE action at month m moves
    revenue at month m+L. Pairs (commanded delta P_{m+1}-P_m,
    response R_{m+l}-R_{m+l-1}) over PRICE months only -- the action
    channel is where the signature lives; zero-delta months add noise.
    Lag convention matches the env parameter L."""
    # customers channel: price up -> customers down (unambiguous sign;
    # revenue is sign-degenerate: customers x price effects cancel)
    pairs = {d: [] for d in range(max_lag + 1)}
    for ep in _episodes(records):
        P, C, A = ep["P"], ep["C"], ep["A"]
        for m, a in enumerate(A):
            if a != 0 or m + 1 >= len(P):
                continue
            dp = P[m + 1] - P[m]
            for d in pairs:
                j = m + d
                if 1 <= j < len(C):
                    pairs[d].append((dp, C[j] - C[j - 1]))
    # signed-response score (sparse-event robust): at the true lag,
    # price up -> customers down and vice versa -> score > 0; wrong
    # lags score ~0. Correlation fails here (n too small, sign
    # degenerate). score(d) = -sum(sign(dP)*dC_{k+d}) / sum|dP|.
    scores_ = {}
    for d, xy in pairs.items():
        if len(xy) < 8:
            scores_[d] = 0.0
            continue
        num = -sum((1.0 if a > 0 else -1.0) * b for a, b in xy)
        den = sum(abs(a) for a, _ in xy)
        scores_[d] = num / den if den > 1e-9 else 0.0
    cors = scores_
    l_star = max(cors, key=cors.get)
    promote = (l_star > 0 and cors[l_star] >= min_corr
               and cors[l_star] > max(cors[0] * 1.5, cors[0] + 0.05))
    second = max((c for d, c in cors.items() if d != l_star), default=0.0)
    decided = ("defer" if promote and second > cors[l_star] * 0.9
               else "promote" if promote else "reject")
    return MechanismProposal(
        name="PriceLatency", lag=l_star if decided != "reject" else 0,
        err=cors[l_star], err0=cors[0],
        n=sum(len(v) for v in pairs.values()), scores=cors,
        decided=decided, runner_up_err=second)


class PriceLagRidge:
    """Feature-compose for the latency family: ridge refit with lagged
    COMMANDED-price columns (the effective-price proxies the base obs
    lacks). Same shape as LagFeatureRidge — different mechanism class,
    different composition that works."""

    def __init__(self, W, lags):
        self.W, self.lags = W, lags

    @staticmethod
    def _pf(rec_or_hist, lags):
        fs = (rec_or_hist["feat_seq"] if "feat_seq" in rec_or_hist
              else rec_or_hist)
        t = len(fs) - 1
        return np.array([fs[t - l + 1][10] if t - l + 1 >= 0
                         else fs[0][10] for l in lags], dtype=float)

    @classmethod
    def fit(cls, records, pairs, lags=(3,), lam=1.0):
        X, _, Y = featurize(pairs)
        E = np.stack([cls._pf(r, lags) for r in records])
        Xb = np.hstack([X, E, np.ones((len(X), 1))])
        A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
        return cls([np.linalg.solve(A, Xb.T @ np.eye(B)[Y[:, f]])
                    for f in range(F)], lags)

    def next_bins(self, obs, a, p, ctx: dict | None = None):
        x = _features_one(obs, a, p)[:-1]
        hist = (ctx or {}).get("feat_seq", [np.zeros(F)])
        xb = np.concatenate([x, self._pf(hist, self.lags), [1.0]])
        return np.array([(xb @ self.W[f]).argmax() for f in range(F)])


# ================= third mechanism family: feedback delay =================
#
# spec.feedback_delay: BUILD/BUY/HIRE/PARTNER push their effects into a
# pending queue that lands D months after the action (quality[1],
# reputation[4], team_quality[3]). Hidden spec parameter, not in obs.
# Fingerprint is deterministic like family 1 but on the INPUT side:
# quality only moves via pending landings, so a spend at month m
# produces a clean dQ spike at month m+D and ~zero elsewhere.
# The settle identity does not fire (cash still settles instantly) and
# the price-latency scan does not fire (no price channel) — a third
# separable signature.

_Q_ACTIONS = (1, 2)          # BUILD / BUY: quality-directed spend
MIN_FEEDBACK_EVENTS = 8
MIN_FEEDBACK_RESP = 0.005    # feat units; true bumps ~0.05-0.1


def _fb_episodes(records):
    eps, cur = [], None
    for r in records:
        if r["t"] == 0:
            cur = {"Q": [], "S": [], "A": []}
            eps.append(cur)
        cur["Q"].append(r["feat"][1])                # product_quality
        cur["S"].append(r["spend"] if r["action"] in _Q_ACTIONS
                        else 0.0)                    # spend at month m
        cur["A"].append(r["action"])
    return eps


def scan_feedback_lag(records, max_lag: int = MAX_LAG,
                      min_resp: float = MIN_FEEDBACK_RESP
                      ) -> MechanismProposal:
    """Recover action->state feedback delay: a BUILD/BUY spend at
    month m bumps quality at month m+D. score(d) = spend-weighted
    excess per-step dQ at relative month d over global drift.
    Lag convention matches the env parameter D."""
    eps = _fb_episodes(records)
    drift, dn = 0.0, 0
    for ep in eps:
        Q = ep["Q"]
        for m in range(len(Q) - 1):
            drift += Q[m + 1] - Q[m]
            dn += 1
    drift = drift / dn if dn else 0.0
    num = {d: 0.0 for d in range(1, max_lag + 1)}
    den = {d: 0.0 for d in range(1, max_lag + 1)}
    n_ev = {d: 0 for d in num}
    for ep in eps:
        Q, S = ep["Q"], ep["S"]
        for m, sp in enumerate(S):
            if sp <= 0:
                continue
            for d in num:
                j = m + d
                if j + 1 >= len(Q):                 # dQ[j]=Q[j+1]-Q[j]
                    continue
                num[d] += sp * (Q[j + 1] - Q[j] - drift)
                den[d] += sp
                n_ev[d] += 1
    scores = {d: (num[d] / den[d] if n_ev[d] >= MIN_FEEDBACK_EVENTS
                  and den[d] > 1e-9 else 0.0) for d in num}
    l_star = max(scores, key=scores.get)
    second = max((v for d, v in scores.items() if d != l_star),
                 default=0.0)
    promote = (scores[l_star] >= min_resp
               and n_ev[l_star] >= MIN_FEEDBACK_EVENTS)
    decided = ("defer" if promote and second > scores[l_star] * 0.9
               else "promote" if promote else "reject")
    return MechanismProposal(
        name="FeedbackDelay", lag=l_star if decided != "reject" else 0,
        err=scores[l_star], err0=scores.get(1, 0.0),
        n=sum(n_ev.values()), scores=scores, decided=decided,
        runner_up_err=second)


def _qspend(act_seq, feat_seq, cur, d):
    """Quality-directed spend executed d months before current step
    index `cur` (BUILD/BUY spend cash*p[0]); 0 if out of range or the
    month used another action. Pending input of the delay queue."""
    m = cur - d
    if not (0 <= m < len(act_seq)) or m >= len(feat_seq):
        return 0.0
    a, p = act_seq[m]
    return feat_seq[m][0] * 5.0 * p[0] if a in _Q_ACTIONS else 0.0


class FeedbackLagRidge:
    """Feature-compose for the feedback-delay family: ridge refit with
    lagged quality-directed-spend columns — the pending-queue inputs
    the base obs lacks. Same shape as PriceLagRidge; the current
    action's effect arrives D months later so it is NEVER a next-state
    feature — only history is."""

    def __init__(self, W, lags):
        self.W, self.lags = W, lags

    @classmethod
    def _sf(cls, rec_or_hist, lags):
        acts = rec_or_hist["act_seq"]
        feats = rec_or_hist["feat_seq"]
        cur = (rec_or_hist["t"] if "t" in rec_or_hist
               else len(acts))       # ctx: current action not yet logged
        return np.array([_qspend(acts, feats, cur, d)
                         for d in lags], dtype=float)

    @classmethod
    def fit(cls, records, pairs, lags=(3,), lam: float = 1.0):
        X, _, Y = featurize(pairs)
        E = np.stack([cls._sf(r, lags) for r in records])
        Xb = np.hstack([X, E, np.ones((len(X), 1))])
        A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
        return cls([np.linalg.solve(A, Xb.T @ np.eye(B)[Y[:, f]])
                    for f in range(F)], lags)

    def next_bins(self, obs, a, p, ctx: dict | None = None):
        x = _features_one(obs, a, p)[:-1]
        xb = np.concatenate(
            [x, self._sf(ctx or {"act_seq": [], "feat_seq": []},
                         self.lags), [1.0]])
        return np.array([(xb @ self.W[f]).argmax() for f in range(F)])


# ================= family 4: whale churn (episodic event fingerprint) ===
#
# Each segment holds whale_fraction of customers as whales; per segment-
# month a whale churn fires with probability whale_fraction*0.02 and
# removes whale_fraction of the segment at once (env/economy.py ~L480).
# Fingerprint is an EVENT, not a lag: rare large spikes in the churn
# feature (obs index 8) above a robust baseline. Detection proposes
# whale_fraction via median spike excess; composition adds the
# unconditional expectation 0.02*w^2 to the churn forecast — the honest
# load-bearing surface, since event timing is unpredictable ex ante.

WHALE_CHURN_FIELD = 8
WHALE_SPIKE_FLOOR = 0.08
WHALE_MIN_SPIKES = 2


def scan_whale_churn(records, min_spikes: int = WHALE_MIN_SPIKES,
                     max_lag: int = MAX_LAG):
    """Episodic-mechanism scan: robust-baseline spike detection on the
    churn feature series. Promote iff >= min_spikes qualified spikes.
    w_hat = median spike excess over the baseline."""
    churn = []
    for r in records:
        fs = r["feat_seq"]
        churn.extend(fs[t][WHALE_CHURN_FIELD] for t in range(len(fs)))
    if not churn:
        return MechanismProposal(
            name="WhaleChurn", lag=0, err=float("inf"), err0=float("inf"),
            n=0, scores={}, decided="reject",
            reason="no_churn_observations")
    base = float(np.median(churn))
    mad = float(np.median([abs(c - base) for c in churn]))
    thr = base + max(4.0 * mad, WHALE_SPIKE_FLOOR)
    spikes = [c - base for c in churn if c > thr]
    w_hat = float(np.median(spikes)) if spikes else 0.0
    decided = ("promote" if len(spikes) >= min_spikes
               else "defer" if len(spikes) == 1 else "reject")
    return MechanismProposal(
        name="WhaleChurn", lag=0, err=w_hat, err0=base,
        n=len(spikes), scores={"thr": thr, "median": base},
        decided=decided, runner_up_err=float("inf"),
        reason="episodic_spike_count")


class WhaleChurnRidge:
    """Feature-compose for the episodic family: identical to the stale
    ridge except the churn field's expected-bin prediction is shifted
    by the whale risk term round(0.02*w_hat^2 * BINS). For realistic w
    (<=0.4) the shift is <1 bin — the compose is near a no-op, which is
    exactly the load-bearing statement under test: episodic timing is
    unpredictable and the expected correction is sub-bin."""

    def __init__(self, base, w_hat: float):
        self.base = base
        self.bump = int(round(0.02 * w_hat * w_hat * B))

    @classmethod
    def fit(cls, records, pairs, w_hat: float, lam: float = 1.0):
        X, _, Y = featurize(pairs)
        Xb = np.hstack([X, np.ones((len(X), 1))])
        A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
        W = [np.linalg.solve(A, Xb.T @ np.eye(B)[Y[:, f]])
             for f in range(F)]
        return cls(_RidgeWrapper(W), w_hat)

    def next_bins(self, obs, a, p, ctx=None):
        nb = self.base.next_bins(obs, a, p)
        nb[WHALE_CHURN_FIELD] = min(B - 1, nb[WHALE_CHURN_FIELD]
                                    + self.bump)
        return nb


class _RidgeWrapper:
    def __init__(self, W):
        self.W = W

    def next_bins(self, obs, a, p):
        x = _features_one(obs, a, p)
        return np.array([(x @ self.W[f]).argmax() for f in range(F)])


def validate_promote(base, candidate, records, fields=(0,),
                     ctx_fn=None, tol: float = 0.0) -> dict:
    """Held-out validation gate — the lifecycle's TEST stage.

    A proposed composition is promoted only if it does not regress vs
    its base model on held-out shifted transitions for the mechanism's
    target fields. This catches two documented failure modes:
      - family-2 false-promotes (scan fires on noise; compose regresses)
      - wrong-lag compose (probe=4 ties -> feature harms > helps)
    fields: obs field indices to compare bin-miss on (default [0]=cash).
    Returns {'promote': bool, 'base_miss': f, 'cand_miss': f}.
    """
    import numpy as _np
    bm = _np.zeros(len(fields)); cm = _np.zeros(len(fields))
    for r in records:
        real = r["next"][0].numpy() - _FIELD_OFFSETS
        c = ctx_fn(r) if ctx_fn else None
        nb_b = base.next_bins(r["obs"], r["action"], r["params"])
        nb_c = (candidate.next_bins(r["obs"], r["action"], r["params"], c)
                if ctx_fn else candidate.next_bins(r["obs"], r["action"],
                                                   r["params"]))
        for i, f in enumerate(fields):
            bm[i] += nb_b[f] != real[f]
            cm[i] += nb_c[f] != real[f]
    n = max(1, len(records))
    bm, cm = bm / n, cm / n
    return {"promote": bool((cm <= bm + tol).all()),
            "base_miss": bm.tolist(), "cand_miss": cm.tolist()}
