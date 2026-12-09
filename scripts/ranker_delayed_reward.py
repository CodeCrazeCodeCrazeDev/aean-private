"""Delayed-return reward objective for the action ranker.

Protocol `ranker-delayed-reward-v1` (frozen 2026-12-09 before any
result): action-mix-audit-v1 and grid-cut-mix-v1 established that the
PRICE spam is objective-level 1-step myopia -- hikes score positive
under the 1-step reward label while their demand/share harm compounds
over months. Both the reward target AND the cf ordering delta are
1-step under cf_depth=1. This experiment changes the label, not the
architecture: identical data collection at cf_depth=6 (the price-audit
harm horizon) with absolute discounted branch returns recorded, then
two arms trained on the SAME collected data:

  gru_1step    -- standard pipeline: reward head on 1-step rewards,
                  rank loss on 1-step deltas (cf_depth=1-equivalent
                  semantics from the same depth-6 collection is NOT
                  possible; this arm uses the SAME depth-6 cf deltas
                  but 1-step reward targets -- isolating the reward
                  head's horizon)
  gru_delayed  -- reward head trained on the absolute discounted
                  6-month branch return

Endpoints:
  * head-level: held-out sign-acc on depth-6 cf ordering pairs +
    delayed-reward MSE, fresh eval seed
  * decision-level: instrumented action-mix cells (eval.track.run_cell)
    on the 4 canonical tables, eval seeds 990001-992001 paired to
    action-mix-audit-v1 -- realized PRICE share + paired shifted_tom
    survival delta vs rules

Predeclared reading (diagnostic, not a promotion gate):
  * MYOPIA_FIX_SUPPORTED: gru_delayed's realized PRICE share is >=0.20
    absolute below gru_1step's on every table where the 1-step arm's
    share >=0.5, AND gru_delayed's shifted_tom paired survival delta
    vs rules >= +0.15.
  * head-level support requires delayed arm's sign-acc >= 1-step arm's
    on >=2/3 seeds (same-data comparison).

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_delayed_reward.py --smoke
  PYTHONPATH=. python scripts/ranker_delayed_reward.py
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import torch
import torch.nn.functional as F

import canonical_verdict as cv
import ranker_ordering as ro
from aean.planner import persist_step, puct_plan
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig, EconomyEnv, BINS_PER_FIELD, with_action
from env.generation import sample_axes
from env.trace import action_grid
from env.trajectories import scripted_founder
from training.wm_pretrain import _cf_rollout
from eval.baselines import draw_axes, rules_policy
import eval.track as track

torch.set_num_threads(1)

PROTOCOL_ID = "ranker-delayed-reward-v1"
TRAIN_SEEDS = [94101, 95202, 96303]      # fresh, never used
EVAL_SEED = 980001                        # fresh ordering eval seed
DECISION_EVAL_SEEDS = [990001, 991001, 992001]   # paired to audit
CF_DEPTH = 6
EPISODES_PER_CFG = 8
EVAL_EPISODES_PER_CFG = 4
DECISION_EPISODES = 4
HORIZON = 24
EPOCHS = 3
N_ALT = 2
RANK_WEIGHT = 0.6

CONFIGS = [
    EconomyConfig(),
    EconomyConfig(tom_competitors=2),
    EconomyConfig(citizen_population=64),
]


def collect_delayed(seed: int, n_episodes: int, horizon: int,
                    cfg: EconomyConfig, explore: float = 0.5,
                    cf_depth: int = CF_DEPTH) -> dict:
    """Token-format collection identical in shape to
    rao.collect_cf_pairs_dual but also records ABSOLUTE discounted
    cf_depth-month branch returns for reward-head training:
      pairs:   (obs, a, p, r1, done, nxt)        -- 1-step, as before
      cf:      (obs, a1,p1,r1, a2,p2,r2, delta)  -- depth-6 delta
      delayed: (obs, a, p, ret)                  -- depth-6 absolute
    """
    rng = random.Random(seed)
    base = EconomyConfig(**{**vars(cfg), "horizon_months": horizon})
    env = EconomyEnv(EconomyConfig(**{**vars(base), "seed": seed}))
    pairs, cf, delayed = [], [], []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        for _ in range(horizon):
            obs = env.obs_tokens()
            snap = env.snapshot()
            trlen = len(env.trace)
            if rng.random() < explore:
                a1 = rng.randint(0, 9)
                p1 = [rng.random() * 0.8] * 4
            else:
                a1, p1 = scripted_founder(env.state, rng)
            grid = [c for c in action_grid(env)
                    if not (c[0] == a1
                            and abs(c[1][0] - p1[0]) < 0.05)]
            alts = rng.sample(grid, min(N_ALT, len(grid)))
            ret1, r1, _ = _cf_rollout(env, snap, a1, p1, cf_depth,
                                    rules_policy)
            delayed.append((obs, a1, p1, ret1))
            for a2, p2 in alts:
                ret2, r2, _ = _cf_rollout(env, snap, a2, p2, cf_depth,
                                        rules_policy)
                cf.append((obs, a1, p1, r1, a2, p2, r2, ret2 - ret1))
                delayed.append((obs, a2, p2, ret2))
            env.restore(snap)
            del env.trace[trlen:]
            _, r1b, done, _ = env.step(a1, list(p1))
            pairs.append((obs, a1, p1, r1b, done, env.obs_tokens()))
            if done:
                break
    return {"pairs": pairs, "cf": cf, "delayed": delayed}


def collect_all(seeds_episodes: int, seed: int, horizon: int) -> dict:
    out = {"pairs": [], "cf": [], "delayed": []}
    for i, c in enumerate(CONFIGS):
        d = collect_delayed(seeds_episodes, seed + i * 1000, horizon, c)
        for k in out:
            out[k] += d[k]
    return out


def pretrain_delayed(ranker, pairs, cf, delayed, epochs: int,
                     delayed_reward: bool, rank_weight: float) -> dict:
    """Same losses as pretrain_ranker_pairwise except the reward head
    (and its uncertainty shadow) can be trained on absolute delayed
    branch returns instead of 1-step rewards."""
    ranker.train()
    opt = torch.optim.AdamW(ranker.parameters(), lr=1e-3)
    rng = random.Random(0)
    hist = {k: [] for k in ("value", "reward", "policy", "unc", "rank")}
    for _ in range(epochs):
        rng.shuffle(pairs)
        rng.shuffle(cf)
        rng.shuffle(delayed)
        totals = dict.fromkeys(hist, 0.0)
        cnt = 0
        batch = 64
        for i in range(0, len(pairs), batch):
            chunk = pairs[i:i + batch]
            B = len(chunk)
            cnt += B
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in chunk])
            nxt = torch.cat([c[5] for c in chunk])
            rew = torch.tensor([c[3] for c in chunk],
                               dtype=torch.float32)
            done = torch.tensor([c[4] for c in chunk],
                                dtype=torch.float32)
            acts = torch.tensor([c[1] for c in chunk], dtype=torch.long)

            out = ranker(inp)
            with torch.no_grad():
                v_next = ranker(nxt)["value"]
            v_tgt = rew + 0.95 * v_next * (1.0 - done)
            l_val = F.mse_loss(out["value"], v_tgt)
            l_pol = F.cross_entropy(out["action_logits"], acts)

            if delayed_reward and delayed:
                di = (i * len(delayed) // max(len(pairs), 1)) % len(delayed)
                dchunk = delayed[di:di + B]
                dinp = torch.cat([with_action(c[0], c[1], c[2])
                                  for c in dchunk])
                dret = torch.tensor([c[3] for c in dchunk],
                                    dtype=torch.float32)
                dpred = ranker(dinp)["reward_pred"]
                l_rew = F.mse_loss(dpred, dret)
                with torch.no_grad():
                    unc_tgt = (dpred - dret).abs()
                l_unc = F.mse_loss(ranker(dinp)["uncertainty"], unc_tgt)
            else:
                l_rew = F.mse_loss(out["reward_pred"], rew)
                with torch.no_grad():
                    unc_tgt = (out["reward_pred"] - rew).abs()
                l_unc = F.mse_loss(out["uncertainty"], unc_tgt)

            loss = l_val + l_rew + l_pol + l_unc
            l_rank = torch.tensor(0.0)
            if cf:
                ci = (i * len(cf) // max(len(pairs), 1)) % len(cf)
                cchunk = cf[ci:ci + B]
                i1 = torch.cat([with_action(c[0], c[1], c[2])
                                for c in cchunk])
                i2 = torch.cat([with_action(c[0], c[4], c[5])
                                for c in cchunk])
                sgn = torch.tensor(
                    [1.0 if c[7] > 1e-4 else -1.0 if c[7] < -1e-4 else 0.0
                     for c in cchunk], dtype=torch.float32)
                d_pred = (ranker(i2)["reward_pred"]
                          - ranker(i1)["reward_pred"])
                mask = sgn != 0
                if mask.any():
                    l_rank = (F.softplus(-d_pred * sgn) * mask
                              ).sum() / mask.sum()
                    loss = loss + rank_weight * l_rank
            opt.zero_grad()
            loss.backward()
            opt.step()
            for k, v in (("value", l_val), ("reward", l_rew),
                         ("policy", l_pol), ("unc", l_unc),
                         ("rank", l_rank)):
                totals[k] += (v.item() if torch.is_tensor(v) else v) * B
        for k in hist:
            hist[k].append(totals[k] / max(cnt, 1))
    return hist


def defer_policy(ranker, persist, n_sims, depth):
    """ranker_defer semantics: observable citizen gate -> rules."""
    step = partial(persist_step, transition=persist)
    def pick(env):
        obs = env.obs_tokens()
        if (obs[0, 16:19] % BINS_PER_FIELD != 0).any().item():
            return rules_policy(env)
        pr = puct_plan(ranker, obs, action_grid(env), n_sims=n_sims,
                       depth=depth, step_fn=step)
        return pr.action_idx, list(pr.params)
    return pick


def run_cells(policy, tables, eval_seeds, episodes, horizon):
    cells = {}
    for tname, cfg in tables.items():
        for e in eval_seeds:
            axes = draw_axes(episodes, e)
            cells.setdefault(tname, {})[str(e)] = track.run_cell(
                policy, axes, cfg, horizon, seed_base=e)
    return cells


def price_share(cell: dict) -> float:
    total = sum(len(ep["steps"]) for ep in cell["episodes"])
    price = sum(1 for ep in cell["episodes"] for s in ep["steps"]
                if s["executed"] == 0)
    return price / max(total, 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default=",".join(map(str, TRAIN_SEEDS)))
    ap.add_argument("--eval-seed", type=int, default=EVAL_SEED)
    ap.add_argument("--episodes-per-cfg", type=int,
                    default=EPISODES_PER_CFG)
    ap.add_argument("--out", default="data/ranker_delayed_reward.json")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    seeds = [int(s) for s in args.seeds.split(",") if s]
    episodes = args.episodes_per_cfg
    eval_episodes = EVAL_EPISODES_PER_CFG
    decision_episodes = DECISION_EPISODES
    epochs = EPOCHS
    if args.smoke:
        seeds = seeds[:1]
        episodes = eval_episodes = decision_episodes = 1
        epochs = 1
        if args.out == "data/ranker_delayed_reward.json":
            args.out = "data/ranker_delayed_reward_smoke.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-09",
        "train_seeds": seeds, "eval_seed": args.eval_seed,
        "decision_eval_seeds": DECISION_EVAL_SEEDS,
        "cf_depth": CF_DEPTH,
        "episodes_per_cfg": episodes,
        "eval_episodes_per_cfg": eval_episodes,
        "decision_episodes_per_table": decision_episodes,
        "horizon": HORIZON, "epochs": epochs, "n_alt": N_ALT,
        "rank_weight": RANK_WEIGHT,
        "arms": ["gru_1step (same data, 1-step reward labels)",
                 "gru_delayed (same data, delayed reward labels)"],
        "decision_arms": "defer-policy (citizen gate) on frozen grid",
        "myopia_fix_rule": "delayed arm PRICE share <= 1-step share "
                           "-0.20 on every table where 1-step share "
                           ">=0.5 AND delayed shifted_tom paired delta "
                           "vs rules >= +0.15",
        "head_level_rule": "delayed sign-acc >= 1-step sign-acc on "
                           ">=2/3 seeds",
        "scope": "diagnostic objective-level mechanism test on "
                 "simulated episodes; not a promotion gate",
    }
    print(json.dumps({"protocol": protocol}, indent=1), flush=True)

    out_path = Path(args.out)
    partial = out_path.with_suffix(out_path.suffix + ".partial")
    records = []
    if args.resume and partial.exists():
        records = json.loads(partial.read_text()).get("records", [])
    done = {r["seed"] for r in records}

    print("[eval] collecting held-out depth-6 pairs ...", flush=True)
    eval_data = collect_all(eval_episodes, args.eval_seed, HORIZON)
    print(f"  heldout cf pairs: {len(eval_data['cf'])}", flush=True)

    tables = {t: EconomyConfig(horizon_months=cv.HORIZON, **cv.TABLES[t])
              for t in cv.TABLES}
    persist = PersistTransition()

    print("[rules] decision cells ...", flush=True)
    rules_cells = run_cells(rules_policy, tables, DECISION_EVAL_SEEDS,
                            decision_episodes, cv.HORIZON)
    print("[rules] done", flush=True)

    for seed in seeds:
        if seed in done:
            continue
        print(f"[s{seed}] collecting depth-6 train data ...", flush=True)
        train = collect_all(episodes, seed, HORIZON)
        print(f"  pairs {len(train['pairs'])}, cf {len(train['cf'])}, "
              f"delayed {len(train['delayed'])}", flush=True)

        rec = {"seed": seed, "arms": {}}
        for aid, delayed_reward in (("gru_1step", False),
                                    ("gru_delayed", True)):
            torch.manual_seed(seed)
            rk = make_ranker("gru", emb=64, hidden=128)
            t = time.time()
            hist = pretrain_delayed(rk, train["pairs"], train["cf"],
                                    train["delayed"], epochs,
                                    delayed_reward, RANK_WEIGHT)
            train_seconds = time.time() - t

            order = ro.ordering_metrics(rk, eval_data["cf"])
            arm = {"train_seconds": train_seconds,
                   "heldout_sign_acc": order["sign_acc"],
                   "heldout_pearson": order["pearson"],
                   "heldout_ordering_n": order["n"]}

            cells = run_cells(defer_policy(rk, persist, cv.SIMS,
                                           cv.DEPTH),
                              tables, DECISION_EVAL_SEEDS,
                              decision_episodes, cv.HORIZON)
            arm["decision"] = {
                t: {"price_share_mean": sum(
                        price_share(cells[t][str(e)])
                        for e in DECISION_EVAL_SEEDS)
                    / len(DECISION_EVAL_SEEDS),
                    "survival_mean": sum(
                        cells[t][str(e)]["survival"]
                        for e in DECISION_EVAL_SEEDS)
                    / len(DECISION_EVAL_SEEDS)}
                for t in tables}
            arm["shifted_tom_delta_vs_rules"] = sum(
                cells["shifted_tom"][str(e)]["survival"]
                - rules_cells["shifted_tom"][str(e)]["survival"]
                for e in DECISION_EVAL_SEEDS) / len(DECISION_EVAL_SEEDS)
            rec["arms"][aid] = arm
            print(f"    {aid}: sign_acc {order['sign_acc']:.3f}, "
                  f"PRICE {arm['decision']['shifted_tom']['price_share_mean']:.2f} tom, "
                  f"tom delta {arm['shifted_tom_delta_vs_rules']:+.3f}, "
                  f"{train_seconds:.0f}s", flush=True)

        records.append(rec)
        tmp = partial.with_suffix(".tmp")
        tmp.write_text(json.dumps({"protocol": protocol,
                                   "records": records}, indent=1))
        tmp.replace(partial)

    # ---- verdict ----
    head_ok = sum(
        1 for r in records
        if r["arms"]["gru_delayed"]["heldout_sign_acc"]
        >= r["arms"]["gru_1step"]["heldout_sign_acc"]) >= 2
    mix_ok = True
    edge_ds = []
    for t in tables:
        s1 = [r["arms"]["gru_1step"]["decision"][t]["price_share_mean"]
              for r in records]
        sd = [r["arms"]["gru_delayed"]["decision"][t]["price_share_mean"]
              for r in records]
        if sum(s1) / len(s1) >= 0.5 and not all(
                d <= o - 0.20 for d, o in zip(sd, s1)):
            mix_ok = False
    for r in records:
        edge_ds.append(r["arms"]["gru_delayed"]
                       ["shifted_tom_delta_vs_rules"])
    edge_ok = sum(edge_ds) / len(edge_ds) >= 0.15
    verdict = ("MYOPIA_FIX_SUPPORTED"
               if (mix_ok and edge_ok)
               else "MYOPIA_FIX_NOT_SUPPORTED")

    payload = {"protocol": protocol, "records": records,
               "head_level_delayed_ge_1step": head_ok,
               "mix_ok": mix_ok,
               "shifted_tom_deltas_delayed": edge_ds,
               "verdict": verdict,
               "honest_note": "Same-data arm comparison isolating the "
                              "reward-head horizon plus decision-level "
                              "instrumented action-mix cells. Diagnostic; "
                              "grants no promotion, deployment, or "
                              "external-action authority.",
               "final": True}
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=1))
    tmp.replace(out_path)
    partial.unlink(missing_ok=True)

    print("\n==== RANKER DELAYED REWARD ====")
    for r in records:
        for aid in r["arms"]:
            a = r["arms"][aid]
            print(f"  s{r['seed']} {aid:11s} sign {a['heldout_sign_acc']:.3f} "
                  f"tom PRICE {a['decision']['shifted_tom']['price_share_mean']:.2f} "
                  f"delta {a['shifted_tom_delta_vs_rules']:+.3f}")
    print(verdict)
    print(f"[saved] {out_path}")


if __name__ == "__main__":
    main()
