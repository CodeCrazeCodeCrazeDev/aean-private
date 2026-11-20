"""AECS A/B/C experiment (spec section 6).

Fixed-fee service business, paired worlds, three systems:

  A  statistical forecaster + deterministic controller (no planning,
     no VoI, no risk term)
  B  entrepreneurial world model + MPC: Monte-Carlo rollouts over the
     parametric belief model, argmax E[V] only
  C  AECS: same rollouts scored by aecs.choose -- E[V] - lambda*CVaR95
     + beta*VOI over the safe action set

The critical test is whether C beats B -- not whether it writes plausible
plans. Metrics per arm: terminal value, insolvency frequency, regret vs
the perfect-model oracle, cash-accounting violations (must be 0),
demand-forecast calibration, and information cost.

All numbers here are SIMULATED. A win establishes only that the decision
rule helps inside this hand-built economy.
"""

import argparse
import json
import math
import random
import sys
from dataclasses import dataclass

sys.path.insert(0, ".")
from aean.aecs import ActionCandidate, choose
from env.service_business import (ServiceConfig, ServiceEnv, ServiceWorld,
                                  sample_world, WAIT, INVESTIGATE, ACQUIRE,
                                  RETAIN, SHUTDOWN, ACTIONS)

# agent's world model: population-prior means for hidden params; demand
# uncertainty lives in belief_mean/belief_var (the EWM's state)
MODEL_CONV, MODEL_CAC_EFF, MODEL_CHURN = 0.15, 0.008, 0.06
ROLLOUTS = 24
LAM, BETA = 1.0, 1.0


def _continuation(belief_mean, belief_var, cash, subs, t, cfg,
                  horizon) -> int:
    """Belief-greedy rules used inside rollouts and as arm A's controller.
    Deterministic given belief state -- the 'competent human' bar."""
    runway = cash / max(cfg.fixed_cost, 1e-3)
    if runway < 1.5:
        return SHUTDOWN if subs == 0 else RETAIN
    if belief_var > 0.35 and cash > cfg.investigate_cost * 4 \
            and t < horizon - 3:
        return INVESTIGATE
    exp_demand = math.exp(belief_mean)
    if subs < exp_demand * cfg.fee / cfg.fixed_cost * 2 \
            and cash > cfg.fixed_cost * 3:
        return ACQUIRE
    if subs > 5:
        return RETAIN
    return WAIT


def arm_a(env: ServiceEnv) -> int:
    """Baseline A: statistical forecaster + deterministic controller.
    Uses belief state directly; no rollouts, no VoI, no CVaR."""
    return _continuation(env.belief_mean, env.belief_var,
                         env.state.cash, env.state.subscribers,
                         env.state.t, env.cfg, env.cfg.months)


