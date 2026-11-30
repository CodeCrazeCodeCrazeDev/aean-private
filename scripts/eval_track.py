"""Local model evaluation track — CLI.

The one place a checkpoint goes to be judged. Sequence of use:

  PYTHONPATH=. python scripts/eval_track.py freeze
      # pin the baseline: sha256 every registered checkpoint, fit +
      # serialize the ridge transition, record git rev/dirty. Do this
      # BEFORE touching the model — the bar must not move mid-experiment.

  PYTHONPATH=. python scripts/eval_track.py verify
      # re-hash; any change in a frozen file is a loud failure, not a
      # silent baseline drift.

  PYTHONPATH=. python scripts/eval_track.py run --arm ranker_defer_frozen
      # evaluate frozen suite arms on the track's held-out eval seeds:
      # evidence probes + paired decision cells + forecast rows +
      # failure ledger + defer-lag audit + promotion check.

  PYTHONPATH=. python scripts/eval_track.py candidate \
      --ckpt data/my_ranker.pt --kind gru --policy puct
      # evaluate a NEW frozen checkpoint against the frozen baseline.

  PYTHONPATH=. python scripts/eval_track.py candidate --train --kind gru
      # canonical-style: train one fresh ranker per TRAIN_SEED on track
      # train seeds, evaluate each, pool deltas across (train,eval) cells.

  PYTHONPATH=. python scripts/eval_track.py report --run <run_id>

Everything is written under data/eval_track/: baselines.json (the
frozen registry), runs/<id>.json (full detail, never deleted),
runs.jsonl (index), promotions.jsonl (recommendations only — not
deployment authority).
"""
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import torch

torch.set_num_threads(1)

from aean.ranker import make_ranker
from eval import track as T


def _smoke(args):
    args.episodes_per_table = 2
    args.eval_seeds = "900001,901001"
    args.tables = "in_distribution,shifted_citizens"
    args.no_forecast = True
    if getattr(args, "train", False):
        args.train_seeds = "5101"
        args.epochs = 1
    return args


def cmd_freeze(args):
    reg = T.freeze_registry(fit_episodes=args.fit_episodes)
    n_ck = sum(1 for e in reg["checkpoints"].values() if e.get("exists"))
    missing = [n for n, e in reg["checkpoints"].items()
               if not e.get("exists")]
    print(f"froze {n_ck} checkpoints + ridge "
          f"({reg['ridge']['fit_pairs']} pairs, "
          f"seed {reg['ridge']['fit_seed']}) -> {T.REGISTRY_PATH}")
    if missing:
        print(f"WARNING missing at freeze time: {missing}")
    print(f"git: {reg['git']['rev']} dirty={reg['git']['dirty']}")


def cmd_verify(args):
    v = T.verify_registry()
    if v:
        print("REGISTRY VIOLATIONS — the frozen baseline moved:")
        for x in v:
            print(f"  {x}")
        sys.exit(1)
    print("registry intact: every pinned hash matches")


def _arm_specs_from_args(args):
    names = args.arm or ["ranker_defer_frozen"]
    specs = {}
    for n in names:
        if n not in T.FROZEN_SUITE:
            raise SystemExit(f"unknown frozen arm {n!r}; "
                             f"have: {sorted(T.FROZEN_SUITE)}")
        specs[n] = T.FROZEN_SUITE[n]
    return specs


def cmd_run(args):
    specs = _arm_specs_from_args(args)
    run = T.evaluate_arms(
        specs, eval_seeds=[int(s) for s in args.eval_seeds.split(",")],
        episodes_per_table=args.episodes_per_table,
        horizon=args.horizon, sims=args.sims, depth=args.depth,
        tables={t: T.TABLES[t] for t in args.tables.split(",")},
        forecast=not args.no_forecast)
    print("\n==== TRACK RESULT ====")
    _print_deltas(run)
    print(run["verdict"]["text"])
    print(f"run preserved at data/eval_track/runs/{run['run_id']}.json")


def cmd_candidate(args):
    if args.train:
        # canonical-style: a fresh network per track train seed, pooled
        specs, pooled_map = {}, {args.name: {}}
        for s in args.train_seeds.split(","):
            s = int(s)
            print(f"[train seed {s}] collecting + training "
                  f"{args.kind} ranker ...", flush=True)
            tt = time.time()
            pairs = T.collect_pairs_mixed(
                T.TRAIN_EPISODES_PER_CFG * 3, seed=s,
                horizon=args.horizon, explore_frac=0.5)
            torch.manual_seed(s)
            rk = make_ranker(args.kind)
            from training.ranker_pretrain import pretrain_ranker
            pretrain_ranker(rk, pairs, epochs=args.epochs)
            rk.eval()
            if args.save_ckpts:
                os.makedirs("data", exist_ok=True)
                torch.save({"ranker_state": rk.state_dict(),
                            "kind": args.kind, "train_seed": s,
                            "protocol": T.PROTOCOL_ID},
                           f"data/track_{args.name}_s{s}.pt")
            arm_name = f"{args.name}_s{s}"
            specs[arm_name] = {"kind": "ranker_defer"
                               if args.policy == "defer" else "ranker",
                               "ranker": rk,
                               "meta": {"train_seed": s}}
            if args.policy == "puct":
                specs[arm_name]["kind"] = "ranker"
            pooled_map[args.name][s] = arm_name
            print(f"  trained in {time.time() - tt:.0f}s", flush=True)
        run = T.evaluate_arms(
            specs, train_seeds=[int(x) for x in
                                args.train_seeds.split(",")],
            eval_seeds=[int(x) for x in args.eval_seeds.split(",")],
            episodes_per_table=args.episodes_per_table,
            horizon=args.horizon, sims=args.sims, depth=args.depth,
            tables={t: T.TABLES[t] for t in args.tables.split(",")},
            forecast=not args.no_forecast, pooled=pooled_map)
    else:
        if not args.ckpt:
            raise SystemExit("candidate needs --ckpt or --train")
        kind = ("voi" if args.policy == "voi"
                else "ranker_defer" if args.policy == "defer"
                else "puct_ranker")
        specs = {args.name: {"kind": kind, "ckpt": args.ckpt,
                             "transition": args.transition}}
        run = T.evaluate_arms(
            specs, eval_seeds=[int(s) for s in
                               args.eval_seeds.split(",")],
            episodes_per_table=args.episodes_per_table,
            horizon=args.horizon, sims=args.sims, depth=args.depth,
            tables={t: T.TABLES[t] for t in args.tables.split(",")},
            forecast=not args.no_forecast,
            # an AEANModel candidate gets its Q2 measured too; ranker
            # ckpts are skipped inside (no state head)
            forecast_neural=args.ckpt if not args.train else None)
    print("\n==== TRACK RESULT ====")
    _print_deltas(run)
    for name, dg in run.get("defer", {}).items():
        print(f"  defer[{name}]: lag_med={dg['defer_lag_median']} "
              f"never={dg['defer_never_frac']} "
              f"false/ep={dg['false_fire_per_ep']} "
              f"early={dg['early_enough']}")
    print(run["verdict"]["text"])
    print(f"run preserved at data/eval_track/runs/{run['run_id']}.json")


