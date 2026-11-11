"""Temporal-consistency gate probe -- the check the channel gate cannot
give. The channel pair (token path / typed-state path) derives from ONE
obs, so corrupting it corrupts both views; the temporal pair (obs_t,
action) -> obs_{t+1} does not: corrupt the next state and only one side
of the pair moves.

Score: cosine(predictor(h(s_t,a)), h(s_{t+1})) -- how plausible the
observed next state is under the learned view mapping. A wm-head
likelihood baseline (mean logprob of the realized bins) is scored in
parallel as the honest control: if it detects as well or better, the
JEPA machinery isn't earning its keep.

    PYTHONPATH=. python scripts/temporal_gate_probe.py \
        --episodes 24 --epochs 3 --out data/temporal_gate.json
"""
import argparse
import json
import random

import numpy as np
import torch
import torch.nn.functional as Fn

from aean import AEANModel, aean_tiny
from aean.ensemble import wm_predict_ensemble
from env.economy import (BINS_PER_FIELD, EconomyConfig, N_STATE_FIELDS,
                         with_action)
from training.wm_pretrain import (collect_pairs, collect_pairs_mixed,
                                  pretrain_wm)

CONFIGS = {"aggregate": EconomyConfig(),
           "tom": EconomyConfig(tom_competitors=2),
           "citizens": EconomyConfig(citizen_population=64)}
F, B = N_STATE_FIELDS, BINS_PER_FIELD
_OFFS = torch.arange(F) * B


def scores(model, predictor, pairs, next_fn=None, batch=64):
    """cosine(pred(h(s_t,a)), h(s_{t+1})) per transition."""
    out = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            nxt = torch.cat([next_fn(c[5]) if next_fn else c[5]
                             for c in ch])                    # (B,F)
            inp = torch.cat([with_action(c[0], c[1], c[2])
                             for c in ch])
            h_prev = model.backbone(inp)[:, -1]
            h_next = model.backbone(nxt)[:, -1]
            out.append(Fn.cosine_similarity(
                predictor(h_prev), h_next, dim=-1).numpy())
    return np.concatenate(out)


def nll_scores(model, pairs, next_fn=None):
    """Mean per-field logprob of the realized next bins under the wm
    ensemble head -- the plausibility score that already exists."""
    out = []
    for c in pairs:
        obs = next_fn(c[5]) if next_fn else c[5]
        r = wm_predict_ensemble(model, c[0], c[1], c[2])
        bins = (obs[0] - _OFFS).clamp(0, B - 1)
        logp = r["probs"].clamp_min(1e-9).log()
        out.append(logp.gather(1, bins.unsqueeze(1)
                               .long()).mean().item())
    return np.array(out)


def make_corruptor(kind, seed=0):
    rng = random.Random(seed)

    def fn(obs):
        o = obs.clone()
        if kind == "bin_flip":
            f_ = rng.randrange(F)
            o[0, f_] = f_ * B + rng.randrange(B)
        elif kind == "field_zero":
            o[0, rng.randrange(F)] = rng.randrange(F) * B
        elif kind == "scramble3":
            for f_ in rng.sample(range(F), 3):
                o[0, f_] = f_ * B + rng.randrange(B)
        elif kind == "extreme":
            for f_ in range(F):
                o[0, f_] = f_ * B + (B - 1)
        return o
    return fn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=24)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--test-episodes", type=int, default=4)
    ap.add_argument("--jepa-weight", type=float, default=0.5)
    ap.add_argument("--sigreg-weight", type=float, default=0.05)
    ap.add_argument("--quantile", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/temporal_gate.json")
    args = ap.parse_args()

    train = collect_pairs_mixed(args.episodes, seed=args.seed,
                                horizon=args.horizon)
    torch.manual_seed(args.seed)
    model = AEANModel(aean_tiny())
    hist = pretrain_wm(model, train, epochs=args.epochs,
                       jepa_weight=args.jepa_weight,
                       jepa_mode="temporal",
                       sigreg_weight=args.sigreg_weight)
    model.eval()
    pred = hist["jepa_predictor"]
    print(f"trained: {len(train)} pairs, "
          f"jepa loss {hist['jepa_loss_history']}")

    conditions = ["clean", "bin_flip", "field_zero", "scramble3",
                  "extreme"]
    report = {"episodes": args.episodes, "epochs": args.epochs,
              "jepa_weight": args.jepa_weight,
              "quantile": args.quantile, "basis": "simulated",
              "ground_truth": False, "configs": {}}
    for name, cfg in CONFIGS.items():
        te = collect_pairs(args.test_episodes, seed=9000,
                           horizon=args.horizon, cfg=cfg)
        res = {}
        allraw = {}
        for method, fn in (("jepa_cos", lambda t, f: scores(
                model, pred, t, next_fn=f)),
                           ("wm_nll", lambda t, f: nll_scores(
                               model, t, next_fn=f))):
            raw = {}
            for cond in conditions:
                corr = make_corruptor(cond, seed=7) \
                    if cond != "clean" else None
                raw[cond] = fn(te, corr)
            allraw[method] = raw
            # higher = more plausible; flag = below clean quantile
            thr = round(float(np.quantile(raw["clean"],
                                          args.quantile)), 4)
            m = {"threshold": thr}
            for cond, s in raw.items():
                m[cond] = {"mean": round(float(s.mean()), 4),
                           "flag": (s < thr),
                           "flag_rate":
                               round(float((s < thr).mean()), 4)}
            res[method] = m
        # OR-union detector: flag if EITHER method flags -- the
        # defense-in-depth reading of two complementary signals
        union = {}
        for cond in conditions:
            fl = np.logical_or(
                res["jepa_cos"][cond]["flag"],
                res["wm_nll"][cond]["flag"])
            union[cond] = {"flag_rate": round(float(fl.mean()), 4)}
        res["or_union"] = union
        for method in res:
            for cond in res[method].values():
                if isinstance(cond, dict):
                    cond.pop("flag", None)
        report["configs"][name] = res
        print(f"=== {name} ({len(te)} pairs) ===")
        for method in ("jepa_cos", "wm_nll"):
            r = res[method]
            print(f"  [{method} thr={r['threshold']:.3f}] " + "  ".join(
                f"{c}:{r[c]['mean']:.3f}/{r[c]['flag_rate']:.2f}"
                for c in conditions))
        print(f"  [or_union] " + "  ".join(
            f"{c}:{union[c]['flag_rate']:.2f}" for c in conditions))

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
