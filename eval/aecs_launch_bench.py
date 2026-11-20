"""AECS A/B/C experiment v2 -- launch-or-abandon environment.

Why a second environment: eval/aecs_bench.py (service business, cheap
reversible probes, free organic learning) produced a NEGATIVE result --
VoI+CVaR did not beat plain MPC. This bench tests the spec's actual
claim in the regime where it should hold: pre-launch there is NO free
information channel (no product, no leads), PROBE costs 8x the service
probe, LAUNCH burns a sunk setup fee and starts delivery obligations, and
WAIT carries a hard deadline (launch window expiry). If active
experimentation cannot win HERE, the keep-it-simple verdict stands.

Arms (paired worlds, same seeds as aecs_bench conventions):
  A  statistical forecaster + deterministic rules controller
     (probes greedily while uncertain, then launch/abandon by threshold)
  B  world model + MPC: Monte-Carlo rollouts, argmax E[V]-cost only
  C  AECS: aecs.choose -- E[V] - lam*CVaR95 + beta*VOI, LAUNCH marked
     irreversible with a sunk-cost penalty

Metrics: terminal value, insolvency rate, probes/info cost, launch and
abandon rates, demand calibration (post-launch months only), regret vs a
best-fixed-policy oracle evaluated on the TRUE env.

All numbers SIMULATED. Protocol id: aecs-launch-v1.
"""

import argparse
import json
import math
import random
import sys

sys.path.insert(0, ".")
from aean.aecs import ActionCandidate, choose
from env.launch_env import (LaunchConfig, LaunchEnv,
                            sample_launch_world,
                            WAIT, PROBE, LAUNCH, ACQUIRE, RETAIN,
                            ABANDON, SHUTDOWN, ACTIONS, PRE_ACTIONS,
                            OPS_ACTIONS)

MODEL_CONV, MODEL_CAC_EFF, MODEL_CHURN = 0.15, 0.0025, 0.06
ROLLOUTS = 16
VOI_SAMPLES = 6
VOI_ROLLOUTS = 6
LAM, BETA = 1.0, 1.0
ACQUIRE_PARAMS = (0.5, 1.0)


# ---------- belief-greedy continuation policies ----------
def _pre_decide(bmean, bvar, cash, t, cfg, allow_probe):
    """Pre-launch greedy decision. allow_probe=False inside rollouts so
    arm B's value estimates do not get free information value -- the
    whole point is that only an explicit PROBE root (priced by VoI in
    arm C) buys information."""
    if t >= cfg.launch_deadline:
        return ABANDON
    if (allow_probe and bvar > 0.4 and cash > cfg.probe_cost * 2
            and t <= cfg.launch_deadline - 2):
        return PROBE
    return LAUNCH if math.exp(bmean) >= cfg.launch_min_pull else ABANDON


def _ops_continuation(bmean, bvar, cash, subs, t, cfg, horizon,
                      locked=False):
    """Post-launch rules (mirrors eval/aecs_bench._continuation).
    ``locked`` = inside the launch lock-in window: SHUTDOWN is illegal,
    so a cash crisis becomes RETAIN (you bleed until the contract ends)."""
    runway = cash / max(cfg.fixed_cost, 1e-3)
    if runway < 1.5:
        if locked:
            return RETAIN
        return SHUTDOWN if subs == 0 else RETAIN
    if bvar > 0.35 and cash > cfg.probe_cost * 4 and t < horizon - 3:
        return PROBE
    exp_demand = math.exp(bmean)
    if subs < exp_demand * cfg.fee / cfg.fixed_cost * 2 \
            and cash > cfg.fixed_cost * 3:
        return ACQUIRE
    if subs > 5:
        return RETAIN
    return WAIT


def _continuation(bmean, bvar, cash, subs, t, cfg, horizon,
                  phase="ops", allow_probe=False, locked=False):
    if phase == "pre":
        return _pre_decide(bmean, bvar, cash, t, cfg, allow_probe)
    return _ops_continuation(bmean, bvar, cash, subs, t, cfg, horizon,
                             locked=locked)


# ---------- arm A: rules controller ----------
def arm_a(env: LaunchEnv):
    s, c = env.state, env.cfg
    a = _continuation(env.belief_mean, env.belief_var, s.cash,
                      s.subscribers, s.t, c, c.months, phase=s.phase,
                      allow_probe=True,
                      locked=(s.phase == "ops"
                              and s.ops_months < c.lock_in_months))
    return a, 0.5 if a == ACQUIRE else 0.0


