"""awi-dec-v20: whale-churn exposure hedging at decision level.

Question: can whale exposure magnitude have ex ante decision value through
robust capital hedging even when whale event timing is unpredictable?

Arms:
  blind        scripted_founder unchanged.
  null_fixed   detection-free fixed hedge rho=0.10.
  oracle_rho   non-deployable upper bound: rho=true whale fraction /
               visible segment count from episode start.
  detected_rho episode-deduplicated scan_whale_churn history; reject=0,
               defer=0.5*w_hat, promote=w_hat.

Reserve rule: throttle only the magnitude of BUILD/BUY/SPEND/HIRE when the
baseline runway gate would have allowed the action but the stricter hedge
would not. The hedge requires post-action cash >= runway_floor*burn +
replacement_months*rho*revenue. Actions already rejected by the baseline
gate are left unchanged, preserving exact blind rho=0 semantics.

Synthetic diagnostic only: no real-world evidence, no training, no external
authority.
"""
import argparse
import copy
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.constructor import scan_whale_churn
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes
from env.trajectories import scripted_founder

PROTOCOL = "awi-dec-v20-whale-hedging-probe"
ARMS = ("blind", "null_fixed", "oracle_rho", "detected_rho")
CELLS = {"control_w0": 0.0, "whale_w02": 0.2, "whale_w04": 0.4}
REPLACEMENT_MONTHS = 6.0
NULL_RHO = 0.10
SPEND_ACTIONS = (1, 2, 6)      # BUILD/BUY/SPEND: cash * p0
HIRE = 3                     # estimated cost team*p0*salary*6 in gate


def ci(vals):
    vals = list(vals)
    if not vals:
        return [None, None, None, None]
    mean = sum(vals) / len(vals)
    if len(vals) < 2:
        return [mean, 0.0, mean, mean]
    var = sum((x - mean) ** 2 for x in vals) / (len(vals) - 1)
    half = 1.96 * (var ** 0.5) / (len(vals) ** 0.5)
    return [mean, half, mean - half, mean + half]


class HedgeArm:
    """Stateful cross-episode policy wrapper.

    The detector is intentionally fed one record per completed episode, not
    one record per transition. That avoids triangular duplication of each
    episode's feature history; consequently it is a stricter input contract
    than the transition-list probe input used in awi-mech-v12.
    """

    def __init__(self, kind, warm_eps):
        assert kind in ARMS
        self.kind = kind
        self.warm_eps = warm_eps
        self.episode_records = []
        self.ep_feats = []
        self.prop = None
        self.scan_history = []
        self.true_rho = 0.0
        self.scan_used = {"decided": "not_applicable", "w_hat": 0.0,
                          "n_spikes": 0}

    def start_episode(self, env, true_whale_fraction):
        self.ep_feats = []
        self.scan_used = ({"decided": self.prop.decided,
                           "w_hat": self.prop.err,
                           "n_spikes": self.prop.n}
                          if self.prop else
                          {"decided": "warming" if self.kind == "detected_rho"
                           else "not_applicable", "w_hat": 0.0, "n_spikes": 0})
        if self.kind == "oracle_rho":
            self.true_rho = (true_whale_fraction
                             / max(1, len(env.segments)))

    def observe_features(self, env):
        if self.kind == "detected_rho":
            self.ep_feats.append(env.obs_features()[0].tolist())

    def finish_episode(self):
        if self.kind != "detected_rho":
            return
        self.episode_records.append({"feat_seq": list(self.ep_feats)})
        if len(self.episode_records) >= self.warm_eps:
            self.prop = scan_whale_churn(self.episode_records)
        self.scan_history.append({
            "episode": len(self.episode_records),
            "decided": self.prop.decided if self.prop else "warming",
            "w_hat": self.prop.err if self.prop else 0.0,
            "n_spikes": self.prop.n if self.prop else 0,
        })

    def rho(self):
        if self.kind == "blind":
            return 0.0
        if self.kind == "null_fixed":
            return NULL_RHO
        if self.kind == "oracle_rho":
            return self.true_rho
        if self.prop is None or self.prop.decided == "reject":
            return 0.0
        if self.prop.decided == "defer":
            return 0.5 * self.prop.err
        return self.prop.err

    def act(self, env, policy_rng):
        a, p = scripted_founder(env.state, policy_rng)
        p = (list(p) + [0.0] * 4)[:4]
        if self.kind == "blind":
            return a, p, {"rho": 0.0, "reserve": 0.0, "throttled": False}

        rho = self.rho()
        s = env.state
        baseline_reserve = env.cfg.runway_floor_months * s.burn
        hedge_reserve = (baseline_reserve
                         + REPLACEMENT_MONTHS * rho * s.revenue)
        cash = max(0.0, s.cash)
        baseline_max = max(0.0, cash - baseline_reserve)
        hedge_max = max(0.0, cash - hedge_reserve)
        old = p[0]
        throttled = False

        if a in SPEND_ACTIONS:
            desired = cash * old
            # desired > baseline_max is left untouched: the environment's
            # existing hard gate will force WAIT exactly as it does for blind.
            if desired <= baseline_max + 1e-12 and desired > hedge_max + 1e-12:
                p[0] = hedge_max / max(cash, 1e-12)
                throttled = True
        elif a == HIRE:
            denom = max(1e-12, s.team * env.cfg.salary_per_head * 6.0)
            desired = denom * old
            if desired <= baseline_max + 1e-12 and desired > hedge_max + 1e-12:
                p[0] = hedge_max / denom
                throttled = True
        p[0] = min(1.0, max(0.0, p[0]))
        return a, p, {"rho": rho, "reserve": hedge_reserve,
                      "throttled": throttled and p[0] < old - 1e-12}


