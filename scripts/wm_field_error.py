"""Where does the world model actually fail under citizen demand?

Loads the bakeoff checkpoint, collects HELD-OUT episodes per env config,
and reports per-field next-state prediction error (top-1 bin miss rate).
If the citizens gap lives in specific fields (customers/revenue/churn),
that localizes the fix to observability or data -- not depth.

    PYTHONPATH=. python scripts/wm_field_error.py --ckpt data/bakeoff_ckpt.pt
"""

import argparse
import random

import torch
import torch.nn.functional as F

from aean import AEANModel, aean_tiny
from env.economy import EconomyConfig, N_STATE_FIELDS, BINS_PER_FIELD
from env.economy import with_action
from training.wm_pretrain import collect_pairs

FIELDS = ["cash", "quality", "team", "team_q", "reput", "tech_debt",
          "revenue", "burn", "churn", "month", "price", "equity",
          "customers", "regime", "comp_px", "share",
          "sub_frac", "sub_sat", "at_risk"]

CONFIGS = {
    "aggregate": EconomyConfig(),
    "tom": EconomyConfig(tom_competitors=2),
    "citizens": EconomyConfig(citizen_population=64),
    "both": EconomyConfig(tom_competitors=2, citizen_population=64),
}


def field_errors(model, pairs, device="cpu"):
    field_ids = (torch.arange(N_STATE_FIELDS, device=device)
                 * BINS_PER_FIELD).unsqueeze(0)
    miss = torch.zeros(N_STATE_FIELDS)
    n = 0
    with torch.no_grad():
        for i in range(0, len(pairs), 64):
            chunk = pairs[i:i + 64]
            inp = torch.cat([with_action(c[0], c[1], c[2])
                             for c in chunk]).to(device)
            tgt = torch.cat([c[5] for c in chunk]).to(device)
            out = model(inp)
            pred = out["wm_logits"].argmax(-1)
            miss += (pred != (tgt - field_ids)).float().sum(0).cpu()
            n += len(chunk)
    return (miss / n).tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="data/bakeoff_ckpt.pt")
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--seed", type=int, default=9000,
                    help="held-out collection seed (train used 0/1)")
    args = ap.parse_args()

    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    ckpt = torch.load(args.ckpt, weights_only=False)
    model.load_state_dict(ckpt["state"])
    model.eval()

    print(f"checkpoint: {args.ckpt}  held-out seed {args.seed}, "
          f"{args.episodes} episodes per config\n")
    print(f"{'field':<10}" + "".join(f"{k:>10}" for k in CONFIGS) +
          f"{'citizens-agg':>14}")
    per_cfg = {}
    for name, cfg in CONFIGS.items():
        pairs = collect_pairs(n_episodes=args.episodes,
                              seed=args.seed, horizon=args.horizon,
                              cfg=cfg)
        per_cfg[name] = field_errors(model, pairs)
        print(f"  {name}: {len(pairs)} transitions, "
              f"mean miss {sum(per_cfg[name])/N_STATE_FIELDS:.3f}",
              flush=True)

    print()
    for f, name in enumerate(FIELDS):
        row = "".join(f"{per_cfg[k][f]:>10.3f}" for k in CONFIGS)
        delta = per_cfg["citizens"][f] - per_cfg["aggregate"][f]
        flag = "  <<<" if delta > 0.05 else ""
        print(f"{name:<10}{row}{delta:>14.3f}{flag}")


if __name__ == "__main__":
    main()
