"""Paired decision-level attribution: WHERE does the ranker lose to rules?

The canonical verdict measured THAT no learned arm beats rules. This
module answers the diagnostic question the roadmap asks for: which
(state, action) pairs make the ranker choose worse than rules.

Method -- paired divergence attribution:
  - The ranker-PUCT policy plays an episode. At EVERY step we snapshot
    the env, take the ranker's choice and rules_policy's choice on the
    identical state, and record the head internals (reward_pred for both
    candidates, value, uncertainty).
  - On divergence (different action type or materially different
    params), both choices are replayed from the SAME snapshot under an
    IDENTICAL rng stream with rules as the common follow-on policy
    (paired counterfactual, per `env/trace.py` conventions). The
    per-decision delta = ranker_branch_return - rules_branch_return,
    averaged over `reps` shared noise draws, attributes harm to one
    decision instead of to a whole episode.
  - Harm is bucketed by (table, ranker_action -> rules_action, runway
    bucket) so the report names the losing state/action pairs, not a
    global average.

Also measured, on the same decisions:
  - head fidelity: does sign(reward_pred_rk - reward_pred_ru) predict
    sign(realized delta)? Split out per action pair -- this is the
    action-RANKING accuracy the heads are actually responsible for.
  - cash/downside sensitivity: perturb each obs field +1 bin (or +1/16
    for continuous inputs) and record |dV| / |d reward_pred|. If the
    value head barely reads cash/burn, downside-blindness is a head
    problem, not a transition problem.
  - uncertainty vs actual error: Spearman(unc, |r_pred - r_realized|),
    unc on harmful vs benign divergences, coverage of harmful decisions
    at calibrated thresholds, and lead time: does unc fire BEFORE the
    first harmful decision of an episode that then dies?
  - high-burn decisions: divergences where the ranker spends while
    runway < 12 -- the failure mode the rules guard exists to prevent.
    Reports realized delta and head optimism (r_pred - r_realized).

Everything here is labeled SIMULATED: counterfactual deltas are
paired-sample estimates inside our own economy, not real evidence.
They diagnose where to look; they are not a promotion gate.

Used by scripts/decision_audit.py and tests/test_decision_audit.py.
"""

import copy
import math
from collections import deque
from dataclasses import dataclass, field
from functools import partial

import torch

from aean.planner import puct_plan, persist_step
from env.economy import (N_STATE_FIELDS, BINS_PER_FIELD, with_action)
from env.trace import action_grid
from eval.baselines import rules_policy

NAMES = ["PRICE", "BUILD", "BUY", "HIRE", "FIRE", "RAISE", "SPEND",
         "PARTNER", "PIVOT", "KILL", "WAIT"]
SPENDY = {1, 2, 3, 6}
GAMMA = 0.95


# ---------------- statistics ----------------

