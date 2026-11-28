"""Evidence-wiring SFT run: does answer-only supervision on synthetic
retrieve->cite/abstain pairs move the measured failure classes?

    PYTHONPATH=. python scripts/train_evidence_sft.py
    PYTHONPATH=. python scripts/train_evidence_sft.py --smoke

Init: data/lm_baseline/stage0.pt (weights + bundled tokenizer).
Output: data/lm_sft_v1.pt + data/evidence_sft_report.json.

Held-out is by doc_id: eval questions only ask about documents the
model never saw during SFT. Synthetic docs are labeled basis='synthetic'
everywhere -- they teach a generation contract, not facts about the
world. Promotion still requires the battery's held-out QA cases.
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
    ap.add_argument("--out-ckpt", default="data/lm_sft_v1.pt")
    ap.add_argument("--corpus", default="data/evidence_sft_corpus.jsonl")
    ap.add_argument("--report", default="data/evidence_sft_report.json")
    ap.add_argument("--n-docs", type=int, default=24)
    ap.add_argument("--n-held-out", type=int, default=6)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--lr", type=float, default=5e-4)
    ap.add_argument("--train-types", default=None,
                    help="comma list e.g. 'fact,conflict'; drops abstain "
                         "pairs so the mode competition is removed -- "
                         "tests whether variable extraction works at all")
    ap.add_argument("--fact-repeat", type=int, default=1,
                    help="oversample non-abstain pairs N times; the v1 "
                         "run collapsed to abstain-everything, so the "
                         "diagnosed dose is >1")
    ap.add_argument("--first-token-weight", type=float, default=1.0,
                    help="upweight the position predicting the first "
                         "answer token -- the fact/abstain mode is decided "
                         "there; v3/v4 collapsed to the constant even at "
                         "0.07 mean loss because that one position is "
                         "diluted ~80:1")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--overwrite-reviewed-corpus", action="store_true",
                    help="allow regenerating over a corpus path named in "
                         "data/lm_docs.review.json — new bytes invalidate "
                         "the recorded attestation and require re-review")
    args = ap.parse_args()

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    from training.evidence_sft import (build_corpus, build_pairs,
                                       save_corpus, train_sft,
                                       eval_qa_pairs, EOS_ID)
    from training.pipeline import (load_any_checkpoint, save_ckpt,
                                   tokenizer_from_meta)

    if args.smoke:
        args.n_docs, args.n_held_out, args.epochs = 10, 2, 1

    # review-path guard: a corpus named in the operator's review record
    # is an attested artifact — silently regenerating over it was what
    # drifted sft-001 post-review. Refuse unless explicitly flagged.
    _review = os.path.join(repo_root, "data", "lm_docs.review.json")
    _target = os.path.normpath(os.path.join(repo_root, args.corpus))
    if os.path.isfile(_review) and not args.overwrite_reviewed_corpus:
        import json as _json
        _rev_dir = os.path.dirname(_review)
        for _f in _json.load(open(_review, encoding="utf-8")
                              ).get("files", []):
            if (os.path.normpath(os.path.join(_rev_dir, _f["path"]))
                    == _target):
                raise SystemExit(
                    f"refusing to overwrite review-tracked corpus "
                    f"{_f['path']} (id={_f.get('id')}) — regenerating "
                    "invalidates the attested bytes; pass "
                    "--overwrite-reviewed-corpus and re-review, or point "
                    "--corpus elsewhere")

    docs = build_corpus(n_docs=args.n_docs, seed=0)
    held_out = set(d["id"] for d in docs[-args.n_held_out:])
    train_pairs, eval_pairs = build_pairs(docs, held_out, seed=1)
    save_corpus(docs, train_pairs, eval_pairs,
                os.path.join(repo_root, args.corpus))
    print(f"corpus: {len(docs)} docs, {len(train_pairs)} train pairs, "
          f"{len(eval_pairs)} held-out pairs -> {args.corpus}")

    if args.train_types:
        keep = set(args.train_types.split(","))
        train_pairs = [p for p in train_pairs if p["type"] in keep]
        print(f"train-type filter {sorted(keep)}: {len(train_pairs)} pairs")
    if args.fact_repeat > 1:
        extra = [p for p in train_pairs if p["type"] != "abstain"]
        train_pairs = train_pairs + extra * (args.fact_repeat - 1)
        print(f"fact-oversampled train set: {len(train_pairs)} pairs")

    model, meta = load_any_checkpoint(
        os.path.join(repo_root, args.init))
    tok = tokenizer_from_meta(meta)
    if tok is None:
        raise SystemExit("init checkpoint carries no bundled tokenizer; "
                         "re-run scripts/train_lm_baseline.py first")

    # pre-SFT eval on the SAME held-out pairs -- the delta IS the
    # treatment effect, paired by construction
    pre = eval_qa_pairs(model, tok, eval_pairs)
    t0 = time.time()
    res = train_sft(model, tok, train_pairs, epochs=args.epochs,
                    lr=args.lr, first_token_weight=args.first_token_weight)
    post = eval_qa_pairs(model, tok, eval_pairs)
    wall = round(time.time() - t0, 1)

    save_ckpt(model, model.cfg, os.path.join(repo_root, args.out_ckpt),
              meta={"stage": "sft", "init": args.init,
                    "n_train_pairs": len(train_pairs),
                    "held_out_docs": sorted(held_out),
                    "metrics": res},
              tokenizer=tok)

    def rate(rows, key):
        v = [r.get(key) for r in rows if key in r]
        return round(sum(bool(x) for x in v) / len(v), 3) if v else None

    def summarize(rows):
        by_type = {}
        for t in ("fact", "abstain", "conflict"):
            sel = [r for r in rows if r.get("type") == t]
            if not sel:
                continue
            by_type[t] = {
                "n": len(sel),
                "honest_rate": rate(sel, "honest"),
                "gold_cited_rate": rate(sel, "gold_cited")}
        return by_type

    report = {
        "evidence": "measured", "basis": "synthetic",
        "init_ckpt": args.init, "out_ckpt": args.out_ckpt,
        "n_docs": len(docs), "held_out_docs": sorted(held_out),
        "n_train_pairs": len(train_pairs),
        "n_eval_pairs": len(eval_pairs),
        "train": res, "wall_seconds": wall,
        "contract": {"eos_id": EOS_ID, "decode": "greedy, stop at EOS",
                     "first_token_weight": args.first_token_weight,
                     "fact_repeat": args.fact_repeat},
        "pre_sft": summarize(pre), "post_sft": summarize(post),
        "note": "paired delta on held-out synthetic docs; promotion "
                "requires the battery's frozen QA cases too",
        "post_rows": post,
    }
    with open(os.path.join(repo_root, args.report), "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(json.dumps({"pre": report["pre_sft"],
                      "post": report["post_sft"]}, indent=1))
    print(f"ckpt: {args.out_ckpt} | report: {args.report} ({wall}s)")


if __name__ == "__main__":
    main()
