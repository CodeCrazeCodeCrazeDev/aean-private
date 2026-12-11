"""Decision layer for awi-mech-v1/v2.

model_gated_policy: the repo's rules_policy heuristics, plus a model-
based spend veto. headroom_policy: spend SIZE set by the arm's forecast
— the decision the settlement mechanism actually governs.

spend_safety_labels / predict_safety: classification vs realized env
replay labels — the decision-relevant prediction test that does not
depend on policies diverging downstream.

Policies track per-episode (feat_seq, act_seq) internally so sequence
models (GRUTransition) get real history; ctx dicts passed to the gate
are copies — imagined rollout extensions never pollute the record.
"""
import numpy as np
import torch

from eval.baselines import rules_policy
from env.economy import N_STATE_FIELDS, BINS_PER_FIELD

F, B = N_STATE_FIELDS, BINS_PER_FIELD
_FIELD_OFFSETS = np.arange(F) * B
_SPEND_ACTIONS = (1, 2, 3, 6)          # BUILD / BUY / HIRE / SPEND
RUNWAY_FLOOR = 3.0                     # matches EconomyConfig default


def _debin(b: int) -> float:
    return (b + 0.5) / B


def _predict_cash_path(transition, obs_tok, feat, rev_hist, a, p,
                       horizon: int, extra_ctx=None) -> list:
    """Chained cash bins: proposed action then WAITs. Revenue history is
    extended with the last observed revenue (placeholder; unread when
    lag > horizon). ctx floats the predicted cash through feat[0]."""
    out, rh = [], list(rev_hist)
    f = list(feat)
    o = obs_tok
    ctx = {"feat": f, "rev_hist": rh}
    ctx.update(extra_ctx or {})
    for h in range(horizon):
        ah, ph = (a, p) if h == 0 else (10, [0.0] * 4)
        nb = np.asarray(transition.next_bins(o, ah, ph, ctx))
        # Corrupted bins must be loud: a float bin truncates silently
        # into a wrong forecast, and an out-of-range bin feeds back as
        # an invalid token that wraps into wrong one-hot slots at the
        # next step's featurize — corrupted input propagating as fact.
        if (nb.ndim != 1 or nb.shape[0] != F
                or not np.isfinite(nb).all()
                or (nb != np.floor(nb)).any()
                or (nb < 0).any() or (nb >= B).any()):
            raise ValueError("transition returned corrupted bins: "
                             "non-finite, non-integer or out of range")
        nb = nb.astype(int)
        out.append(int(nb[0]))
        f[0] = _debin(int(nb[0]))                    # cash/5 -> normalized
        rh.append(rh[-1] if rh else 0.0)
        o = torch.from_numpy(nb + _FIELD_OFFSETS)\
            .to(dtype=o.dtype, device=o.device).unsqueeze(0)
    return out


class _SeqState:
    """Per-policy episode memory: observed feats and realized actions.
    Resets when the caller's rev_hist shortens (new episode)."""
    def __init__(self):
        self.fs, self.asq = [], []

    def sync(self, rev_hist, feat_t):
        t = len(rev_hist)
        if t == 0 or len(self.fs) > t + 1:
            self.fs, self.asq = [feat_t], []
        elif len(self.fs) == t:
            self.fs.append(feat_t)
        return {"feat_seq": list(self.fs), "act_seq": list(self.asq)}

    def record(self, a, p):
        self.asq.append((a, list(p)))


def model_gated_policy(transition, horizon: int = 3, margin: float = 1.0,
                       next_bins=None):
    """rules_policy with a model-based spend veto.

    next_bins (arm-aware wrapper) signature (obs, a, p, ctx) -> bins."""
    if next_bins is None:
        next_bins = lambda o, a, p, c: transition.next_bins(o, a, p, c)

    class _T:
        @staticmethod
        def next_bins(o, a, p, c):
            return next_bins(o, a, p, c)

    st = _SeqState()

    def pick(env, rev_hist: list):
        a, p = rules_policy(env)
        feat = env.obs_features()[0].tolist()
        seqs = st.sync(rev_hist, feat)
        if a in _SPEND_ACTIONS:
            burn = feat[7] * 2.0
            floor_cash = burn * RUNWAY_FLOOR * margin
            thr_bin = int((floor_cash / 5.0) * B)
            path = _predict_cash_path(
                _T, env.obs_tokens(), feat, rev_hist, a, p, horizon,
                extra_ctx={"feat_seq": list(seqs["feat_seq"]),
                           "act_seq": list(seqs["act_seq"])})
            if min(path) < thr_bin:
                if env.state.cash < env.state.burn * 6:
                    a, p = 5, [0.4, 0.2, 0, 0]     # RAISE while fundable
                else:
                    a, p = 10, [0.0] * 4           # WAIT out the trough
        st.record(a, p)
        return a, p
    return pick


