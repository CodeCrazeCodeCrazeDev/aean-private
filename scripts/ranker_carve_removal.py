"""Model-Carving gate-removal information test on the LoopTF ranker.

Protocol `ranker-carve-removal-v1` (frozen 2026-12-09 before any result):
the AUTONOMOUS_RESEARCH_REGISTRY names donor pressure/removal the one open
question for the experimentally-promising carve mechanism. All prior tests
were iso-step; none asked whether learned gate magnitudes identify
dispensable computation. This screen is the removal-side half of that
claim, stated informationally: if carve_g marks which writes matter,
zeroing the lowest-|gate| writes should hurt held-out ordering less than
zeroing the same number of random writes.

Arm: looptf64_gates only. The comparison is within-model (gate-guided vs
seeded-random write ablation on identical trained weights); GRU has no
carve gates and is not a baseline for this question.

Intervention: after training, carve_g[e, w] is set to zero for the K
lowest-|gate| writes (guided) or K seeded-random writes (random, J draws
averaged). A zeroed gate silences that sublayer write for the whole pass;
the branch still computes (this is an information test, not a FLOP
accounting test — FLOP savings follow only if removal is shown safe).

Predeclared falsifiers:
  * Removal information is supported iff sign_acc(guided) - sign_acc(random)
    >= +0.02 on >=2/3 fresh seeds with mean >= +0.02 (primary K=4 of 12
    writes; K=1 reported secondary).
  * If guided removal itself degrades >=0.05 mean sign accuracy, the gates
    carry no removal information even if they beat random (all writes
    matter) — reported, not a verdict flip.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_carve_removal.py --smoke
  PYTHONPATH=. python scripts/ranker_carve_removal.py --resume
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import torch

import ranker_arch_ordering as rao
import ranker_ordering as ro
from aean.ranker import make_ranker
from training.ranker_pretrain import pretrain_ranker_pairwise

PROTOCOL_ID = "ranker-carve-removal-v1"
TRAIN_SEEDS = [8801, 8902, 9003]
EVAL_SEED = 970001
REMOVE_K = 4          # primary: remove 4 of 12 gate-controlled writes
SECONDARY_K = 1       # secondary: single lowest-|gate| write
RANDOM_DRAWS = 5      # random masks averaged per seed
RANK_WEIGHT = rao.RANK_WEIGHT

PROTOCOL = {
    "id": PROTOCOL_ID,
    "frozen_before_results": "2026-12-09",
    "train_seeds": TRAIN_SEEDS,
    "eval_seed": EVAL_SEED,
    "episodes_per_cfg": 10,
    "eval_episodes_per_cfg": 4,
    "horizon": 24,
    "epochs": 3,
    "n_alt": 2,
    "cf_depth": 1,
    "rank_weight": RANK_WEIGHT,
    "remove_k": REMOVE_K,
    "secondary_k": SECONDARY_K,
    "random_draws": RANDOM_DRAWS,
    "arm": "looptf64_gates (carve_gates=True, 12 gate-controlled writes)",
    "removal_falsifier": "guided-minus-random sign accuracy >= +0.02 on "
                         ">=2/3 seeds, mean >= +0.02",
    "degeneracy_report": "guided removal degrading >=0.05 mean sign "
                         "accuracy means all writes matter (no removable "
                         "information) even if guided beats random",
    "scope": "within-model removal-information screen only; not a FLOP "
             "accounting test and grants no promotion authority",
}


def _eval_both(model, eval_pairs, eval_cf) -> dict:
    order = ro.ordering_metrics(model, eval_cf)
    return {"sign_acc": order["sign_acc"], "pearson": order["pearson"],
            "ordering_n": order["n"],
            "reward_mse": rao.reward_mse(model, eval_pairs)}


def _ablates(model, mask: list, eval_pairs, eval_cf) -> dict:
    """Zero carve_g at mask entries [(e, w)], eval, restore."""
    g = model.substrate.carve_g
    saved = [(e, w, g[e, w].item()) for e, w in mask]
    with torch.no_grad():
        for e, w, _ in saved:
            g[e, w] = 0.0
    out = _eval_both(model, eval_pairs, eval_cf)
    with torch.no_grad():
        for e, w, v in saved:
            g[e, w] = v
    return out


def run_seed(seed: int, train_data, eval_data, epochs: int,
             horizon: int) -> dict:
    torch.manual_seed(seed)
    model = make_ranker("looptf_gates", emb=64, hidden=64)
    pairs, cf = train_data["token"]
    start = time.time()
    hist = pretrain_ranker_pairwise(model, pairs, cf, epochs=epochs,
                                    rank_weight=RANK_WEIGHT)
    train_seconds = time.time() - start

    eval_pairs, eval_cf = eval_data["token"]
    full = _eval_both(model, eval_pairs, eval_cf)

    gates = [(abs(v), e, w) for e in range(6)
             for w, v in enumerate(model.substrate.carve_g[e].tolist())]
    gates.sort()
    gate_values = [round(v, 4) for v, _, _ in gates]
    guided = [(e, w) for _, e, w in gates[:REMOVE_K]]
    guided1 = [(e, w) for _, e, w in gates[:SECONDARY_K]]

    res = {"seed": seed, "train_seconds": train_seconds,
           "train_reward_loss": hist["reward_loss_history"][-1],
           "train_rank_loss": hist["rank_loss_history"][-1],
           "gate_values_sorted": gate_values,
           "full": full,
           "guided_k4": _ablates(model, guided, eval_pairs, eval_cf),
           "guided_k1": _ablates(model, guided1, eval_pairs, eval_cf)}

    rng = random.Random(seed ^ 0xA17E)
    all_writes = [(e, w) for e in range(6) for w in range(2)]
    randoms = []
    for _ in range(RANDOM_DRAWS):
        mask = rng.sample(all_writes, REMOVE_K)
        randoms.append(_ablates(model, mask, eval_pairs, eval_cf))
    res["random_k4_mean"] = {
        "sign_acc": sum(r["sign_acc"] for r in randoms) / len(randoms),
        "reward_mse": sum(r["reward_mse"] for r in randoms) / len(randoms),
    }
    res["random_k4_draws"] = randoms
    res["benefit_k4"] = (res["guided_k4"]["sign_acc"]
                         - res["random_k4_mean"]["sign_acc"])
    res["guided_deg_k4"] = full["sign_acc"] - res["guided_k4"]["sign_acc"]
    return res


def summarize(records: list) -> dict:
    benefits = [r["benefit_k4"] for r in records]
    degs = [r["guided_deg_k4"] for r in records]
    n_ok = sum(1 for b in benefits if b >= 0.02)
    supported = (n_ok >= (2 * len(records) + 2) // 3
                 and sum(benefits) / len(benefits) >= 0.02)
    return {
        "benefits_k4": benefits,
        "mean_benefit_k4": sum(benefits) / len(benefits),
        "seeds_meeting_0p02": n_ok,
        "guided_degradations_k4": degs,
        "mean_guided_degradation_k4": sum(degs) / len(degs),
        "removal_information_supported": supported,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default=",".join(map(str, TRAIN_SEEDS)))
    ap.add_argument("--eval-seed", type=int, default=EVAL_SEED)
    ap.add_argument("--out", default="data/ranker_carve_removal.json")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    seeds = [int(s) for s in args.seeds.split(",") if s]
    episodes = 1 if args.smoke else PROTOCOL["episodes_per_cfg"]
    eval_episodes = 1 if args.smoke else PROTOCOL["eval_episodes_per_cfg"]
    epochs = 1 if args.smoke else PROTOCOL["epochs"]
    if args.smoke:
        seeds = seeds[:1]
        if args.out == "data/ranker_carve_removal.json":
            args.out = "data/ranker_carve_removal_smoke.json"

    print(json.dumps({"protocol": {**PROTOCOL,
                                   "id": PROTOCOL_ID + ("-smoke"
                                                        if args.smoke
                                                        else ""),
                                   "train_seeds": seeds,
                                   "eval_seed": args.eval_seed,
                                   "episodes_per_cfg": episodes,
                                   "eval_episodes_per_cfg": eval_episodes,
                                   "epochs": epochs}}, indent=1))

    out = Path(args.out)
    records = rao.load_records(out) if args.resume else []
    done = {r["seed"] for r in records}

    print("[eval] collecting held-out pairs ...")
    eval_tok, _ = rao.collect_mixed_dual(eval_episodes, args.eval_seed,
                                       PROTOCOL["horizon"],
                                       n_alt=PROTOCOL["n_alt"],
                                       cf_depth=PROTOCOL["cf_depth"])
    eval_data = {"token": eval_tok}
    print(f"  heldout cf pairs: {len(eval_tok[1])}")

    for seed in seeds:
        if seed in done:
            continue
        print(f"[s{seed}] collecting paired train data ...")
        train_tok, _ = rao.collect_mixed_dual(
            episodes, seed, PROTOCOL["horizon"],
            n_alt=PROTOCOL["n_alt"], cf_depth=PROTOCOL["cf_depth"])
        print(f"  pairs {len(train_tok[0])}, cf {len(train_tok[1])}")
        rec = run_seed(seed, {"token": train_tok}, eval_data,
                       epochs, PROTOCOL["horizon"])
        print(f"    full sign_acc {rec['full']['sign_acc']:.3f}; "
              f"guided_k4 {rec['guided_k4']['sign_acc']:.3f}; "
              f"random_k4 {rec['random_k4_mean']['sign_acc']:.3f}; "
              f"benefit {rec['benefit_k4']:+.3f}; "
              f"{rec['train_seconds']:.1f}s")
        records.append(rec)
        rao.atomic_write(out.with_suffix(out.suffix + ".partial"),
                         {"protocol": PROTOCOL, "records": records})

    summ = summarize(records)
    verdict = ("REMOVAL_INFORMATION_SUPPORTED"
               if summ["removal_information_supported"]
               else "REMOVAL_INFORMATION_NOT_SUPPORTED")
    payload = {"protocol": PROTOCOL, "records": records,
               "summary": summ, "verdict": verdict,
               "honest_note": "Within-model removal-information screen. A "
                              "supported result means learned gates carry "
                              "dispensability information; it is not a "
                              "FLOP-savings proof and grants no promotion, "
                              "deployment, or external-action authority.",
               "final": True}
    rao.atomic_write(out, payload)
    print(f"\n==== RANKER CARVE REMOVAL ====")
    for r in records:
        print(f"  s{r['seed']}: benefit {r['benefit_k4']:+.4f}, "
              f"guided_deg {r['guided_deg_k4']:+.4f}, "
              f"gates {r['gate_values_sorted']}")
    print(f"  mean benefit {summ['mean_benefit_k4']:+.4f}, "
          f"seeds>=0.02: {summ['seeds_meeting_0p02']}/{len(records)}")
    print(verdict)
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