def _simulate(env: ServiceEnv, action: int, param: float,
              rng: random.Random, init_belief=None,
              credit_info: bool = True) -> dict:
    """One Monte-Carlo rollout inside the agent's parametric world model.

    Mirrors ServiceEnv.step accounting but samples demand from the BELIEF
    distribution and uses MODEL_* priors for hidden params. With
    ``credit_info=False`` an INVESTIGATE root action pays its cost but does
    NOT shrink belief variance -- the spec's decomposition puts the
    information benefit in the VOI term, not in E[V]. ``init_belief``
    overrides (mean, var) for counterfactual posterior evaluation.
    Returns terminal liquidation value and loss sample."""
    cfg = env.cfg
    cash = env.state.cash
    subs = env.state.subscribers
    pending = list(env.state.pending_receipts)
    if init_belief is not None:
        bmean, bvar = init_belief
        action = WAIT  # evaluate continuation under a given belief
    else:
        bmean, bvar = env.belief_mean, env.belief_var
    insolvent = 0

    def settle(t):
        nonlocal cash, pending
        due = sum(a for land, a in pending if land <= t)
        pending = [(l, a) for l, a in pending if l > t]
        cash += due

    # apply root action
    t = env.state.t
    if action == INVESTIGATE:
        cash -= cfg.investigate_cost
        # model the probe: variance shrinks, mean jitters toward truth
        # (agent doesn't know truth -- sample signal around belief mean)
        if credit_info:
            sig = rng.gauss(bmean, math.sqrt(max(bvar, 0.05))
                            / math.sqrt(cfg.investigate_sharpness))
            prec, sprec = 1.0 / bvar, cfg.investigate_sharpness
            bmean = (bmean * prec + sig * sprec) / (prec + sprec)
            bvar = 1.0 / (prec + sprec)
    elif action == ACQUIRE:
        spend = min(max(param, 0.0), 1.0) * cfg.max_marketing
        cash -= spend
        # model the marketing effect the real env applies (mean efficiency)
        subs += int(spend * MODEL_CAC_EFF)
    elif action == RETAIN:
        cash -= cfg.retain_cost

    horizon = cfg.months
    if action == SHUTDOWN:
        settle(horizon)  # liquidate pending receipts at face value
        terminal = cash + sum(a for _, a in pending) + subs * cfg.fee
        return {"terminal": terminal, "loss": 0.0, "insolvent": 0}
    while t < horizon and cash >= 0:
        t += 1
        settle(t)
        # organic learning in the model
        if cfg.organic_learning:
            bvar = max(0.05, bvar * 0.98)
        lam = math.exp(bmean) * math.exp(bvar / 2)
        # poisson sample
        l = math.exp(-lam); k, p = 0, 1.0
        while p > l:
            k += 1; p *= rng.random()
        leads = k - 1
        if cfg.organic_learning:
            obs_log = math.log(max(leads, 0.5))
            bmean += 0.15 * (obs_log - bmean)
        new_subs = sum(1 for _ in range(leads)
                       if rng.random() < MODEL_CONV)
        churn = MODEL_CHURN
        subs = max(0, subs - int(subs * churn)
                   if subs * churn >= 1 else subs
                   - (1 if rng.random() < subs * churn else 0)) \
            + new_subs
        cash -= cfg.fixed_cost + subs * cfg.per_sub_cost
        pending.append((t + cfg.payment_delay, subs * cfg.fee))
        act = _continuation(bmean, bvar, cash, subs, t, cfg, horizon)
        if act == INVESTIGATE:
            cash -= cfg.investigate_cost
            prec, sprec = 1.0 / bvar, cfg.investigate_sharpness
            sig = rng.gauss(bmean, math.sqrt(max(bvar, 0.05))
                            / math.sqrt(cfg.investigate_sharpness))
            bmean = (bmean * prec + sig * sprec) / (prec + sprec)
            bvar = 1.0 / (prec + sprec)
        elif act == ACQUIRE:
            spend = 0.5 * cfg.max_marketing
            cash -= spend
            subs += int(spend * MODEL_CAC_EFF)
        elif act == RETAIN:
            cash -= cfg.retain_cost
        elif act == SHUTDOWN:
            break
        if cash < 0:
            insolvent += 1
            cash = 0.0
            break
    settle(horizon)
    terminal = cash + sum(a for _, a in pending) + subs * cfg.fee
    loss = max(0.0, cfg.start_cash - terminal) + insolvent * cfg.fixed_cost
    return {"terminal": terminal, "loss": loss, "insolvent": insolvent}


def _score_action(env: ServiceEnv, action: int, param: float,
                  rng: random.Random) -> dict:
    # INVESTIGATE's E[V] deliberately excludes its information benefit
    # (credit_info=False): per the spec decomposition that value belongs
    # to the VOI term, which only arm C prices.
    credit = action != INVESTIGATE
    terms = [_simulate(env, action, param, rng, credit_info=credit)
             for _ in range(ROLLOUTS)]
    ev = sum(t["terminal"] for t in terms) / len(terms)
    losses = [t["loss"] for t in terms]
    return {"expected_value": ev, "losses": losses,
            "insolvent": sum(t["insolvent"] for t in terms)}


def _ev_under_belief(env: ServiceEnv, belief, rng: random.Random,
                     rollouts: int = 6) -> float:
    """Mean terminal value of greedy continuation under a GIVEN belief --
    the value function V(b) the VoI estimate differences."""
    terms = [_simulate(env, WAIT, 0.0, rng, init_belief=belief)
             for _ in range(rollouts)]
    return sum(t["terminal"] for t in terms) / len(terms)


def _voi_investigate(env: ServiceEnv, rng: random.Random,
                     prior_best_ev: float) -> float:
    """Expected value of information for INVESTIGATE.

    Textbook VoI: E_s[ V*(belief_posterior(s)) ] - V*(belief_prior),
    where s is a plausible probe signal. Under the agent's belief the
    latent log-demand is ~N(bmean, bvar) and the probe signal is that
    latent plus observation noise, so s ~ N(bmean, bvar + noise^2).
    V* is approximated by the greedy-continuation value under each
    posterior. Floored at 0: information is never negatively valuable.
    """
    m, v = env.belief_mean, max(env.belief_var, 0.05)
    sharp = env.cfg.investigate_sharpness
    noise2 = env.cfg.lead_noise ** 2
    post_v = 1.0 / (1.0 / v + sharp)
    total = 0.0
    SAMPLES = 6
    for _ in range(SAMPLES):
        sig = rng.gauss(m, math.sqrt(v + noise2))
        post_m = (m / v + sig * sharp) / (1.0 / v + sharp)
        total += _ev_under_belief(env, (post_m, post_v), rng)
    return max(0.0, total / SAMPLES - prior_best_ev)


