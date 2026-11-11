"""Defer-under-shift probe (`defer-shift-v1`).

The marked regime gate already works: `puct_defer`/`ranker_defer` defer
to rules the moment observable citizen fields (obs 16..18) go nonzero,
and `trt_w06_defer` cleared the canonical promotion rule with citizens
exact-ties by construction `[MEASURED]`. What is NOT measured is a
GENERIC defer: a shift whose footprint never reaches the dedicated obs
fields.

This probe creates one. Sector spec parameters are pushed outside the
range `sample_axes`/`spec_from_axes` can produce, while the obs schema
stays identical and the citizen fields stay zero:

    base_growth        -0.08   (natural: -0.01 .. 0.05)
    competitor_strength 3.00   (natural:  0.20 .. 1.50)
    price_sensitivity   4.50   (natural:  0.50 .. 2.50)

Two candidate detectors, both operating on observable streams only:
  - unc head: model(obs)["uncertainty"] > ceiling (the lagging one:
    measured ~5-step lag, and gating PUCT on it changed nothing)
  - ResidualCusum: CUSUM over persistence-forecast bin misses -- fires
    when realized transitions stop looking like the trained regime,
    which is the actual definition of OOD dynamics

Measurements:
  1. detection lag: first fire step (shift applied at reset or
     --shift-step mid-episode)
  2. false-alarm rate: in-distribution episodes with any fire -- a
     detector that always fires is a detector that says nothing
  3. decision benefit: paired survival of {puct, puct+cusum-defer,
     rules} under the shifted regime -- defer is only worth a gate if
     the gated arm recovers toward rules-level survival while the
     ungated learned policy does not

Detector calibration (the honest part): a persistence CUSUM fires
in-distribution at step ~3 because the `month` counter misses every
step by construction. The detector therefore runs on a RidgeTransition
fit on in-dist transitions, with a per-field drift allowance set to
the ridge's held-out in-dist miss rate + margin -- the allowance IS
the measured in-distribution noise floor, not a guess.

    PYTHONPATH=. python scripts/defer_shift_probe.py --smoke
    PYTHONPATH=. python scripts/defer_shift_probe.py \
        --episodes 12 --horizon 20 --out data/defer_shift_probe.json
"""
import argparse
import json
import random
import time
from dataclasses import replace

import torch
torch.set_num_threads(1)

import numpy as np

from eval.baselines import (rules_policy, puct_search, puct_gated,
                            draw_axes)
from env.economy import (EconomyConfig, EconomyEnv, BINS_PER_FIELD,
                         N_STATE_FIELDS)
from env.generation import sample_axes
from belief import ResidualCusum
from belief.forecaster import RidgeTransition

PROTOCOL = "defer-shift-v1"
SHIFT = {"base_growth": -0.08, "competitor_strength": 3.0,
         "price_sensitivity": 4.5}
# natural ranges from env/generation.spec_from_axes, for the report
NATURAL = {"base_growth": (-0.01, 0.05),
           "competitor_strength": (0.2, 1.5),
           "price_sensitivity": (0.5, 2.5)}
UNC_CEILING = 0.5
CUSUM_H = 2.0
ALLOWANCE_MARGIN = 0.10     # per-field allowance = in-dist miss + this
MIN_MISS_BINS = 2           # |pred-real| >= 2 bins counts as a miss:
                          # off-by-one is quantisation noise, a real
                          # dynamics shift misses several bins wide


def _shifted(env: EconomyEnv, shift_step: int, step: int):
    """Apply the unmarked dynamics shift inside a live episode."""
    if step == shift_step:
        env.spec = replace(env.spec, **SHIFT)


# ---------------- learned discriminator arm ----------------
# A dynamics shift may not mark raw obs at all -- it only shows in
# transitions. The discriminator therefore reads [f_t, f_t - f_{t-1}]:
# the state AND its one-step delta, where a changed dynamics parameter
# leaves a footprint.

