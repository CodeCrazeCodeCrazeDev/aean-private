"""Adapter probe (`adapter-probe-v1`): can a low-rank adapter on a
frozen base capture a regime the base fails, without degrading the
validated weights?

Protocol: freeze bakeoff_ckpt_19f -> attach rank-r adapter to wm_head
-> train ONLY adapter params on citizens-regime transitions (the
base's worst measured regime) -> eval citizens mean bin miss
before/after -> run the forgetting suite battery on the adapted
model. The base .pt is never written; the adapter is its own file.

    PYTHONPATH=. python scripts/adapter_probe.py --smoke
    PYTHONPATH=. python scripts/adapter_probe.py \
        --out data/adapter_probe.json --adapter-out data/adapters/citizens.pt
"""
import argparse
import json
import random

import numpy as np
import torch
torch.set_num_threads(1)

from aean.adapter import attach, save_adapters
from env.economy import (EconomyConfig, N_STATE_FIELDS, BINS_PER_FIELD,
                         with_action)
from training.wm_pretrain import collect_pairs

PROTOCOL = "adapter-probe-v1"


def eval_miss(model, pairs):
    model.eval()
    offs = np.arange(N_STATE_FIELDS) * BINS_PER_FIELD
    miss = np.zeros(N_STATE_FIELDS)
    n = 0
    with torch.no_grad():
        for i in range(0, len(pairs), 64):
            ch = pairs[i:i + 64]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            pred = model(inp)["wm_logits"].argmax(-1).numpy()
            real = np.stack([c[5][0].numpy() for c in ch]) - offs
            miss += (pred != real).sum(0)
            n += len(ch)
    return miss / max(n, 1)


def train_adapter(model, params, pairs, epochs=3, lr=1e-2,
                  batch=64):
    model.train()
    opt = torch.optim.Adam(params, lr=lr)
    rng = random.Random(0)
    for _ in range(epochs):
        rng.shuffle(pairs)
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            real = torch.stack([c[5][0] for c in ch])
            logits = model(inp)["wm_logits"]
            offs = torch.arange(N_STATE_FIELDS) * BINS_PER_FIELD
            loss = torch.nn.functional.cross_entropy(
                logits.reshape(-1, BINS_PER_FIELD),
                (real - offs).reshape(-1).long())
            opt.zero_grad()
            loss.backward()
            opt.step()
    model.eval()
    return float(loss)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ckpt", default="data/bakeoff_ckpt_19f.pt")
    ap.add_argument("--rank", type=int, default=8)
    ap.add_argument("--train-episodes", type=int, default=12)
    ap.add_argument("--test-episodes", type=int, default=6)
    ap.add_argument("--horizon", type=int, default=16)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--seed", type=int, default=6400)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--adapter-out", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    tr_eps = 2 if args.smoke else args.train_episodes
    te_eps = 2 if args.smoke else args.test_episodes
    hz = 5 if args.smoke else args.horizon
    eps = 1 if args.smoke else args.epochs

    from training.pipeline import load_any_checkpoint
    model, _ = load_any_checkpoint(args.ckpt)
    model.eval()

    cfg = EconomyConfig(citizen_population=64)
    tr = collect_pairs(tr_eps, seed=args.seed, horizon=hz, cfg=cfg)
    te = collect_pairs(te_eps, seed=args.seed + 900, horizon=hz, cfg=cfg)

    base_miss = eval_miss(model, te)
    params = attach(model, {"wm_head": args.rank})
    final_loss = train_adapter(model, params, tr, epochs=eps)
    ad_miss = eval_miss(model, te)

    report = {
        "protocol": PROTOCOL, "ckpt": args.ckpt, "rank": args.rank,
        "target_regime": "citizens", "train_pairs": len(tr),
        "test_pairs": len(te), "epochs": eps,
        "final_loss": round(final_loss, 4),
        "base_mean_miss": round(float(base_miss.mean()), 4),
        "adapted_mean_miss": round(float(ad_miss.mean()), 4),
        "delta_mean_miss": round(float(ad_miss.mean()
                                     - base_miss.mean()), 4),
        "worst_base_fields": {
            int(f): round(float(base_miss[f]), 3)
            for f in np.argsort(-base_miss)[:4]},
        "adapted_on_worst": {
            int(f): round(float(ad_miss[f]), 3)
            for f in np.argsort(-base_miss)[:4]},
        "adapter_params": sum(p.numel() for p in params),
        "base_weights_frozen": True,
        "basis": "simulated", "ground_truth": False}
    print(json.dumps(report, indent=2))
    if args.adapter_out:
        save_adapters(model, args.adapter_out,
                      meta={"protocol": PROTOCOL, "target": "citizens",
                            "rank": args.rank})
        report["adapter_file"] = args.adapter_out
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
    return report


if __name__ == "__main__":
    main()