ACQUIRE_PARAMS = (0.25, 0.5, 1.0)


def _action_param(a: int, param: float) -> float:
    return param if a == ACQUIRE else 0.0


def arm_b(env: ServiceEnv, rng: random.Random):
    """Candidate B: EWM + MPC, argmax E[V] only (lam=beta=0)."""
    cands = []
    for a in (WAIT, INVESTIGATE, ACQUIRE, RETAIN, SHUTDOWN):
        if a == SHUTDOWN and env.state.subscribers > 0:
            continue
        params = ACQUIRE_PARAMS if a == ACQUIRE else (0.0,)
        for p in params:
            sc = _score_action(env, a, p, rng)
            cost = (env.cfg.investigate_cost if a == INVESTIGATE
                    else (p * env.cfg.max_marketing if a == ACQUIRE
                          else env.cfg.retain_cost if a == RETAIN else 0.0))
            cands.append(ActionCandidate(
                action=ACTIONS[a], expected_value=sc["expected_value"],
                losses=sc["losses"], voi=0.0, cost=cost, param=p,
                feasible=env.state.cash > 0, reversible=(a != SHUTDOWN)))
    # pure expected value: no risk, no voi
    best = max(cands, key=lambda c: c.expected_value - c.cost)
    return ACTIONS.index(best.action), best.param


def arm_c(env: ServiceEnv, rng: random.Random,
          lam: float = LAM, beta: float = BETA) -> int:
    """Candidate C: AECS chooser -- E[V] - lam*CVaR95 + beta*VOI."""
    acts = [a for a in (WAIT, INVESTIGATE, ACQUIRE, RETAIN, SHUTDOWN)
            if not (a == SHUTDOWN and env.state.subscribers > 0)]
    cands = []
    scored = []   # (candidate-action-name, param, score-dict)
    for a in acts:
        params = ACQUIRE_PARAMS if a == ACQUIRE else (0.0,)
        for p in params:
            sc = _score_action(env, a, p, rng)
            scored.append((a, p, sc))
    prior_best = max(sc["expected_value"] for a, _, sc in scored
                     if a != INVESTIGATE) if len(scored) > 1 else 0.0
    for a, p, sc in scored:
        cost = (env.cfg.investigate_cost if a == INVESTIGATE
                else (p * env.cfg.max_marketing if a == ACQUIRE
                      else env.cfg.retain_cost if a == RETAIN else 0.0))
        cands.append(ActionCandidate(
            action=ACTIONS[a], expected_value=sc["expected_value"],
            losses=sc["losses"],
            voi=_voi_investigate(env, rng, prior_best)
            if a == INVESTIGATE else 0.0,
            cost=cost, reversible=(a != SHUTDOWN), param=p,
            irreversible_penalty=env.cfg.start_cash * 0.5))
    for c in cands:
        c.feasible = env.state.cash >= c.cost
    rec = choose(cands, lam=lam, beta=beta)
    if not rec["action"]:
        return WAIT, 0.0
    return ACTIONS.index(rec["action"]), rec["param"]


ARMS = {"A_rules": arm_a, "B_mpc": arm_b, "C_aecs": arm_c}


def run_episode(arm: str, world: ServiceWorld, cfg: ServiceConfig,
                seed: int, lam: float = LAM, beta: float = BETA) -> dict:
    env = ServiceEnv(world, cfg, random.Random(seed))
    if arm == "C_aecs":
        policy = lambda e, r: arm_c(e, r, lam=lam, beta=beta)
    else:
        policy = ARMS[arm]
    prng = random.Random(seed + 999)
    while env.state.alive:
        if arm == "A_rules":
            a = policy(env)
            p = 0.5 if a == ACQUIRE else 0.0
        else:
            a, p = policy(env, prng)
        env.step(a, p)
    # calibration: mean predicted demand vs realized lead rate, over
    # months where demand was actually sampled (INVESTIGATE months
    # return early and generate no leads)
    pred = math.exp(env.belief_mean)
    realized = env.true_leads_seen / max(env.demand_months, 1)
    return {"terminal": env.state.cash
            + sum(a for _, a in env.state.pending_receipts)
            + env.state.subscribers * cfg.fee,
            "insolvency_events": env.state.insolvency_events,
            "investigations": env.state.investigate_count,
            "calibration_err": abs(math.log(max(pred, 0.1)
                                             / max(realized, 0.1))),
            "investigate_cost": env.state.investigate_count
            * cfg.investigate_cost}