# ---------- rollout model (mirrors LaunchEnv.step) ----------
def _simulate(env: LaunchEnv, action: int, param: float,
              rng: random.Random, init_belief=None,
              credit_info: bool = True,
              allow_probe: bool = False) -> dict:
    """Monte-Carlo rollout inside the agent's parametric world model.

    Samples demand from the BELIEF distribution, uses MODEL_* priors for
    hidden params, and mirrors LaunchEnv accounting (probe cost, sunk
    launch setup, deadline expiry, payment delay, insolvency). With
    credit_info=False a PROBE root pays its cost but does not shrink
    belief variance -- its information benefit is priced separately by
    the VoI term (arm C only). init_belief evaluates continuation under
    a counterfactual posterior.
    """
    cfg = env.cfg
    cash = env.state.cash
    subs = env.state.subscribers
    pending = list(env.state.pending_receipts)
    phase = env.state.phase
    if phase == "ops":
        subs = env.state.subscribers
    else:
        subs = 0
    launched = env.state.launched
    ops_m = env.state.ops_months
    t = env.state.t
    if init_belief is not None:
        bmean, bvar = init_belief
        action = WAIT
    else:
        bmean, bvar = env.belief_mean, env.belief_var
    insolvent = 0

    def settle(tt):
        nonlocal cash, pending
        due = sum(a for land, a in pending if land <= tt)
        pending = [(l, a) for l, a in pending if l > tt]
        cash += due

    def probe_update():
        nonlocal bmean, bvar
        sig = rng.gauss(bmean, math.sqrt(max(bvar, 0.05))
                        / math.sqrt(cfg.probe_sharpness))
        prec, sprec = 1.0 / bvar, cfg.probe_sharpness
        bmean = (bmean * prec + sig * sprec) / (prec + sprec)
        bvar = 1.0 / (prec + sprec)

    # root action
    if action == PROBE:
        cash -= cfg.probe_cost
        if credit_info:
            probe_update()
    elif action == LAUNCH:
        cash -= cfg.launch_setup
        phase = "ops"
        launched = True
    elif action == ABANDON:
        return {"terminal": cash, "loss": max(0.0, cfg.start_cash - cash),
                "insolvent": 0}
    elif action == WAIT:
        if phase == "pre":
            cash -= cfg.wait_cost
    elif action == ACQUIRE:
        if phase == "ops":
            cash -= min(max(param, 0.0), 1.0) * cfg.max_marketing
            subs += int(min(max(param, 0.0), 1.0)
                        * cfg.max_marketing * MODEL_CAC_EFF)
    elif action == RETAIN:
        if phase == "ops":
            cash -= cfg.retain_cost
    elif action == SHUTDOWN:
        settle(cfg.months)
        terminal = cash + sum(a for _, a in pending)
        return {"terminal": terminal,
                "loss": max(0.0, cfg.start_cash - terminal),
                "insolvent": 0}

    horizon = cfg.months
    while t < horizon and cash >= 0:
        t += 1
        settle(t)
        if phase == "pre":
            if t >= cfg.launch_deadline:
                break  # opportunity expired
            act = _continuation(bmean, bvar, cash, subs, t, cfg,
                                horizon, phase="pre",
                                allow_probe=allow_probe)
            if act == LAUNCH:
                cash -= cfg.launch_setup
                phase = "ops"
                launched = True
                continue  # launch consumes the month, like the env
            if act == ABANDON:
                break
            if act == PROBE:
                cash -= cfg.probe_cost
                probe_update()
            continue
        # ops month: organic subs ~ Poisson(belief pull) directly --
        # belief is over market pull = demand*conv, not raw demand
        locked = ops_m < cfg.lock_in_months
        ops_m += 1
        lam = math.exp(bmean) * math.exp(bvar / 2)
        l = math.exp(-lam); k, p = 0, 1.0
        while p > l:
            k += 1; p *= rng.random()
        organic = k - 1
        if cfg.organic_learning:
            obs_log = math.log(max(organic, 0.5))
            bmean += 0.15 * (obs_log - bmean)
            bvar = max(0.05, bvar * 0.98)
        new_subs = organic
        act = _continuation(bmean, bvar, cash, subs, t, cfg, horizon,
                            phase="ops", locked=locked)
        acquire_subs = 0
        if act == ACQUIRE:
            spend = 0.5 * cfg.max_marketing
            cash -= spend
            acquire_subs = int(spend * MODEL_CAC_EFF)
        elif act == RETAIN:
            cash -= cfg.retain_cost
        elif act == PROBE:
            cash -= cfg.probe_cost
            probe_update()
        elif act == SHUTDOWN:
            break
        # mirror env: churn hits existing subs; new + acquired subs are
        # added after (exempt from this month's churn)
        churn = MODEL_CHURN * (1 - cfg.retain_churn_relief
                               if act == RETAIN else 1.0)
        subs = max(0, subs - int(subs * churn)
                   if subs * churn >= 1 else subs
                   - (1 if rng.random() < subs * churn else 0)) \
            + new_subs + acquire_subs
        cash -= cfg.fixed_cost + subs * cfg.per_sub_cost
        pending.append((t + cfg.payment_delay, subs * cfg.fee))
        if cash < 0:
            insolvent += 1
            cash = 0.0
            break
    settle(horizon)
    terminal = cash + sum(a for _, a in pending)
    loss = max(0.0, cfg.start_cash - terminal) + insolvent * cfg.fixed_cost
    return {"terminal": terminal, "loss": loss, "insolvent": insolvent}


