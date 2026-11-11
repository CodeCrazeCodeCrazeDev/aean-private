"""Decision audit CLI [MEASURED target] -- where does the ranker lose?

Runs eval/decision_audit.py's paired divergence attribution on a saved
or freshly trained ranker, plus the head-sensitivity and uncertainty
checks the roadmap's "diagnose before scaling" list calls for.

Protocol constants mirror canonical_verdict.py (sims=16, depth=2,
persist transition, horizon 24, the same four tables) so the diagnosis
applies to the SAME arm the verdict was measured on.

Arms / ablations:
  --kind gru|mlp|cont   input-format ablation: cont consumes
                        obs_features floats (the never-evaluated
                        RankerCont control); same heads, same pairs
  --window k            history ablation: last-k frames flattened
  --ckpt PATH           audit a saved canonical checkpoint; without it
                        a fresh ranker is trained inside the protocol

Output: data/decision_audit_<tag>.json + printed report. Counterfactual
deltas are SIMULATED paired estimates -- a diagnosis, not a gate.

Usage (from repo root):
  PYTHONPATH=. python scripts/decision_audit.py \
      --ckpt data/canonical_ranker_gru_s4101.pt
  PYTHONPATH=. python scripts/decision_audit.py --kind cont
  PYTHONPATH=. python scripts/decision_audit.py --smoke   # plumbing probe
"""
import argparse
import json
import os
import statistics
import sys
import time
from collections import deque
from functools import partial

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import torch

from aean.ranker import make_ranker
from aean.planner import persist_step
from belief import PersistTransition
from env.economy import EconomyEnv, EconomyConfig
from eval.baselines import draw_axes, run_episode, rules_policy
from eval.decision_audit import (ObsSeq, audit_episode, aggregate,
                                 sensitivity_profile, FIELD_NAMES,
                                 step_record_dict)
from training.wm_pretrain import collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker

torch.set_num_threads(1)

TABLES = {
    "in_distribution": {},
    "shifted_tom": {"tom_competitors": 2},
    "shifted_citizens": {"citizen_population": 64},
    "shifted_both": {"tom_competitors": 2, "citizen_population": 64},
}


def windowize(pairs, k: int):
    """ranker_v3's re-windowing, copied (scripts/ is not a package):
    flat pairs -> k-frame obs sequences, left-padded at episode start."""
    out, hist = [], deque(maxlen=k)
    for obs_t, a, p, r, done, obs_t1 in pairs:
        hist.append(obs_t[0])
        seq = list(hist)
        while len(seq) < k:
            seq.insert(0, seq[0])
        hist1 = deque(hist, maxlen=k)
        hist1.append(obs_t1[0])
        seq1 = list(hist1)
        while len(seq1) < k:
            seq1.insert(0, seq1[0])
        out.append((torch.cat(seq).unsqueeze(0), a, p, r, done,
                    torch.cat(seq1).unsqueeze(0)))
        if done:
            hist.clear()
    return out


def train_ranker(kind, seed, episodes_per_cfg, epochs, horizon, window):
    obs_fn = ((lambda e: e.obs_features()) if kind == "cont" else None)
    pairs = collect_pairs_mixed(
        n_episodes=episodes_per_cfg * 3, seed=seed, horizon=horizon,
        explore_frac=0.5, obs_fn=obs_fn)
    if window > 1:
        pairs = windowize(pairs, window)
    torch.manual_seed(seed)
    rk = make_ranker("cont" if kind == "cont" else kind)
    pretrain_ranker(rk, pairs, epochs=epochs)
    rk.eval()
    return rk, len(pairs)