def _ranks(xs):
    """Average ranks (1-based) with ties handled."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        r = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = r
        i = j + 1
    return ranks


def spearman(x, y):
    n = len(x)
    if n < 3:
        return float("nan")
    rx, ry = _ranks(x), _ranks(y)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    return cov / math.sqrt(vx * vy) if vx * vy > 0 else float("nan")


def pearson(x, y):
    n = len(x)
    if n < 3:
        return float("nan")
    mx, my = sum(x) / n, sum(y) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y))
    vx = sum((a - mx) ** 2 for a in x)
    vy = sum((b - my) ** 2 for b in y)
    return cov / math.sqrt(vx * vy) if vx * vy > 0 else float("nan")


def runway_bucket(runway):
    return "low(<6)" if runway < 6 else "mid(<12)" if runway < 12 else "high"


# ---------------- observation sequences ----------------

class ObsSeq:
    """Maintains the ranker's input sequence: latest-frame obs, padded to
    `window` frames and flattened. kind='cont' consumes obs_features
    floats (RankerCont); anything else consumes quantized tokens."""

    def __init__(self, kind: str = "gru", window: int = 1):
        self.kind, self.window, self.hist = kind, window, deque(maxlen=window)

    def frame(self, env) -> torch.Tensor:
        return (env.obs_features() if self.kind == "cont"
                else env.obs_tokens())

    def reset(self):
        self.hist.clear()

    def seq(self, env) -> torch.Tensor:
        self.hist.append(self.frame(env)[0])
        seq = list(self.hist)
        while len(seq) < self.window:
            seq.insert(0, seq[0])
        return torch.cat(seq).unsqueeze(0)

def perturb_last_frame(seq: torch.Tensor, field_idx: int) -> torch.Tensor:
    """Same sequence with field `field_idx` of the LAST frame moved
    +1 bin (tokens) or +1/16 (continuous) -- downside-sensitivity
    probe granularity matches the quantization the token models see."""
    s = seq.clone()
    pos = s.shape[1] - N_STATE_FIELDS + field_idx
    if s.dtype == torch.long:
        base = field_idx * BINS_PER_FIELD
        s[0, pos] = min(base + BINS_PER_FIELD - 1, s[0, pos] + 1)
    else:
        s[0, pos] += 1.0 / BINS_PER_FIELD
    return s


# ---------------- paired counterfactual ----------------

def paired_branch(env, snap: dict, a: int, p: list, cf_depth: int,
                  rng_key: int, rep: int, gamma: float = GAMMA) -> dict:
    """Roll one branch of a paired counterfactual: restore the pre-decision
    snapshot, seed a SHARED noise stream (rng_key, rep -- identical across
    branches so the comparison is paired), take (a, p), then follow rules.

    Follow-on = rules deliberately: the delta isolates THIS decision's
    effect under a common continuation, not the whole policy's."""
    env.restore(copy.deepcopy(snap))
    env.rng.seed(rng_key * 1_000_003 + rep)
    _, r, done, info = env.step(a, list(p))
    total, disc, min_cash = r, gamma, env.state.cash
    for _ in range(cf_depth - 1):
        if done:
            break
        na, np_ = rules_policy(env)
        _, r, done, info = env.step(na, list(np_))
        total += disc * r
        disc *= gamma
        min_cash = min(min_cash, env.state.cash)
    died = env.state.cash <= 0 or info["death"] is not None
    return {"ret": total, "died": died, "death": info["death"],
            "min_cash": min_cash}


def head_reward(ranker, seq, a, p) -> float:
    with torch.no_grad():
        return ranker(with_action(seq, a, p))["reward_pred"].item()


# ---------------- the audit ----------------

@dataclass
class StepRec:
    month: int
    runway: float
    unc: float
    value: float
    a_rk: int
    p_rk: list
    a_ru: int
    p_ru: list
    diverged: bool
    r_pred_rk: float
    r_pred_ru: float
    delta: float | None = None     # mean paired counterfactual delta
    died_rk: float | None = None   # P(ranker branch dies within cf_depth)
    died_ru: float | None = None
    r_realized: float | None = None
    abs_r_err: float | None = None
    seq: torch.Tensor | None = None    # kept for sensitivity probes


def step_record_dict(st: StepRec) -> dict:
    """JSON-safe step record (drops the seq tensor). For --dump-steps
    analysis: which exact params did the harmful divergence use?"""
    return {"month": st.month, "runway": st.runway, "unc": st.unc,
            "value": st.value, "a_rk": st.a_rk, "p_rk": st.p_rk,
            "a_ru": st.a_ru, "p_ru": st.p_ru, "diverged": st.diverged,
            "r_pred_rk": st.r_pred_rk, "r_pred_ru": st.r_pred_ru,
            "delta": st.delta, "died_rk": st.died_rk,
            "died_ru": st.died_ru, "r_realized": st.r_realized,
            "abs_r_err": st.abs_r_err}