def _legal_actions(env: LaunchEnv):
    if env.state.phase == "pre":
        return PRE_ACTIONS
    acts = OPS_ACTIONS
    if env.state.ops_months < env.cfg.lock_in_months:
        acts = tuple(a for a in acts if a != SHUTDOWN)
    return acts


def _score_action(env: LaunchEnv, action: int, param: float,
                  rng: random.Random, rollouts: int = ROLLOUTS) -> dict:
    # PROBE's E[V] excludes its information benefit (credit_info=False);
    # per the spec decomposition that value lives in the VoI term.
    credit = action != PROBE
    terms = [_simulate(env, action, param, rng, credit_info=credit)
             for _ in range(rollouts)]
    return {"expected_value": sum(t["terminal"] for t in terms) / len(terms),
            "losses": [t["loss"] for t in terms],
            "insolvent": sum(t["insolvent"] for t in terms)}


def _ev_under_belief(env: LaunchEnv, belief, rng: random.Random) -> float:
    # allow_probe=True: V* is the value of the best continuation policy,
    # which includes future probes -- otherwise VoI only prices a single
    # probe and multi-step information value is missed
    terms = [_simulate(env, WAIT, 0.0, rng, init_belief=belief,
                       allow_probe=True)
             for _ in range(VOI_ROLLOUTS)]
    return sum(t["terminal"] for t in terms) / len(terms)


def _voi_probe(env: LaunchEnv, rng: random.Random,
               prior_best_ev: float) -> float:
    """VoI of PROBE: E_s[V*(posterior(s))] - V*(prior). Under belief the
    latent log-demand is N(bmean, bvar); the probe signal is latent +
    noise, so s ~ N(bmean, bvar + noise^2). Floored at 0."""
    m, v = env.belief_mean, max(env.belief_var, 0.05)
    c = env.cfg
    post_v = 1.0 / (1.0 / v + c.probe_sharpness)
    total = 0.0
    for _ in range(VOI_SAMPLES):
        sig = rng.gauss(m, math.sqrt(v + c.lead_noise ** 2))
        post_m = (m / v + sig * c.probe_sharpness) / (1.0 / v
                                                    + c.probe_sharpness)
        total += _ev_under_belief(env, (post_m, post_v), rng)
    return max(0.0, total / VOI_SAMPLES - prior_best_ev)


def _action_cost(env: LaunchEnv, action: int, param: float) -> float:
    c = env.cfg
    if action == PROBE:
        return c.probe_cost
    if action == LAUNCH:
        return c.launch_setup
    if action == WAIT:
        return c.wait_cost if env.state.phase == "pre" else 0.0
    if action == ACQUIRE:
        return min(max(param, 0.0), 1.0) * c.max_marketing
    if action == RETAIN:
        return c.retain_cost
    return 0.0