def run_arm(kind, whale_fraction, seed, episodes, horizon, warm_eps):
    axis_rng = random.Random(seed + 770000)
    axes_list = [sample_axes(axis_rng) for _ in range(episodes)]
    arm = HedgeArm(kind, warm_eps)
    rows = []
    for ep, axes in enumerate(axes_list):
        cfg = EconomyConfig(horizon_months=horizon,
                            whale_fraction_override=whale_fraction,
                            seed=seed * 100003 + ep)
        env = EconomyEnv(cfg)
        env.reset(axes=copy.deepcopy(axes))
        policy_rng = random.Random(seed * 991 + ep)
        arm.start_episode(env, whale_fraction)
        total = 0.0
        death = None
        whale_events = 0
        throttled = 0
        gated = 0
        rho_sum = 0.0
        steps = 0
        for _ in range(horizon):
            arm.observe_features(env)
            a, p, meta = arm.act(env, policy_rng)
            rho_sum += meta["rho"]
            throttled += int(meta["throttled"])
            _, reward, done, info = env.step(a, p)
            total += reward
            steps += 1
            gated += int(bool(info.get("gated", False)))
            if getattr(env, "_whale_loss", False):
                whale_events += 1
            if done:
                death = info.get("death")
                break
        arm.finish_episode()
        scan = arm.scan_history[-1] if arm.scan_history else {
            "decided": "not_applicable", "w_hat": 0.0, "n_spikes": 0}
        rows.append({
            "episode": ep,
            "reward": total,
            "death": death or "survived",
            "cash_death": bool(env.state.cash <= 0),
            "whale_churn_death": death == "whale_churn",
            "whale_events": whale_events,
            "months": steps,
            "final_cash": env.state.cash,
            "throttle_rate": throttled / max(1, steps),
            "gated_rate": gated / max(1, steps),
            "mean_rho": rho_sum / max(1, steps),
            "scan_decided": scan["decided"],
            "scan_w_hat": scan["w_hat"],
            "scan_n_spikes": scan["n_spikes"],
            "scan_used_decided": arm.scan_used["decided"],
            "scan_used_w_hat": arm.scan_used["w_hat"],
            "scan_used_n_spikes": arm.scan_used["n_spikes"],
        })
    return rows