def harvest_transitions(cfg, seed, n_episodes, horizon, shift=False):
    """Rules-driven episodes -> (f_t, delta f) feature rows. Cheap:
    rules decisions are microseconds. Labeled 0=in-dist, 1=shifted by
    the caller."""
    rng = random.Random(seed)
    env = EconomyEnv(cfg)
    rows = []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        if shift:
            env.spec = replace(env.spec, **SHIFT)
        prev = None
        for _ in range(horizon):
            f = env.obs_features()[0]
            if prev is not None:
                rows.append(torch.cat([f, f - prev]))
            prev = f.clone()
            a, p = rules_policy(env)
            _, _, done, _ = env.step(a, list(p))
            if done:
                break
    return torch.stack(rows) if rows else torch.zeros(0, 2)


def episode_means(clf, cfg, seed, n_episodes, horizon, shift=False):
    """Per-episode MEAN P(shift): a regime shift is a persistent
    condition, so the right test statistic aggregates over the whole
    episode -- a small consistent per-transition bias becomes
    separable at episode level."""
    rng = random.Random(seed)
    env = EconomyEnv(cfg)
    means = []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        if shift:
            env.spec = replace(env.spec, **SHIFT)
        prev, ps = None, []
        for _ in range(horizon):
            f = env.obs_features()[0]
            if prev is not None:
                x = torch.cat([f, f - prev]).unsqueeze(0)
                with torch.no_grad():
                    ps.append(torch.sigmoid(clf(x).squeeze(-1)).item())
            prev = f.clone()
            a, p = rules_policy(env)
            _, _, done, _ = env.step(a, list(p))
            if done:
                break
        if ps:
            means.append(float(np.mean(ps)))
    return np.asarray(means)


def train_disc(seed: int, n_episodes: int = 24, horizon: int = 16,
               epochs: int = 400):
    """Logistic discriminator: P(shift | transition features).
    Operating point = 99th percentile of in-dist scores -- calibrated
    on the deployment distribution, not tuned on results."""
    import torch.nn.functional as Fn
    X0 = harvest_transitions(EconomyConfig(seed=seed), seed,
                             n_episodes, horizon)
    X1 = harvest_transitions(EconomyConfig(seed=seed + 1), seed + 1,
                             n_episodes, horizon, shift=True)
    clf = torch.nn.Linear(X0.shape[1], 1)
    opt = torch.optim.Adam(clf.parameters(), lr=1e-2)
    X = torch.cat([X0, X1])
    y = torch.cat([torch.zeros(len(X0)), torch.ones(len(X1))])
    for _ in range(epochs):
        loss = Fn.binary_cross_entropy_with_logits(
            clf(X).squeeze(-1), y)
        opt.zero_grad()
        loss.backward()
        opt.step()
    with torch.no_grad():
        p_in = torch.sigmoid(clf(X0).squeeze(-1))
        p_sh = torch.sigmoid(clf(X1).squeeze(-1))
    # operating point: 99th pct of EPISODE-MEAN in-dist scores, not
    # per-transition -- the test statistic is the episode mean
    ep_in = episode_means(clf, EconomyConfig(seed=seed + 2), seed + 2,
                          n_episodes, horizon)
    thr = float(np.quantile(ep_in, 0.99)) if len(ep_in) else 0.99
    return clf, thr, {"p_in_dist": float(p_in.mean()),
                      "p_shift": float(p_sh.mean()),
                      "ep_mean_in": float(ep_in.mean()) if len(ep_in) else None,
                      "loss": float(loss)}


def rules_disc_defer(clf, threshold: float):
    """Detection-only arm driven by the discriminator: acts as rules
    every step; records hits when P(shift|transition) > threshold."""
    state = {"prev": None, "hits": []}

    def reset():
        state["prev"] = None
        state["hits"] = []
        state["ps"] = []

    def pick(env):
        f = env.obs_features()[0]
        if state["prev"] is not None:
            x = torch.cat([f, f - state["prev"]]).unsqueeze(0)
            with torch.no_grad():
                p = torch.sigmoid(clf(x).squeeze(-1)).item()
            state["ps"].append(p)
            # fire when the episode-mean P(shift) so far exceeds the
            # in-dist operating point -- persistent-bias aggregation,
            # not single-transition noise
            if np.mean(state["ps"]) > threshold:
                state["hits"].append(env.state.month)
        state["prev"] = f.clone()
        return rules_policy(env)

    pick.reset = reset
    pick.hits = lambda: list(state["hits"])
    return pick