# ---------- arms B and C ----------
def _candidates(env: LaunchEnv, rng: random.Random, rollouts: int):
    scored = []
    for a in _legal_actions(env):
        params = ACQUIRE_PARAMS if a == ACQUIRE else (0.0,)
        for p in params:
            sc = _score_action(env, a, p, rng, rollouts)
            scored.append((a, p, sc))
    # V*(prior): probe-capable continuation value under current belief --
    # the consistent baseline for the VoI difference
    prior_best = _ev_under_belief(env, (env.belief_mean, env.belief_var),
                                  rng)
    cands = []
    for a, p, sc in scored:
        cost = _action_cost(env, a, p)
        cands.append(ActionCandidate(
            action=ACTIONS[a], expected_value=sc["expected_value"],
            losses=sc["losses"],
            voi=0.0, cost=0.0,   # costs already netted inside rollouts
            reversible=(a != LAUNCH),
            # commitment premium only -- the sunk cash is already inside
            # the rollout EV/losses; charging it again double-counts
            irreversible_penalty=(env.cfg.launch_setup * 0.25
                                  if a == LAUNCH else 0.0),
            param=p,
            feasible=env.state.cash >= cost))
    return cands, scored, prior_best


def arm_b(env: LaunchEnv, rng: random.Random, rollouts: int = ROLLOUTS):
    """Candidate B: EWM + MPC, argmax E[V] only."""
    cands, _, _ = _candidates(env, rng, rollouts)
    feas = [c for c in cands if c.feasible]
    if not feas:
        return WAIT, 0.0
    best = max(feas, key=lambda c: c.expected_value)
    return ACTIONS.index(best.action), best.param


def arm_c(env: LaunchEnv, rng: random.Random,
          lam: float = LAM, beta: float = BETA,
          rollouts: int = ROLLOUTS) -> tuple:
    """Candidate C: AECS chooser -- E[V] - lam*CVaR95 + beta*VOI."""
    cands, scored, prior_best = _candidates(env, rng, rollouts)
    for c in cands:
        if c.action == "PROBE":
            c.voi = _voi_probe(env, rng, prior_best)
    rec = choose(cands, lam=lam, beta=beta)
    if not rec["action"]:
        return WAIT, 0.0
    return ACTIONS.index(rec["action"]), rec["param"]


ARMS = {"A_rules": arm_a, "B_mpc": arm_b, "C_aecs": arm_c}


# ---------- episodes ----------
def run_episode(arm: str, world, cfg: LaunchConfig, seed: int,
                lam: float = LAM, beta: float = BETA,
                rollouts: int = ROLLOUTS) -> dict:
    env = LaunchEnv(world, cfg, random.Random(seed))
    prng = random.Random(seed + 999)
    while env.state.alive:
        if arm == "A_rules":
            a, p = arm_a(env)
        elif arm == "C_aecs":
            a, p = arm_c(env, prng, lam=lam, beta=beta, rollouts=rollouts)
        else:
            a, p = arm_b(env, prng, rollouts=rollouts)
        env.step(a, p)
    pred = math.exp(env.belief_mean)
    realized = env.true_leads_seen / max(env.demand_months, 1)
    # no subscriber liquidation value: terminal = cash + receivables
    # only, so a bad launch is genuinely bad
    return {"terminal": env.state.cash
            + sum(a for _, a in env.state.pending_receipts),
            "insolvency_events": env.state.insolvency_events,
            "probes": env.state.probe_count,
            "launched": env.state.launched,
            "phase": env.state.phase,
            "calibration_err": abs(math.log(max(pred, 0.1)
                                             / max(realized, 0.1)))
            if env.demand_months else None,
            "info_cost": env.state.probe_count * cfg.probe_cost}


