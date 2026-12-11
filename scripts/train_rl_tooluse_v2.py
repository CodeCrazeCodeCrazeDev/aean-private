"""rl-tooluse-v2 runner: corrected multi-domain RL with sandboxed tools.

    PYTHONPATH=. python scripts/train_rl_tooluse_v2.py [--smoke]

Predeclared in training/rl_tooluse_v2.py — constants frozen before training.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

import torch
torch.set_num_threads(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", default="data/lm_baseline/stage0.pt")
    ap.add_argument("--out-ckpt", default="data/lm_rl_tooluse_v2.pt")
    ap.add_argument("--report", default="data/rl_tooluse_v2.json")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    import random
    from training import rl_tooluse as rl1
    from training import rl_tooluse_v2 as rl
    from training.evidence_sft import train_sft
    from training.pipeline import (load_any_checkpoint, save_ckpt,
                                   tokenizer_from_meta)

    if args.smoke:
        rl.N_ITERATIONS = 1
        rl.TASKS_PER_DOMAIN_PER_ITER = 2
        rl.K_SAMPLES = 2
        rl.COLDSTART_PAIRS_PER_DOMAIN = 2
        rl.COLDSTART_EPOCHS = 1
        rl.ADEQUACY_N = 2
        n_eval = 2
    else:
        n_eval = 24

    t0 = time.time()
    log = lambda s: print(s, flush=True)

    model, meta = load_any_checkpoint(os.path.join(repo_root, args.init))
    tok = tokenizer_from_meta(meta)
    if tok is None:
        raise SystemExit("init checkpoint carries no bundled tokenizer")

    sandbox_base = os.path.join(repo_root, "data", "rl_sandbox")
    READ_POOL = [p.format(i) for p in
                 ("brief-{}.txt", "note-{}.md", "ledger-{}.txt",
                  "summary-{}.txt") for i in range(10, 100)]

    def make_sandbox(name):
        sb = rl1.ToolSandbox(os.path.join(sandbox_base, name))
        sb.seed_files(READ_POOL)
        return sb

    rng = random.Random(rl.SEED)

    # --- phase A: cold-start SFT over the RL-task phrasing family (fix D1) —
    pairs = rl.coldstart_pairs(rng)
    log(f"cold start: {len(pairs)} pairs over RL-task phrasing family, "
        f"{rl.COLDSTART_EPOCHS} epochs")
    cold = train_sft(model, tok, pairs, epochs=rl.COLDSTART_EPOCHS,
                     lr=rl.COLDSTART_LR)

    # --- phase B: adequacy gate on the RL distribution (fix D3) ---
    sb_eval = make_sandbox("v2-eval")
    adequacy_rate, adequacy_rows = rl.adequacy_check(
        model, tok, sb_eval, rng)
    log(f"adequacy gate: {adequacy_rate:.3f} (floor {rl.ADEQUACY_GATE})")
    for row in adequacy_rows[:3]:
        log(f"  sample expr={row['expr']!r} reward={row['reward']} "
            f"raw={row['raw'][:80]!r}")

    pre_rows = rl.eval_success_v2(model, tok, rng, n_eval, sb_eval)
    log(f"pre-RL success: {pre_rows}")
    gen_pre = rl.generalization_probe(model, tok, sb_eval, rng)

    iterations, post_rows, gen_post = [], None, None
    if adequacy_rate >= rl.ADEQUACY_GATE:
        # --- phase C: RFT iterations with restraint-excluded winners (D2) —
        sb_train = make_sandbox("v2-train")
        for it in range(rl.N_ITERATIONS):
            stats, res, nw = rl.rft_iteration_v2(
                model, tok, train_sft, rng, it, sb_train, log=log)
            iterations.append(stats)
        post_rows = rl.eval_success_v2(model, tok, rng, n_eval, sb_eval)
        gen_post = rl.generalization_probe(model, tok, sb_eval, rng)
        log(f"post-RL success: {post_rows}")
    else:
        log("adequacy gate unmet — no RL run (COLDSTART-INSUFFICIENT)")

    vd = rl.verdict_v2(pre_rows, post_rows or pre_rows, adequacy_rate)
    log(f"verdict: {vd}")

    save_ckpt(model, model.cfg, os.path.join(repo_root, args.out_ckpt),
              meta={"stage": "rl-tooluse-v2", "init": args.init,
                    "verdict": vd}, tokenizer=tok)
    report = {
        "protocol_id": "rl-tooluse-v2",
        "frozen": True,
        "basis": "simulated sandbox tool-use tasks; measures narrow-domain "
                 "format+copy competence at 2M scale, not general capability",
        "init_ckpt": args.init,
        "coldstart": {"pairs": len(pairs), "epochs": rl.COLDSTART_EPOCHS,
                      "phrasing_family": "rl-task-templates"},
        "adequacy": {"rate": round(adequacy_rate, 3),
                     "floor": rl.ADEQUACY_GATE,
                     "rows": adequacy_rows},
        "pre_rows": pre_rows,
        "iterations": iterations,
        "post_rows": post_rows,
        "generalization": {"pre": gen_pre, "post": gen_post,
                           "note": "held-out paraphrases; never part of "
                                   "the primary verdict"},
        "verdict": vd,
        "evidence": {"d1_fix": "cold-start phrasing family aligned to RL "
                               "task templates",
                     "d2_fix": "restraint winners never trained on",
                     "d3_fix": "adequacy gate on RL distribution before RL"},
        "wall_seconds": round(time.time() - t0, 1),
    }
    with open(os.path.join(repo_root, args.report), "w",
              encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    log(f"wrote {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