def audit_episode(env, axes, ranker, obsseq, step_fn, n_sims: int,
                  depth: int, horizon: int, cf_depth: int, reps: int,
                  rng_key_base: int, param_tol: float = 0.05) -> dict:
    """Play one episode under ranker-PUCT; at every step compare against
    rules on the identical state and counterfactually score divergences.

    Returns {"steps": [StepRec], "died", "death", "ret"} plus the ranker's
    realized trajectory stats. The env is left post-episode; callers
    re-create it per episode (env.rng is re-seeded inside replays, so the
    realized stream is restored via snapshot each step)."""
    env.reset(axes=axes)
    obsseq.reset()
    steps, total, died, death = [], 0.0, False, None
    for _ in range(horizon):
        snap = env.snapshot()
        trlen = len(env.trace)          # replays append; truncate after
        s = env.state
        runway = s.cash / max(s.burn, 1e-3)
        seq = obsseq.seq(env)
        pr = puct_plan(ranker, seq, action_grid(env), n_sims=n_sims,
                       depth=depth, step_fn=step_fn)
        a_rk, p_rk = pr.action_idx, list(pr.params)
        a_ru, p_ru = rules_policy(env)
        r_pred_rk = head_reward(ranker, seq, a_rk, p_rk)
        r_pred_ru = head_reward(ranker, seq, a_ru, p_ru)
        diverged = (a_rk != a_ru
                    or abs(p_rk[0] - p_ru[0]) > param_tol)

        rec = StepRec(month=s.month, runway=runway,
                      unc=pr.uncertainty, value=pr.value,
                      a_rk=a_rk, p_rk=p_rk, a_ru=a_ru, p_ru=p_ru,
                      diverged=diverged, r_pred_rk=r_pred_rk,
                      r_pred_ru=r_pred_ru, seq=seq)

        if diverged:
            rk_b, ru_b = [], []
            key = rng_key_base * 1_000_033 + s.month * 97
            for rep in range(reps):
                rk_b.append(paired_branch(env, snap, a_rk, p_rk,
                                          cf_depth, key, rep))
                ru_b.append(paired_branch(env, snap, a_ru, p_ru,
                                          cf_depth, key, rep))
            rec.delta = (sum(b["ret"] for b in rk_b)
                         - sum(b["ret"] for b in ru_b)) / reps
            rec.died_rk = sum(b["died"] for b in rk_b) / reps
            rec.died_ru = sum(b["died"] for b in ru_b) / reps

        env.restore(copy.deepcopy(snap))
        del env.trace[trlen:]
        _, r, done, info = env.step(a_rk, list(p_rk))
        rec.r_realized, rec.abs_r_err = r, abs(r_pred_rk - r)
        total += r
        steps.append(rec)
        if done:
            died = env.state.cash <= 0 or info["death"] is not None
            death = info["death"]
            break
    return {"steps": steps, "died": died, "death": death, "ret": total}


def sensitivity_profile(ranker, seq, a, p) -> dict:
    """|dV| and |d reward_pred| per obs field when the last frame's field
    is perturbed +1 bin/+1/16 -- which fields the heads actually read."""
    with torch.no_grad():
        base_v = ranker(seq)["value"].item()
        base_r = head_reward(ranker, seq, a, p)
    dvs, drs = [], []
    for f in range(N_STATE_FIELDS):
        s2 = perturb_last_frame(seq, f)
        with torch.no_grad():
            dv = abs(ranker(s2)["value"].item() - base_v)
        dr = abs(head_reward(ranker, s2, a, p) - base_r)
        dvs.append(dv)
        drs.append(dr)
    return {"value": dvs, "reward": drs}


# ---------------- aggregation ----------------

FIELD_NAMES = ["cash", "quality", "team", "team_q", "rep", "tech_debt",
               "revenue", "burn", "churn", "month", "price", "equity",
               "customers", "regime", "comp_price", "share",
               "sub_frac", "sub_sat", "at_risk"]