def rules_unc_defer(model, ceiling: float = UNC_CEILING):
    """Detection-only arm on the unc head -- the only signal that has
    EVER separated regimes (0.29 in-dist vs 0.85 citizens). One forward
    per step; records hits when unc > ceiling. Acts as rules either
    way so its fire rate is comparable to the other arms."""
    state = {"hits": []}

    def reset():
        state["hits"] = []

    def pick(env):
        obs = env.obs_tokens()
        with torch.no_grad():
            if model(obs)["uncertainty"].item() > ceiling:
                state["hits"].append(env.state.month)
        return rules_policy(env)

    pick.reset = reset
    pick.hits = lambda: list(state["hits"])
    return pick


def calibrate_detector(model=None, seed: int = 0, episodes: int = 6,
                       horizon: int = 20,
                       margin: float = ALLOWANCE_MARGIN,
                       n_sims: int = 8, depth: int = 2,
                       policy=None):
    """Fit the residual base on scripted in-dist pairs, then measure
    per-field miss under the DEPLOYED policy (PUCT) in-distribution.

    This is the piece the first probe version got wrong: a generic
    corpus allowance fires at step ~3 under PUCT because the residual
    distribution is policy-dependent -- the gate must be calibrated on
    the action stream it will actually police. Returns (transition,
    allowance vector, measured miss rates under the deployed policy)."""
    from training.wm_pretrain import collect_pairs
    tr = collect_pairs(max(episodes, 4), seed=seed, horizon=horizon)
    ridge = RidgeTransition.fit(tr)
    pol = policy or puct_search(model, n_sims=n_sims, depth=depth)
    rng = random.Random(seed + 1)
    miss_acc = np.zeros(N_STATE_FIELDS)
    n = 0
    env = EconomyEnv(EconomyConfig(seed=seed + 1))
    for _ in range(episodes):
        env.reset(axes=sample_axes(rng))
        for _ in range(horizon):
            obs = env.obs_tokens()
            a, p = pol(env)
            env.step(a, list(p))
            pred = ridge.next_bins(obs, a, p)
            real = env.obs_tokens()[0].numpy() - \
                np.arange(N_STATE_FIELDS) * BINS_PER_FIELD
            miss_acc += (np.abs(pred - real) >= MIN_MISS_BINS)
            n += 1
            if env.state.cash <= 0:
                break
    miss = miss_acc / max(n, 1)
    allowance = np.clip(miss + margin, 0.05, 1.0)
    return ridge, allowance, miss


def rules_cusum_detector(transition, allowance, h: float = CUSUM_H):
    """Detection-only arm: always acts as rules_policy while the CUSUM
    watches realized transitions. Measures fire rate / detection lag
    without paying PUCT's per-step cost -- the residual stream doesn't
    care which policy produced it, only that the same policy drives
    calibration and deployment."""
    state = {"cu": None, "prev": None, "hits": []}

    def reset():
        state["cu"] = ResidualCusum(drift_allowance=np.asarray(allowance),
                                    h=h, h_pool=float("inf"),
                                    min_miss_bins=MIN_MISS_BINS)
        state["prev"] = None
        state["hits"] = []

    def pick(env):
        obs = env.obs_tokens()
        if state["prev"] is not None:
            po, pa, pp = state["prev"]
            if state["cu"].update(transition, po, pa, pp, obs):
                state["hits"].append(env.state.month)
        a, p = rules_policy(env)
        state["prev"] = (obs, a, list(p))
        return a, p

    pick.reset = reset
    pick.hits = lambda: list(state["hits"])
    return pick