# ---------- oracle: best fixed/scripted policy on the TRUE env ----------
def _oracle_policy(env: LaunchEnv, kind: str):
    s = env.state
    if kind == "abandon":
        return ABANDON if s.phase == "pre" else SHUTDOWN, 0.0
    if kind == "launch_spam":
        if s.phase == "pre":
            return LAUNCH, 0.0
        return (RETAIN if s.subscribers > 20 else ACQUIRE), 1.0
    if kind == "launch_balanced":
        if s.phase == "pre":
            return LAUNCH, 0.0
        a = _ops_continuation(env.belief_mean, env.belief_var, s.cash,
                              s.subscribers, s.t, env.cfg, env.cfg.months,
                              locked=s.ops_months < env.cfg.lock_in_months)
        return a, 0.5 if a == ACQUIRE else 0.0
    if kind == "probe_then":
        # honest-information ceiling: probe while uncertain, then decide
        # on the posterior, then balanced ops
        if s.phase == "pre":
            a = _pre_decide(env.belief_mean, env.belief_var, s.cash,
                            s.t, env.cfg, allow_probe=True)
            return a, 0.0
        a = _ops_continuation(env.belief_mean, env.belief_var, s.cash,
                              s.subscribers, s.t, env.cfg, env.cfg.months,
                              locked=s.ops_months < env.cfg.lock_in_months)
        return a, 0.5 if a == ACQUIRE else 0.0
    # "truth_decide": cheating foresight -- belief pinned to TRUE demand
    if s.phase == "pre":
        import math as _m
        bm = _m.log(max(env.world.demand_rate * env.world.conv, 1e-3))
        a = _pre_decide(bm, 0.01, s.cash, s.t, env.cfg, allow_probe=False)
        return a, 0.0
    a = _ops_continuation(math.log(max(env.world.demand_rate
                                          * env.world.conv, 1e-3)),
                          0.01, s.cash, s.subscribers, s.t, env.cfg,
                          env.cfg.months,
                          locked=s.ops_months < env.cfg.lock_in_months)
    return a, 0.5 if a == ACQUIRE else 0.0


def oracle(world, cfg: LaunchConfig, seed: int) -> float:
    best = -1e18
    for kind in ("abandon", "launch_spam", "launch_balanced",
                 "probe_then", "truth_decide"):
        env = LaunchEnv(world, cfg, random.Random(seed))
        while env.state.alive:
            a, p = _oracle_policy(env, kind)
            env.step(a, p)
        val = (env.state.cash
               + sum(a for _, a in env.state.pending_receipts))
        best = max(best, val)
    return best


# ---------- runner ----------
def run(n_worlds: int = 8, months: int = 18, seed: int = 7,
        smoke: bool = False, lam: float = LAM, beta: float = BETA,
        rollouts: int = ROLLOUTS) -> dict:
    cfg = LaunchConfig(months=months)
    if smoke:
        cfg.months = min(months, 10)
    worlds = [sample_launch_world(random.Random(seed * 1000 + i))
              for i in range(n_worlds)]
    out = {"protocol": "aecs-launch-v1", "simulated": True,
           "n_worlds": n_worlds, "months": cfg.months,
           "params": {"rollouts": rollouts, "lam": lam, "beta": beta,
                      "model_priors": [MODEL_CONV, MODEL_CAC_EFF,
                                       MODEL_CHURN],
                      "launch_deadline": cfg.launch_deadline,
                      "launch_setup": cfg.launch_setup,
                      "probe_cost": cfg.probe_cost},
           "arms": {}}
    for arm in ARMS:
        eps = [run_episode(arm, w, cfg, seed * 100 + i, lam, beta,
                           rollouts)
               for i, w in enumerate(worlds)]
        terms = [e["terminal"] for e in eps]
        cal = [e["calibration_err"] for e in eps
               if e["calibration_err"] is not None]
        out["arms"][arm] = {
            "mean_terminal": sum(terms) / len(terms),
            "insolvency_rate": sum(e["insolvency_events"] > 0
                                   for e in eps) / len(eps),
            "mean_probes": sum(e["probes"] for e in eps) / len(eps),
            "launch_rate": sum(e["launched"] for e in eps) / len(eps),
            "mean_calibration_err": (sum(cal) / len(cal)) if cal else None,
            "mean_info_cost": sum(e["info_cost"] for e in eps) / len(eps),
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
    ap.add_argument("--worlds", type=int, default=8)
    ap.add_argument("--months", type=int, default=18)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--lam", type=float, default=LAM)
    ap.add_argument("--beta", type=float, default=BETA)
    ap.add_argument("--rollouts", type=int, default=ROLLOUTS)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    res = run(args.worlds, args.months, args.seed, args.smoke,
              args.lam, args.beta, args.rollouts)
    txt = json.dumps(res, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(txt)
    else:
        print(txt)


if __name__ == "__main__":
    main()