def aggregate(episodes: list, unc_quantiles=(0.5, 0.75, 0.85, 0.95)) -> dict:
    """Pool StepRecs across episodes -> the diagnostic report."""
    all_steps = [st for ep in episodes for st in ep["steps"]]
    divs = [st for st in all_steps if st.diverged and st.delta is not None]
    harmful = [st for st in divs if st.delta < -1e-9]
    benign = [st for st in divs if st.delta >= -1e-9]

    # --- regret cells: the named state/action pairs ---
    cells = {}
    for st in harmful:
        key = (NAMES[st.a_rk] + "->" + NAMES[st.a_ru],
               runway_bucket(st.runway))
        c = cells.setdefault(key, {"n": 0, "regret": 0.0,
                                   "died_rk": 0.0, "died_ru": 0.0})
        c["n"] += 1
        c["regret"] += -st.delta
        c["died_rk"] += st.died_rk
        c["died_ru"] += st.died_ru
    cell_list = [{"pair": k[0], "runway": k[1], **v} for k, v in
                 sorted(cells.items(), key=lambda kv: -kv[1]["regret"])]

    # --- head fidelity on divergences ---
    hd = [st.r_pred_rk - st.r_pred_ru for st in divs]
    rl = [st.delta for st in divs]
    sign_acc = (sum((h > 0) == (r > 0) for h, r in zip(hd, rl))
                / len(divs)) if divs else float("nan")
    pair_fid = {}
    for st in divs:
        key = NAMES[st.a_rk] + "->" + NAMES[st.a_ru]
        pf = pair_fid.setdefault(key, {"n": 0, "correct": 0,
                                       "mean_delta": 0.0})
        pf["n"] += 1
        pf["correct"] += ((st.r_pred_rk - st.r_pred_ru > 0)
                          == (st.delta > 0))
        pf["mean_delta"] += st.delta
    for v in pair_fid.values():
        v["acc"] = v["correct"] / v["n"]
        v["mean_delta"] /= v["n"]

    # --- uncertainty vs realized error ---
    uncs = [st.unc for st in all_steps]
    errs = [st.abs_r_err for st in all_steps]
    s_unc = sorted(uncs)
    cov = []
    for q in unc_quantiles:
        thr = s_unc[min(len(s_unc) - 1, int(q * len(s_unc)))]
        cov.append({
            "q": q, "thr": thr,
            "flag_rate": sum(u > thr for u in uncs) / len(uncs),
            "harm_caught": (sum(st.unc > thr for st in harmful)
                            / len(harmful) if harmful else float("nan"))})
    lead = []
    for ep in episodes:
        if not ep["died"]:
            continue
        thr = s_unc[min(len(s_unc) - 1, int(0.85 * len(s_unc)))]
        first_harm = next((st.month for st in ep["steps"]
                           if st.diverged and st.delta is not None
                           and st.delta < -1e-9), None)
        first_flag = next((st.month for st in ep["steps"]
                           if st.unc > thr), None)
        if first_harm is not None:
            lead.append({"ep_seed": ep.get("seed"),
                         "first_harm_month": first_harm,
                         "first_unc_flag_month": first_flag,
                         "death_month": ep["steps"][-1].month,
                         "warned_before_harm": (first_flag is not None
                                                and first_flag
                                                <= first_harm)})

    # --- high-burn divergences ---
    hb = [st for st in divs
          if st.a_rk in SPENDY and st.p_rk[0] > 0.1 and st.runway < 12]
    optimism = [(st.r_pred_rk - st.r_realized) for st in hb
                if st.r_realized is not None]

    n = len(all_steps)
    return {
        "n_decisions": n,
        "n_divergent": len(divs),
        "divergence_rate": len(divs) / max(n, 1),
        "n_harmful": len(harmful),
        "harm_frac_of_div": len(harmful) / max(len(divs), 1),
        "total_regret": sum(-st.delta for st in harmful),
        "mean_delta_on_div": (sum(rl) / len(rl)) if rl else float("nan"),
        "regret_cells": cell_list,
        "head_fidelity": {
            "sign_acc": sign_acc,
            "pearson_head_vs_realized": pearson(hd, rl),
            "per_pair": pair_fid},
        "uncertainty": {
            "spearman_unc_abserr": spearman(uncs, errs),
            "mean_unc_harmful": (sum(st.unc for st in harmful)
                                 / len(harmful) if harmful
                                 else float("nan")),
            "mean_unc_benign": (sum(st.unc for st in benign)
                                / len(benign) if benign
                                else float("nan")),
            "mean_unc_all": sum(uncs) / max(n, 1),
            "coverage": cov,
            "lead": lead},
        "high_burn": {
            "n": len(hb),
            "mean_delta": (sum(st.delta for st in hb) / len(hb)
                           if hb else float("nan")),
            "frac_dying_in_branch": (sum(st.died_rk for st in hb) / len(hb)
                                     if hb else float("nan")),
            "mean_r_optimism": (sum(optimism) / len(optimism)
                                if optimism else float("nan"))},
        "episodes": [{"seed": ep.get("seed"), "died": ep["died"],
                      "death": ep["death"], "ret": ep["ret"],
                      "rules_died": ep.get("rules_died"),
                      "rules_ret": ep.get("rules_ret"),
                      "n_div": sum(st.diverged for st in ep["steps"]),
                      "regret": sum(-st.delta for st in ep["steps"]
                                    if st.delta is not None
                                    and st.delta < -1e-9)}
                     for ep in episodes]}