def load_ckpt(path):
    ck = torch.load(path, map_location="cpu", weights_only=True)
    rk = make_ranker(ck.get("kind", "gru"))
    rk.load_state_dict(ck["ranker_state"])
    rk.eval()
    return rk, ck


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="gru",
                    choices=["gru", "mlp", "cont"])
    ap.add_argument("--ckpt", default=None)
    ap.add_argument("--train-seed", type=int, default=4101)
    ap.add_argument("--train-episodes-per-cfg", type=int, default=10)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--eval-seeds", default="710001,711001")
    ap.add_argument("--episodes", type=int, default=4)
    ap.add_argument("--tables", default=",".join(TABLES))
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--sims", type=int, default=16)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--cf-depth", type=int, default=12)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--window", type=int, default=1)
    ap.add_argument("--sens-frac", type=float, default=0.25,
                    help="fraction of steps to run the 19-field "
                         "sensitivity probe on")
    ap.add_argument("--dump-steps", default=None,
                    help="JSONL sidecar: one line per decision with "
                         "actions, params, unc, paired delta -- for "
                         "naming harm cells precisely")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--smoke", action="store_true",
                    help="1 eval seed, 2 episodes, 2 tables -- plumbing "
                         "probe, NOT a measurement")
    args = ap.parse_args()

    if args.smoke:
        args.eval_seeds = "710001"
        args.episodes = 2
        args.tables = "in_distribution,shifted_citizens"
        args.train_episodes_per_cfg = 2
        args.epochs = 1
        args.reps = 1

    kind = args.kind
    n_pairs = 0
    if args.ckpt:
        rk, ck = load_ckpt(args.ckpt)
        kind = ck.get("kind", kind)
        src = f"ckpt:{args.ckpt}"
    else:
        t0 = time.time()
        rk, n_pairs = train_ranker(kind, args.train_seed,
                                   args.train_episodes_per_cfg,
                                   args.epochs, args.horizon,
                                   args.window)
        print(f"[train] kind={kind} pairs={n_pairs} "
              f"in {time.time()-t0:.0f}s", flush=True)
        src = f"trained:{kind}/s{args.train_seed}"

    eval_seeds = [int(s) for s in args.eval_seeds.split(",")]
    table_names = [t for t in TABLES if t in args.tables.split(",")]
    tables = {t: EconomyConfig(horizon_months=args.horizon, **TABLES[t])
              for t in table_names}
    persist = PersistTransition()
    step = partial(persist_step, transition=persist)
    obsseq = ObsSeq(kind=kind, window=args.window)
    tag = args.tag or f"{kind}" + (f"_w{args.window}"
                                   if args.window > 1 else "")
    out_path = args.out or f"data/decision_audit_{tag}.json"

    protocol = {"id": "decision-audit-v1", "kind": kind, "src": src,
                "eval_seeds": eval_seeds,
                "episodes_per_table": args.episodes,
                "horizon": args.horizon, "sims": args.sims,
                "depth": args.depth, "cf_depth": args.cf_depth,
                "reps": args.reps, "window": args.window,
                "follow_on": "rules", "transition": "persist",
                "smoke": args.smoke,
                "note": "counterfactual deltas are SIMULATED paired "
                        "estimates under rules follow-on -- diagnosis, "
                        "not a promotion gate"}
    print(json.dumps({"protocol": protocol}, indent=1))

    result = {"protocol": protocol, "tables": {}}
    if args.dump_steps:
        os.makedirs(os.path.dirname(args.dump_steps) or ".",
                    exist_ok=True)
    step_f = open(args.dump_steps, "a") if args.dump_steps else None
    t0 = time.time()
    for tname, cfg in tables.items():
        episodes, sens_v, sens_r = [], [], []
        for e in eval_seeds:
            axes = draw_axes(args.episodes, e)
            for i, ax in enumerate(axes):
                env = EconomyEnv(
                    EconomyConfig(**{**vars(cfg), "seed": e + i}))
                ep = audit_episode(env, ax, rk, obsseq, step,
                                   n_sims=args.sims, depth=args.depth,
                                   horizon=args.horizon,
                                   cf_depth=args.cf_depth,
                                   reps=args.reps,
                                   rng_key_base=e * 1_000_033 + i * 977)
                ep["seed"] = e + i
                # paired rules run on the identical world (context:
                # did rules survive what killed the ranker?)
                env_r = EconomyEnv(
                    EconomyConfig(**{**vars(cfg), "seed": e + i}))
                o = run_episode(env_r, ax, rules_policy, args.horizon)
                ep["rules_died"], ep["rules_ret"] = o.died, o.total_reward
                episodes.append(ep)
                if step_f is not None:
                    for st in ep["steps"]:
                        step_f.write(json.dumps(
                            {"table": tname, "ep_seed": e + i,
                             "died": ep["died"], "death": ep["death"],
                             "rules_died": ep["rules_died"],
                             **step_record_dict(st)}) + "\n")
                    step_f.flush()
                # sensitivity probe on a subsample of decisions
                n_sens = max(1, int(len(ep["steps"]) * args.sens_frac))
                for st in ep["steps"][::max(1, len(ep["steps"])
                                              // n_sens)]:
                    sp = sensitivity_profile(rk, st.seq, st.a_rk,
                                             st.p_rk)
                    sens_v.append(sp["value"])
                    sens_r.append(sp["reward"])
                agg_part = aggregate(episodes)
                print(f"  [{tname}] e{e + i}: died={ep['died']} "
                      f"({ep['death']}) div={agg_part['n_divergent']} "
                      f"harm={agg_part['n_harmful']} "
                      f"regret={agg_part['total_regret']:+.3f}",
                      flush=True)
        agg = aggregate(episodes)
        if sens_v:
            agg["field_sensitivity"] = {
                "fields": FIELD_NAMES,
                "value": [statistics.mean(c) for c in zip(*sens_v)],
                "reward": [statistics.mean(c) for c in zip(*sens_r)],
                "n_states": len(sens_v)}
        result["tables"][tname] = agg
        print(f"[{tname}] done: {agg['n_decisions']} decisions, "
              f"{agg['n_divergent']} divergent, "
              f"{agg['n_harmful']} harmful, "
              f"regret {agg['total_regret']:+.3f}", flush=True)

    if step_f is not None:
        step_f.close()
    result["wall_seconds"] = time.time() - t0
    os.makedirs("data", exist_ok=True)
    with open(out_path, "w") as f:
        # strip tensors before serialization
        for t in result["tables"].values():
            for ep in t["episodes"]:
                ep.pop("_seq", None)
        json.dump(result, f, indent=1, default=str)
    print(f"\n[saved] {out_path}")

    print("\n==== DECISION AUDIT ====")
    for tname in table_names:
        a = result["tables"][tname]
        print(f"\n[{tname}] {a['n_decisions']} decisions | "
              f"div {a['n_divergent']} ({a['divergence_rate']:.0%}) | "
              f"harmful {a['n_harmful']} "
              f"({a['harm_frac_of_div']:.0%} of div) | "
              f"regret {a['total_regret']:+.3f}")
        for c in a["regret_cells"][:6]:
            print(f"    {c['pair']:16s} runway {c['runway']:9s} "
                  f"n={c['n']:3d} regret={c['regret']:+.3f} "
                  f"died(rk/ru) {c['died_rk']:.2f}/{c['died_ru']:.2f}")
        hf = a["head_fidelity"]
        print(f"    head sign-acc {hf['sign_acc']:.2f} | "
              f"pearson(head,realized) {hf['pearson_head_vs_realized']:+.2f}")
        u = a["uncertainty"]
        print(f"    unc spearman {u['spearman_unc_abserr']:+.2f} | "
              f"mean unc harm {u['mean_unc_harmful']:.2f} vs "
              f"benign {u['mean_unc_benign']:.2f}")
        hb = a["high_burn"]
        print(f"    high-burn divs {hb['n']} mean_delta "
              f"{hb['mean_delta']:+.3f} P(die) "
              f"{hb['frac_dying_in_branch']:.2f}")
        if "field_sensitivity" in a:
            fs = a["field_sensitivity"]
            top = sorted(zip(fs["fields"], fs["value"], fs["reward"]),
                         key=lambda x: -x[1])[:6]
            print("    top |dV| fields: " + "  ".join(
                f"{n}:{v:.3f}" for n, v, _ in top))


if __name__ == "__main__":
    main()