def puct_defer_cusum(model, transition, allowance,
                     n_sims: int = 8, depth: int = 2,
                     h: float = CUSUM_H, h_pool: float = float("inf"),
                     unc_ceiling: float = None):
    """Generic OOD defer: ResidualCusum on persistence-forecast
    residuals, updated from the REALIZED transition each step; when it
    fires the policy defers to rules. Optional unc fallback for shifts
    the residual stream doesn't expose. Detection state lives in the
    closure -- reset per episode by the runner."""
    from aean.planner import puct_plan
    from env.trace import action_grid
    state = {"cu": None, "prev": None, "hits": []}

    def reset():
        # per-field CUSUM only: the pooled term double-counts stochastic
        # noise across 19 fields and fired in-distribution at step ~3.
        # Per-field also attributes the shift -- hits carry field ids.
        state["cu"] = ResidualCusum(drift_allowance=np.asarray(allowance),
                                    h=h, h_pool=h_pool,
                                    min_miss_bins=MIN_MISS_BINS)
        state["prev"] = None
        state["hits"] = []

    def pick(env):
        obs = env.obs_tokens()
        if state["prev"] is not None:
            po, pa, pp = state["prev"]
            if state["cu"].update(transition, po, pa, pp, obs):
                state["hits"].append(env.state.month)
        if state["cu"].shifted:
            a, p = rules_policy(env)
            state["prev"] = (obs, a, list(p))
            return a, p
        if unc_ceiling is not None:
            with torch.no_grad():
                if model(obs)["uncertainty"].item() > unc_ceiling:
                    a, p = rules_policy(env)
                    state["prev"] = (obs, a, list(p))
                    return a, p
        a, p = puct_search(model, n_sims=n_sims, depth=depth)(env)
        state["prev"] = (obs, a, list(p))
        return a, p

    pick.reset = reset
    pick.hits = lambda: list(state["hits"])
    return pick


def _episode(env, axes, policy, horizon, shift_step):
    env.reset(axes=axes)
    if hasattr(policy, "reset"):
        policy.reset()
    _shifted(env, shift_step, 0)
    total, steps, died, death = 0.0, 0, False, None
    t0 = time.perf_counter()
    for step in range(horizon):
        if step > 0:
            _shifted(env, shift_step, step)
        a, p = policy(env)
        _, r, done, info = env.step(a, list(p))
        total += r
        steps += 1
        if done:
            died = env.state.cash <= 0 or info["death"] is not None
            death = info["death"]
            break
    dt = (time.perf_counter() - t0) / max(steps, 1)
    return {"months": env.state.month, "died": died, "death": death,
            "total_reward": total, "decision_ms": dt * 1000,
            "detector_hits": (policy.hits() if hasattr(policy, "hits")
                              else None)}


