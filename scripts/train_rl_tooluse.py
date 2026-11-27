"""rl-tooluse-v1 runner: multi-domain RL with sandboxed tool execution.

    PYTHONPATH=. python scripts/train_rl_tooluse.py [--smoke]

Predeclared in training/rl_tooluse.py — constants frozen before training.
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
    ap.add_argument("--out-ckpt", default="data/lm_rl_tooluse_v1.pt")
    ap.add_argument("--report", default="data/rl_tooluse_v1.json")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    import random
    from training import rl_tooluse as rl
    from training.tool_sft import build_tool_pairs
    from training.evidence_sft import train_sft, EOS_ID
    from training.pipeline import (load_any_checkpoint, save_ckpt,
                                   tokenizer_from_meta)

    if args.smoke:
        rl.N_ITERATIONS = 1
        rl.TASKS_PER_DOMAIN_PER_ITER = 2
        rl.K_SAMPLES = 2
        rl.COLDSTART_N_PER_TOOL = 2
        rl.COLDSTART_EPOCHS = 1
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
        sb = rl.ToolSandbox(os.path.join(sandbox_base, name))
        sb.seed_files(READ_POOL)
        return sb

    # --- phase A: cold-start SFT on the fenced contract ---
    train_pairs, _ = build_tool_pairs(
        n_per_tool=rl.COLDSTART_N_PER_TOOL, seed=rl.SEED)
    log(f"cold start: {len(train_pairs)} format pairs, "
        f"{rl.COLDSTART_EPOCHS} epochs")
    cold = train_sft(model, tok, train_pairs, epochs=rl.COLDSTART_EPOCHS,
                     lr=rl.COLDSTART_LR)

    eval_rng_pre = random.Random(999)
    pre_rows = rl.eval_success(model, tok, eval_rng_pre, n_eval,
                               sandbox=make_sandbox("pre"), eos_id=EOS_ID)
    log(f"pre-RL success: {pre_rows}")

    # --- phase B: RL iterations ---
    rng = random.Random(rl.SEED)
    iter_stats = []
    invalid = False
    for it in range(1, rl.N_ITERATIONS + 1):
        stats, res, n_win = rl.rft_iteration(
            model, tok, train_sft, rng, it,
            sandbox=make_sandbox(f"iter{it}"), eos_id=EOS_ID, log=log)
        iter_stats.append(stats)
        if it == 1 and n_win == 0:
            invalid = True
            log("ABORT: zero reward-bearing samples in iteration 1 — "
                "predeclared INVALID (cold start insufficient)")
            break

    eval_rng_post = random.Random(999)   # same eval stream seed -> paired tasks
    post_rows = rl.eval_success(model, tok, eval_rng_post, n_eval,
                                sandbox=make_sandbox("post"), eos_id=EOS_ID)
    log(f"post-RL success: {post_rows}")

    result = rl.verdict(pre_rows, post_rows)
    wall = round(time.time() - t0, 1)
    report = {
        "protocol_id": "rl-tooluse-v1", "evidence": "measured",
        "basis": "synthetic", "init_ckpt": args.init,
        "invalid_coldstart": invalid,
        "frozen": {"k": rl.K_SAMPLES, "temperature": rl.TEMPERATURE,
                   "iterations": rl.N_ITERATIONS,
                   "tasks_per_domain": rl.TASKS_PER_DOMAIN_PER_ITER,
                   "rl_lr": rl.RL_LR,
                   "coldstart_pairs": len(train_pairs)},
        "coldstart": cold, "iterations": iter_stats,
        "pre_rows": pre_rows, "post_rows": post_rows,
        "verdict": result, "wall_seconds": wall,
    }
    if not invalid:
        save_ckpt(model, model.cfg, os.path.join(repo_root, args.out_ckpt),
                  meta={"stage": "rl-tooluse-v1", "init": args.init,
                        "verdict": result}, tokenizer=tok)
    with open(os.path.join(repo_root, args.report), "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(json.dumps(result, indent=1))
    print(f"report: {args.report} ({wall}s)")


if __name__ == "__main__":
    main()