def summarize_rows(rows):
    n = max(1, len(rows))
    return {
        "episodes": len(rows),
        "reward_mean": sum(r["reward"] for r in rows) / n,
        "whale_churn_death_rate": sum(r["whale_churn_death"] for r in rows) / n,
        "cash_death_rate": sum(r["cash_death"] for r in rows) / n,
        "whale_events_per_episode": sum(r["whale_events"] for r in rows) / n,
        "months_mean": sum(r["months"] for r in rows) / n,
        "throttle_rate_mean": sum(r["throttle_rate"] for r in rows) / n,
        "gated_rate_mean": sum(r["gated_rate"] for r in rows) / n,
        "mean_rho": sum(r["mean_rho"] for r in rows) / n,
    }


def compare(results, cell, x, y, metric, seeds):
    per_seed = {}
    vals = []
    for seed in seeds:
        xr = results[cell][x]["seeds"][str(seed)]["rows"]
        yr = results[cell][y]["seeds"][str(seed)]["rows"]
        ds = [a[metric] - b[metric] for a, b in zip(xr, yr)]
        mean = sum(ds) / len(ds)
        vals.append(mean)
        per_seed[str(seed)] = mean
    return {"seed_mean_deltas": per_seed, "ci95": ci(vals)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[8101, 8202, 8303, 8404, 8505, 8606])
    ap.add_argument("--episodes", type=int, default=32)
    ap.add_argument("--warm-eps", type=int, default=4)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--out", default="data/awi_dec_v20_whale_hedging.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [8101]
        args.episodes = 6

    t0 = time.time()
    results = {}
    for cell, whale_fraction in CELLS.items():
        results[cell] = {}
        for kind in ARMS:
            seed_rows = {}
            for seed in args.seeds:
                rows = run_arm(kind, whale_fraction, seed, args.episodes,
                               args.horizon, args.warm_eps)
                seed_rows[str(seed)] = {"summary": summarize_rows(rows),
                                        "rows": rows}
                print(f"[{cell} {kind} s{seed}] "
                      f"rew={seed_rows[str(seed)]['summary']['reward_mean']:+.3f} "
                      f"whaledeath={seed_rows[str(seed)]['summary']['whale_churn_death_rate']:.3f} "
                      f"events={seed_rows[str(seed)]['summary']['whale_events_per_episode']:.3f}",
                  flush=True)
            all_rows = [r for sd in seed_rows.values() for r in sd["rows"]]
            results[cell][kind] = {"seeds": seed_rows,
                                   "summary": summarize_rows(all_rows)}

    comparisons = {}
    for cell in CELLS:
        comparisons[cell] = {}
        for x, y in (("oracle_rho", "blind"),
                     ("oracle_rho", "null_fixed"),
                     ("detected_rho", "null_fixed"),
                     ("null_fixed", "blind"),
                     ("detected_rho", "blind")):
            key = f"{x}-minus-{y}"
            comparisons[cell][key] = {
                metric: compare(results, cell, x, y, metric, args.seeds)
                for metric in ("reward", "whale_churn_death", "whale_events")
            }

    # Event sufficiency and approximate pairing diagnostics. Whale events are
    # hidden diagnostics only; they are never policy inputs.
    blind_events = results["whale_w04"]["blind"]["summary"]["whale_events_per_episode"]
    mismatch = {}
    for kind in ("null_fixed", "oracle_rho", "detected_rho"):
        diffs = []
        for seed in args.seeds:
            ar = results["whale_w04"][kind]["seeds"][str(seed)]["rows"]
            br = results["whale_w04"]["blind"]["seeds"][str(seed)]["rows"]
            diffs.extend(abs(a["whale_events"] - b["whale_events"])
                         for a, b in zip(ar, br))
        mismatch[kind] = sum(diffs) / max(1, len(diffs))
    event_valid = (blind_events >= 0.20
                   and max(mismatch.values(), default=0.0) <= 0.10)

    # Control diagnostics: exact oracle cleanliness and false promotion rate.
    ctrl_oracle = comparisons["control_w0"]["oracle_rho-minus-blind"]["reward"]["ci95"]
    control_drift = abs(ctrl_oracle[0])
    det_rows = [r for sd in results["control_w0"]["detected_rho"]["seeds"].values()
                for r in sd["rows"]]
    postwarm = [r for r in det_rows if r["episode"] >= args.warm_eps]
    control_promote_rate = (sum(r["scan_decided"] == "promote" for r in postwarm)
                            / max(1, len(postwarm)))
    detector_control_valid = control_promote_rate <= 0.10

    ob = comparisons["whale_w04"]["oracle_rho-minus-blind"]
    on = comparisons["whale_w04"]["oracle_rho-minus-null_fixed"]
    dn = comparisons["whale_w04"]["detected_rho-minus-null_fixed"]
    ob_reward = ob["reward"]["ci95"]
    on_reward = on["reward"]["ci95"]
    death_ob = ob["whale_churn_death"]["ci95"][0]
    death_on = on["whale_churn_death"]["ci95"][0]
    death_dn = dn["whale_churn_death"]["ci95"][0]

    if not event_valid or control_drift > 0.01 or not detector_control_valid:
        base_verdict = "CONTROL_OR_EXPOSURE_INVALID"
    elif ob_reward[3] <= 0:
        base_verdict = "NO_EX_ANTE_HEDGE_VALUE"
    elif ob_reward[2] > 0 and on_reward[3] <= 0:
        base_verdict = "NULL_SUFFICES"
    elif (ob_reward[2] > 0 and on_reward[2] > 0
          and death_ob <= 0 and death_on <= 0.01):
        base_verdict = "EX_ANTE_HEDGE_VALUE_SUPPORTED"
    else:
        base_verdict = "INCONCLUSIVE"

    detected_supported = (base_verdict == "EX_ANTE_HEDGE_VALUE_SUPPORTED"
                          and dn["reward"]["ci95"][0] > 0
                          and death_dn <= 0.01)
    verdict = (base_verdict + "+DETECTED_HEDGE_VALUE_SUPPORTED"
               if detected_supported else base_verdict)

    report = {
        "protocol": PROTOCOL,
        "args": vars(args),
        "constants": {"replacement_months": REPLACEMENT_MONTHS,
                      "null_rho": NULL_RHO,
                      "cells": CELLS,
                      "arms": ARMS},
        "results": results,
        "comparisons": comparisons,
        "diagnostics": {
            "blind_whale_w04_events_per_episode": blind_events,
            "mean_abs_event_count_mismatch_vs_blind": mismatch,
            "event_valid": event_valid,
            "control_oracle_reward_ci95": ctrl_oracle,
            "control_drift_abs_mean": control_drift,
            "control_detected_promote_rate_postwarm": control_promote_rate,
            "detector_control_valid": detector_control_valid,
            "detected_control_note": "scan input is one record per completed episode, not transition-duplicated input",
        },
        "verdict": {
            "verdict": verdict,
            "base_verdict": base_verdict,
            "detected_supported": detected_supported,
            "oracle_blind_reward_ci95_w04": ob_reward,
            "oracle_null_reward_ci95_w04": on_reward,
            "detected_null_reward_ci95_w04": dn["reward"]["ci95"],
            "oracle_blind_whale_death_delta_w04": death_ob,
            "oracle_null_whale_death_delta_w04": death_on,
            "detected_null_whale_death_delta_w04": death_dn,
            "runtime_s": round(time.time() - t0, 3),
        },
        "boundary": "synthetic methodological evidence only; no real economic intelligence or production qualification",
    }
    if args.smoke:
        report["verdict"]["verdict"] = "SMOKE_PLUMBING_ONLY"
        report["verdict"]["base_verdict"] = "SMOKE_PLUMBING_ONLY"
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"verdict={report['verdict']['verdict']} runtime={time.time()-t0:.1f}s")
    print(f"saved {args.out}")


if __name__ == "__main__":
    main()
