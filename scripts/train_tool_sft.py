"""Tool-call SFT: does fenced tool-block emission learn at 2.2M scale?

    PYTHONPATH=. python scripts/train_tool_sft.py \
        --init data/lm_bpe/stage0.pt
    PYTHONPATH=. python scripts/train_tool_sft.py --smoke

Synthetic (self-authored) pairs only; eval uses a held-out phrasing
template per tool. Promotion still requires the battery's frozen
TOOL_CASES, not this proxy.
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
    ap.add_argument("--init", default="data/lm_bpe/stage0.pt")
    ap.add_argument("--out-ckpt", default="data/lm_tool_sft_v1.pt")
    ap.add_argument("--report", default="data/tool_sft_report.json")
    ap.add_argument("--corpus", default="data/tool_sft_corpus.jsonl")
    ap.add_argument("--n-per-tool", type=int, default=30)
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--lr", type=float, default=5e-4)
    ap.add_argument("--first-token-weight", type=float, default=1.0)
    ap.add_argument("--key-weight", type=float, default=1.0,
                    help="upweight arg-value positions in the target -- "
                         "the spans that must be copied from the prompt; "
                         "v1-v3 emitted memorized arg constants")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    from training.tool_sft import (build_tool_pairs, eval_tool_pairs,
                                   summarize_tool_rows)
    from training.evidence_sft import train_sft, EOS_ID
    from training.pipeline import (load_any_checkpoint, save_ckpt,
                                   tokenizer_from_meta)

    n_per_tool, epochs = (4, 1) if args.smoke else \
        (args.n_per_tool, args.epochs)
    train_pairs, eval_pairs = build_tool_pairs(
        n_per_tool=n_per_tool, seed=0)
    with open(os.path.join(repo_root, args.corpus), "w",
              encoding="utf-8") as f:
        for kind, pairs in (("train", train_pairs),
                            ("eval", eval_pairs)):
            for p in pairs:
                f.write(json.dumps(
                    {"kind": kind, "basis": "synthetic", **p}) + "\n")
    print(f"corpus: {len(train_pairs)} train, {len(eval_pairs)} "
          f"held-out -> {args.corpus}")

    model, meta = load_any_checkpoint(
        os.path.join(repo_root, args.init))
    tok = tokenizer_from_meta(meta)
    if tok is None:
        raise SystemExit("init checkpoint carries no bundled tokenizer")

    pre = eval_tool_pairs(model, tok, eval_pairs)
    t0 = time.time()
    res = train_sft(model, tok, train_pairs, epochs=epochs,
                    lr=args.lr,
                    first_token_weight=args.first_token_weight,
                    key_weight=args.key_weight)
    post = eval_tool_pairs(model, tok, eval_pairs)
    wall = round(time.time() - t0, 1)

    save_ckpt(model, model.cfg, os.path.join(repo_root, args.out_ckpt),
              meta={"stage": "sft", "init": args.init,
                    "n_train_pairs": len(train_pairs),
                    "metrics": res},
              tokenizer=tok)

    report = {
        "evidence": "measured", "basis": "synthetic",
        "init_ckpt": args.init, "out_ckpt": args.out_ckpt,
        "n_train_pairs": len(train_pairs),
        "n_eval_pairs": len(eval_pairs),
        "train": res, "wall_seconds": wall,
        "contract": {"eos_id": EOS_ID, "decode": "greedy, stop at EOS",
                     "first_token_weight": args.first_token_weight,
                     "key_weight": args.key_weight},
        "pre_sft": summarize_tool_rows(pre),
        "post_sft": summarize_tool_rows(post),
        "note": "held-out phrasing templates; promotion requires the "
                "battery's frozen TOOL_CASES too",
        "post_rows": post,
    }
    with open(os.path.join(repo_root, args.report), "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(json.dumps({"pre": report["pre_sft"],
                      "post": report["post_sft"]}, indent=1))
    print(f"ckpt: {args.out_ckpt} | report: {args.report} ({wall}s)")


if __name__ == "__main__":
    main()