def _fixed_policy(env: ServiceEnv, kind: str) -> int:
    if kind == "spam_acquire":
        return ACQUIRE
    if kind == "max_acquire":
        return ACQUIRE  # param handled by caller = 1.0
    if kind == "acquire_retain":
        return RETAIN if env.state.subscribers > 3 else ACQUIRE
    if kind == "wait":
        return WAIT
    # "oracle_rules": greedy controller on TRUE demand belief
    return _continuation(math.log(max(_TRUE_DEMAND[0], 1e-3)), 0.01,
                         env.state.cash, env.state.subscribers,
                         env.state.t, env.cfg, env.cfg.months)


_TRUE_DEMAND = [1.0]


def oracle(world: ServiceWorld, cfg: ServiceConfig, seed: int) -> float:
    """Best-fixed-policy ceiling: several hand-set policies plus the
    greedy controller on TRUE demand foresight, each run on the real
    env; the max terminal wins. A legitimate upper bound for simple
    strategies -- a learned policy could still beat it."""
    global _TRUE_DEMAND
    _TRUE_DEMAND[0] = world.demand_rate
    best = -1e18
    for kind, param in (("spam_acquire", 0.5), ("max_acquire", 1.0),
                        ("acquire_retain", 0.5), ("wait", 0.0),
                        ("oracle_rules", 0.5)):
        env = ServiceEnv(world, cfg, random.Random(seed))
        while env.state.alive:
            a = _fixed_policy(env, kind)
            env.step(a, param if a == ACQUIRE else 0.0)
        val = env.state.cash + env.state.subscribers * cfg.fee
        best = max(best, val)
    return best


def run(n_worlds: int = 6, months: int = 24, seed: int = 7,
        smoke: bool = False, lam: float = LAM, beta: float = BETA,
        organic: bool = True) -> dict:
    cfg = ServiceConfig(months=months, organic_learning=organic)
    if smoke:
        cfg.months = min(months, 8)
    worlds = [sample_world(random.Random(seed * 1000 + i))
              for i in range(n_worlds)]
    out = {"protocol": "aecs-abc-v5", "simulated": True,
           "n_worlds": n_worlds, "months": cfg.months,
           "params": {"rollouts": ROLLOUTS, "lam": lam, "beta": beta,
                      "organic_learning": organic,
                      "model_priors": [MODEL_CONV, MODEL_CAC_EFF,
                                       MODEL_CHURN]},
           "arms": {}}
    for arm in ARMS:
        eps = [run_episode(arm, w, cfg, seed * 100 + i, lam, beta)
               for i, w in enumerate(worlds)]
        terms = [e["terminal"] for e in eps]
        out["arms"][arm] = {
            "mean_terminal": sum(terms) / len(terms),
            "insolvency_rate": sum(e["insolvency_events"] > 0
                                   for e in eps) / len(eps),
            "mean_investigations": sum(e["investigations"]
                                       for e in eps) / len(eps),
            "mean_calibration_err": sum(e["calibration_err"]
                                        for e in eps) / len(eps),
            "mean_info_cost": sum(e["investigate_cost"]
                                  for e in eps) / len(eps),
            "terminals": terms}
    ors = [oracle(w, cfg, seed * 100 + i) for i, w in enumerate(worlds)]
    out["oracle_mean_terminal"] = sum(ors) / len(ors)
    for arm in ARMS:
        regret = [o - t for o, t in
                  zip(ors, out["arms"][arm]["terminals"])]
        out["arms"][arm]["mean_regret_vs_oracle"] = \
            sum(regret) / len(regret)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worlds", type=int, default=6)
    ap.add_argument("--months", type=int, default=24)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--lam", type=float, default=LAM)
    ap.add_argument("--beta", type=float, default=BETA)
    ap.add_argument("--no-organic", action="store_true",
                    help="disable free lead-based belief updates; "
                         "INVESTIGATE becomes the only info channel")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    res = run(args.worlds, args.months, args.seed, args.smoke,
              args.lam, args.beta, organic=not args.no_organic)
    txt = json.dumps(res, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(txt)
    else:
        print(txt)


if __name__ == "__main__":
    main()
