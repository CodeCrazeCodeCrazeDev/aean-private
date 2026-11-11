"""Train stage 0 on an explicit operator-reviewed local corpus.

    PYTHONPATH=. python scripts/train_lm_baseline.py --corpus-review PATH
    PYTHONPATH=. python scripts/train_lm_baseline.py --steps 400 \
        --ckpt-dir data/lm_baseline

Produces data/lm_baseline/stage0.pt whose meta carries the ByteBPE
vocabulary -- evaluate it with:

    PYTHONPATH=. python scripts/local_model_battery.py \
        --ckpt data/lm_baseline/stage0.pt --no-vision

Honesty note: this is a ~2.2M-param model trained for a few hundred
steps on a handful of documents. It exists so the EVAL MACHINERY can be
exercised with a correctly-loaded artifact; no quality claim is made
about the text it generates. That question belongs to the battery
report, not to this script.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))


def build_corpus(repo_root, out_path, review_manifest=None):
    """Explicit export helper; never collect the evaluation battery's docs."""
    from training.corpus_gate import load_reviewed_corpus
    path=os.path.join(repo_root,review_manifest) if review_manifest else None
    texts,_=load_reviewed_corpus(path,purpose='language')
    lines=[line.strip() for text in texts for line in text.splitlines() if line.strip()]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return len(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt-dir", default="data/lm_baseline")
    ap.add_argument("--steps", type=int, default=300)
    ap.add_argument("--corpus", help="optional single admitted file; otherwise use the reviewed file list")
    ap.add_argument('--corpus-review', required=True, help='operator-reviewed corpus manifest; never inferred from folder location')
    ap.add_argument('--vocab-size',type=int,default=None,
                    help='override cfg.vocab_size; 1024 allows stage0 to train a 400-token BPE vocabulary')
    args = ap.parse_args()

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    corpus = os.path.join(repo_root, args.corpus) if args.corpus else None
    manifest=os.path.join(repo_root,args.corpus_review)

    from aean import kimi_k3_compact
    from training.pipeline import run_stage
    cfg=kimi_k3_compact('tiny')
    if args.vocab_size is not None:
        import dataclasses
        cfg=dataclasses.replace(cfg,vocab_size=args.vocab_size)
    r = run_stage(0, ckpt_dir=os.path.join(repo_root, args.ckpt_dir),
                  cfg=cfg, corpus_path=corpus,
                  corpus_manifest=manifest, steps=args.steps)
    print(f"stage {r.stage} [{r.name}]: {r.metrics}")
    print(f"checkpoint: {r.checkpoint}")


if __name__ == "__main__":
    main()