def _eval_policy(name, policy_factory, axes_list, cfg, horizon,
                 seed_base, shift_step):
    """Paired evaluation: same axes, same env seeds across arms."""
    outs = []
    for i, axes in enumerate(axes_list):
        ep = EconomyConfig(**{**vars(cfg), "seed": seed_base + i})
        env = EconomyEnv(ep)
        pol = policy_factory() if callable(policy_factory) else policy_factory
        outs.append(_episode(env, axes, pol, horizon, shift_step))
    n = len(outs)
    surv = sum(not o["died"] for o in outs) / n
    hits = [o["detector_hits"] for o in outs
            if o["detector_hits"] is not None]
    first_hits = [min(h) for h in hits if h]
    return {"name": name, "episodes": n,
            "survival_rate": surv,
            "se_survival": (surv * (1 - surv) / n) ** 0.5,
            "mean_return": sum(o["total_reward"] for o in outs) / n,
            "mean_months": sum(o["months"] for o in outs) / n,
            "mean_decision_ms": sum(o["decision_ms"] for o in outs) / n,
            "deaths": {d: sum(1 for o in outs if o["death"] == d)
                       for d in {o["death"] for o in outs if o["death"]}},
            "fire_rate": (len(first_hits) / n) if hits else None,
            "mean_first_hit": (sum(first_hits) / len(first_hits)
                               if first_hits else None),
            "outcomes": outs}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ckpt", default="data/bakeoff_ckpt_19f.pt")
    ap.add_argument("--episodes", type=int, default=12)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--sims", type=int, default=8)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--shift-step", type=int, default=0,
                    help="episode step the dynamics shift applies "
                         "(0 = OOD from the start; >0 = measures "
                         "detection lag after a mid-episode break)")
    ap.add_argument("--seed", type=int, default=7700)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--detect-only", action="store_true",
                    help="detection stats only: rules-driven episodes, "
                         "no model load, no PUCT arms -- cheap on "
                         "memory-tight boxes")
    ap.add_argument("--with-unc", action="store_true",
                    help="detect-only: also load --ckpt and measure the "
                         "unc head arm (one forward/step, no PUCT)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    episodes = 2 if args.smoke else args.episodes
    horizon = 5 if args.smoke else args.horizon
    sims = 2 if args.smoke else args.sims

    model = None
    if not args.detect_only or args.with_unc:
        from training.pipeline import load_any_checkpoint
        model, _ = load_any_checkpoint(args.ckpt)
        model.eval()

    # rules-driven calibration is microseconds; PUCT calibration is the
    # expensive path, so it gets fewer episodes
    calib_eps = episodes if args.detect_only else max(2, episodes // 3)
    ridge, allowance, in_dist_miss = calibrate_detector(
        model, args.seed + 1, episodes=calib_eps,
        horizon=horizon, n_sims=sims, depth=args.depth,
        policy=rules_policy if args.detect_only else None)
    print(f"[calibrate] in-dist miss under DEPLOYED policy "
          f"mean={in_dist_miss.mean():.3f} "
          f"max={in_dist_miss.max():.3f} -> "
          f"allowance mean={allowance.mean():.3f}")

    disc = None
    if args.detect_only:
        disc = train_disc(args.seed + 42, n_episodes=max(8, episodes),
                          horizon=horizon)
        clf, thr, dm = disc
        print(f"[disc] P(shift): in-dist={dm['p_in_dist']:.3f} "
              f"shifted={dm['p_shift']:.3f} thr(99th in-dist)={thr:.3f}")

    axes = draw_axes(episodes, args.seed)
    regimes = {"in_dist": None, "shifted_unmarked": args.shift_step}
    report = {"protocol": PROTOCOL, "ckpt": args.ckpt,
              "shift": SHIFT, "natural_ranges": NATURAL,
              "episodes": episodes, "horizon": horizon,
              "sims": sims, "depth": args.depth,
              "shift_step": args.shift_step,
              "unc_ceiling": UNC_CEILING, "cusum_h": CUSUM_H,
              "calibration": {"base": "ridge_transition",
                              "in_dist_miss": in_dist_miss.tolist(),
                              "allowance": allowance.tolist()},
              "disc": None if disc is None else disc[2],
              "regimes": {}, "basis": "simulated",
              "ground_truth": False}
    for rname, sstep in regimes.items():
        if args.detect_only:
            arms = {"rules_cusum": lambda: rules_cusum_detector(
                        ridge, allowance)}
            if disc is not None:
                clf, thr, disc_meta = disc
                arms["rules_disc"] = lambda: rules_disc_defer(clf, thr)
            if args.with_unc:
                arms["rules_unc"] = lambda: rules_unc_defer(
                    model, UNC_CEILING)
        else:
            arms = {
                "rules": lambda: rules_policy,
                "puct": lambda: puct_search(model, n_sims=sims,
                                            depth=args.depth),
                "puct_unc_defer": lambda: puct_gated(
                    model, n_sims=sims, depth=args.depth,
                    unc_ceiling=UNC_CEILING),
                "puct_cusum_defer": lambda: puct_defer_cusum(
                    model, ridge, allowance, n_sims=sims,
                    depth=args.depth),
            }
        cells = {}
        for aname, fac in arms.items():
            cells[aname] = _eval_policy(
                aname, fac, axes, EconomyConfig(), horizon,
                args.seed * 1000, sstep if sstep is not None else -1)
        # citizen-field check: prove the shift never marked the obs
        env = EconomyEnv(EconomyConfig(seed=args.seed))
        env.reset(axes=axes[0])
        env.spec = replace(env.spec, **SHIFT)
        marked = bool((env.obs_tokens()[0, 16:19]
                       % BINS_PER_FIELD != 0).any().item())
        report["regimes"][rname] = {
            "cells": cells,
            "obs_citizen_fields_marked": marked}
        # incremental write after EVERY regime: long probes on this
        # box have died silently twice -- partial results beat a
        # silent kill losing everything
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2, default=str)
        print(f"=== {rname} (citizen_fields_marked={marked}) ===")
        for aname, c in cells.items():
            extra = ""
            if c["fire_rate"] is not None:
                extra = (f" fire_rate={c['fire_rate']:.2f}"
                         f" first_hit={c['mean_first_hit']}")
            print(f"  {aname:<20} surv={c['survival_rate']:.2f}"
                  f"+/-{c['se_survival']:.2f} ret={c['mean_return']:+.2f}"
                  f" ms={c['mean_decision_ms']:.0f}{extra}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, default=str)
        print(f"wrote {args.out}")
    return report


if __name__ == "__main__":
    main()
