"""Transition collection with ledger history for the AWI probe.

Unlike training.wm_pretrain.collect_pairs (which emits only
(obs,action,params,reward,done,next) tuples), these records carry the
raw ledger quantities a firm would actually observe — month index, cash,
billed revenue, burn — plus the episode's revenue series. The hidden
mechanism fields (spec, receivables queue, settle_delay) are never read.

Record fields:
    obs, next        1x19 long token tensors (existing schema)
    feat             19-float feature row at decision time
    action, params   as sent (action is pre-gate; `gated` marks env force)
    reward, done     realized
    t                month index inside the episode
    cash_t, cash_next, burn_next   raw ledger values
    spend            cash removed by the action itself (BUILD/BUY/SPEND)
    rev_seq          episode revenue series (rev_seq[k] = revenue billed
                     during month k; index t+? entries are post-decision
                     and only used by the offline scan, never prediction)
"""
import random

from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes
from env.trajectories import scripted_founder

_SPEND_ACTIONS = (1, 2, 6)   # BUILD / BUY / SPEND subtract cash*p[0]
_PROPOSE_SPEND = (1, 2, 3, 6)  # + HIRE: raises burn, safety-relevant


def collect_records(n_episodes: int, seed: int = 0, horizon: int = 20,
                    cfg: EconomyConfig | None = None,
                    policy_fn=None, explore_frac: float = 0.5,
                    axes_list: list | None = None,
                    capture_spends: bool = False) -> list:
    """capture_spends: store an env snapshot on spend-proposal
    transitions so the spend-safety evaluator can replay realized
    ground truth from the exact decision state."""
    rng = random.Random(seed)
    base = cfg or EconomyConfig(horizon_months=horizon)
    env = EconomyEnv(EconomyConfig(**{**vars(base), "seed": seed}))
    records = []
    for ep in range(n_episodes):
        axes = (axes_list[ep] if axes_list is not None
                else sample_axes(rng))
        env.reset(axes=axes)
        rev_seq, feat_seq, act_seq = [], [], []
        for t in range(horizon):
            obs_t = env.obs_tokens()
            feat_t = env.obs_features()[0].tolist()
            feat_seq.append(feat_t)
            cash_t = env.state.cash
            if rng.random() < explore_frac:
                a = rng.randint(0, 9)               # never explore KILL
                p = [rng.random() * 0.8] * 4
            else:
                a, p = (scripted_founder(env.state, rng)
                        if policy_fn is None else policy_fn(env))
            act_seq.append((a, list(p)))
            snap = (env.snapshot() if capture_spends
                    and a in _PROPOSE_SPEND else None)
            _, r, done, info = env.step(a, p)
            rev_seq.append(env.state.revenue)
            records.append({
                "obs": obs_t, "next": env.obs_tokens(),
                "feat": feat_t, "action": a, "params": list(p),
                "reward": r, "done": done, "t": t,
                "gated": bool(info.get("gated", False)),
                "cash_t": cash_t, "cash_next": env.state.cash,
                "burn_next": env.state.burn,
                "spend": (cash_t * p[0] if a in _SPEND_ACTIONS
                          and not info.get("gated") else 0.0),
                "rev_seq": list(rev_seq), "snap": snap,
                "feat_seq": list(feat_seq), "act_seq": list(act_seq),
            })
            if done:
                break
    return records


def price_probe_policy(rng: random.Random, every: int = 3,
                       mag: float = 0.8):
    """Collection policy that exercises the PRICE channel every `every`
    months (random magnitude), scripted_founder otherwise. The latency
    mechanism is only identifiable under price variation — coverage,
    not cleverness."""
    def pick(env):
        if env.state.month % every == 1:
            return 0, [rng.random() * mag, 0, 0, 0]
        return scripted_founder(env.state, rng)
    return pick


def build_probe_policy(rng: random.Random, every: int = 3,
                       mag: float = 0.8):
    """Collection policy that exercises the BUILD/BUY channel every
    `every` months (random magnitude) — the feedback-delay mechanism
    is only identifiable under quality-directed spend variation."""
    def pick(env):
        if env.state.month % every == 1:
            return rng.choice((1, 2)), [rng.random() * mag, 0, 0, 0]
        return scripted_founder(env.state, rng)
    return pick


def as_pairs(records: list) -> list:
    """Project records to the (obs,a,p,r,d,next) tuples that
    belief.featurize / RidgeTransition.fit consume."""
    return [(r["obs"], r["action"], r["params"], r["reward"], r["done"],
             r["next"]) for r in records]


def rev_at(rec: dict, lag: int, default: float = 0.0) -> float:
    """Revenue billed `lag` months before this transition's step.

    rev_seq has entries for months 0..t (t appended post-step); the
    value used to predict cash_{t+1} under settle lag `lag` is index
    t-lag. Months before the pipeline existed contribute 0."""
    idx = rec["t"] - lag
    return rec["rev_seq"][idx] if 0 <= idx < len(rec["rev_seq"]) else default