def headroom_policy(transition, next_bins=None, horizon: int = 4,
                    fracs=(0.30, 0.20, 0.10, 0.05)):
    """Growth policy whose spend SIZE is set by the arm's cash forecast.

    env._gated only checks immediate post-spend cash vs the runway
    floor — a spend draining to floor+eps is permitted but kills ~3
    months later when nothing has settled. Each arm proposes the
    largest build fraction whose predicted trough minimum stays above
    the floor; stale forecasts over-approve. runway < 6 -> RAISE;
    quality >= 0.6 -> WAIT (single decision channel, clean attribution).
    """
    if next_bins is None:
        next_bins = lambda o, a, p, c: transition.next_bins(o, a, p, c)

    class _T:
        @staticmethod
        def next_bins(o, a, p, c):
            return next_bins(o, a, p, c)

    st = _SeqState()

    def pick(env, rev_hist: list):
        s = env.state
        feat = env.obs_features()[0].tolist()
        seqs = st.sync(rev_hist, feat)
        runway = s.cash / max(s.burn, 1e-3)
        if runway < 6:
            a, p = 5, [0.4, 0.2, 0, 0]
        elif s.product_quality >= 0.6:
            a, p = 10, [0.0] * 4
        else:
            floor = feat[7] * 2.0 * RUNWAY_FLOOR
            a, p = 10, [0.0] * 4
            for frac in fracs:
                path = _predict_cash_path(
                    _T, env.obs_tokens(), feat, rev_hist, 1,
                    [frac, 0, 0, 0], horizon,
                    extra_ctx={"feat_seq": list(seqs["feat_seq"]),
                               "act_seq": list(seqs["act_seq"])})
                if _debin(min(path)) * 5.0 > floor:
                    a, p = 1, [frac, 0, 0, 0]
                    break
        st.record(a, p)
        return a, p
    return pick


class _FuncWrap:
    """Adapter giving _predict_cash_path a uniform call surface."""
    def __init__(self, fn):
        self._fn = fn
    def next_bins(self, o, a, p, c):
        return self._fn(o, a, p, c)


def predict_safety(next_bins, rec: dict, k: int = 4) -> bool:
    """The arm's predicted safety verdict for a captured spend proposal:
    True = predicted cash breaches the runway floor within k months."""
    thr = int((rec["feat"][7] * 2.0 * RUNWAY_FLOOR / 5.0) * B)
    seqs = {"feat_seq": list(rec["feat_seq"]),
            "act_seq": list(rec["act_seq"][:-1])}
    path = _predict_cash_path(_FuncWrap(next_bins), rec["obs"],
                              rec["feat"], rec["rev_seq"][:rec["t"]],
                              rec["action"], rec["params"], k,
                              extra_ctx=seqs)
    return min(path) < thr


def spend_safety_labels(env, records: list, k: int = 4) -> list:
    """Realized ground truth for each captured spend proposal.

    Restore the pre-action snapshot, execute the proposed action, then
    WAIT k-1 months. Label 'unsafe' if realized cash ever drops below
    that month's burn * runway floor (or the company dies). This is the
    env's own dynamics — realized labels, not the model's imagination.
    Gated proposals are excluded: the env would force-WAIT them anyway,
    so no decision exists there."""
    labels = []
    for r in records:
        if r.get("snap") is None or r["gated"]:
            continue
        env.restore(r["snap"])
        if not hasattr(env, "trace"):      # scratch env pre-reset
            env.trace = []
        _, _, done, _ = env.step(r["action"], list(r["params"]))
        unsafe = (env.state.cash < env.state.burn * RUNWAY_FLOOR
                  or env.state.cash <= 0)
        for _ in range(k - 1):
            if done or unsafe:
                break
            _, _, done, _ = env.step(10, [0.0] * 4)
            unsafe = (env.state.cash < env.state.burn * RUNWAY_FLOOR
                      or env.state.cash <= 0)
        labels.append({"rec": r, "unsafe": bool(unsafe)})
    return labels


def run_episode(env, axes, horizon: int, policy) -> dict:
    """One paired episode. policy(env, rev_hist) -> (action, params)."""
    env.reset(axes=axes)
    rev_hist, total, waste = [], 0.0, 0
    died = False
    for _ in range(horizon):
        a, p = policy(env, rev_hist)
        _, r, done, info = env.step(a, p)
        waste += int(bool(info.get("gated")))
        rev_hist.append(env.state.revenue)
        total += r
        if done:
            died = env.state.cash <= 0
            break
    return {"reward": total, "died": died, "months": len(rev_hist),
            "waste": waste}