def _print_deltas(run):
    for arm, per_t in run["deltas"].items():
        for t, d in per_t.items():
            flag = ("WIN" if d.get("significant_win")
                    else "LOSS" if d.get("significant_loss") else "   ")
            ci = (f"{d['ci95'][0]:+.2f}..{d['ci95'][1]:+.2f}"
                  if d["ci95"] else "n/a")
            pw = " UNDERPOWERED" if d.get("underpowered") else ""
            print(f"  {arm:24s} {t:18s} surv {d['survival_mean']:.2f} "
                  f"delta {d['delta_mean']:+.2f} CI {ci} "
                  f"p_holm {d.get('p_holm', float('nan')):.3f} "
                  f"{flag}{pw}")
    for pname, p in run.get("pooled", {}).items():
        for t, d in p["deltas"].items():
            flag = ("WIN" if d.get("significant_win")
                    else "LOSS" if d.get("significant_loss") else "   ")
            ci = (f"{d['ci95'][0]:+.2f}..{d['ci95'][1]:+.2f}"
                  if d["ci95"] else "n/a")
            print(f"  POOLED {pname:17s} {t:18s} "
                  f"delta {d['delta_mean']:+.2f} CI {ci} "
                  f"p_holm {d.get('p_holm', float('nan')):.3f} {flag}")


def cmd_report(args):
    if not re.match(r"^[A-Za-z0-9_.-]+$", args.run or ""):
        sys.exit(f"invalid run id: {args.run!r}")
    path = os.path.join(T.RUNS_DIR, f"{args.run}.json")
    with open(path) as f:
        run = json.load(f)
    _print_deltas(run)
    print("\nevidence (means across eval seeds):")
    for arm, per_t in run.get("evidence", {}).items():
        for t, s in per_t.items():
            m = s["mean"]
            print(f"  {arm:24s} {t:18s} unsup_rate "
                  f"{m['unsupported_rate']:.3f} flagged "
                  f"{m['flagged_eps']} review_min_est "
                  f"{m['review_minutes_est']:.0f}")
    print(run["verdict"]["text"])


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=
                                 argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--eval-seeds",
                        default=",".join(map(str, T.EVAL_SEEDS)))
    common.add_argument("--episodes-per-table", type=int,
                        default=T.EPISODES_PER_TABLE)
    common.add_argument("--horizon", type=int, default=T.HORIZON)
    common.add_argument("--sims", type=int, default=T.SIMS)
    common.add_argument("--depth", type=int, default=T.DEPTH)
    common.add_argument("--tables", default=",".join(T.TABLES))
    common.add_argument("--no-forecast", action="store_true")
    common.add_argument("--smoke", action="store_true",
                        help="2 episodes, 2 tables, 1-2 eval seeds — "
                             "a plumbing probe, NOT a result")

    p = sub.add_parser("freeze")
    p.add_argument("--fit-episodes", type=int,
                   default=T.TRAIN_EPISODES_PER_CFG * 3)
    p = sub.add_parser("verify")
    p = sub.add_parser("run", parents=[common])
    p.add_argument("--arm", action="append",
                   help="frozen suite arm (repeatable); "
                        f"one of {sorted(T.FROZEN_SUITE)}")
    p = sub.add_parser("candidate", parents=[common])
    p.add_argument("--name", default="candidate")
    p.add_argument("--ckpt")
    p.add_argument("--kind", default="gru", choices=["gru", "mlp", "cont"])
    p.add_argument("--policy", default="puct",
                   choices=["puct", "defer", "voi"])
    p.add_argument("--transition", default="persist",
                   choices=["persist", "ridge"])
    p.add_argument("--train", action="store_true",
                   help="train one fresh ranker per --train-seeds "
                        "instead of loading --ckpt")
    p.add_argument("--train-seeds",
                   default=",".join(map(str, T.TRAIN_SEEDS)))
    p.add_argument("--epochs", type=int, default=T.TRAIN_EPOCHS)
    p.add_argument("--save-ckpts", action="store_true")
    p = sub.add_parser("report")
    p.add_argument("--run", required=True)

    args = ap.parse_args()
    if getattr(args, "smoke", False):
        _smoke(args)
    {"freeze": cmd_freeze, "verify": cmd_verify, "run": cmd_run,
     "candidate": cmd_candidate, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    main()
