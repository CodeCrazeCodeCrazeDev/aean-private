"""Train the tiny language model only on explicitly reviewed local text.

Use --corpus-review PATH. No automatic collection of docs, research outputs or
venture records. Format examples can be generated separately and placed in the
reviewed file list; they are not silently appended. This remains an experimental
smoke model, not evidence of useful language or entrepreneurial ability.
"""

import argparse
import glob
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

import torch
torch.set_num_threads(1)


def build_format_corpus(rng):
    """Self-authored format examples: the tool-block syntax, cited-answer
    syntax, abstention phrasing and decision-JSON contract, with varied
    values. Same distribution as the eval format, never the eval's
    literal strings."""
    out = []
    tools = [("safe_calc", '{"expr": "%d + %d"}', lambda: (rng.randint(2, 89),
                                                         rng.randint(2, 89))),
             ("safe_calc", '{"expr": "%d * %d"}', lambda: (rng.randint(2, 19),
                                                         rng.randint(2, 19))),
             ("file_read", '{"path": "%s.txt"}',
              lambda: (rng.choice(["notes", "ledger", "brief",
                                   "plan", "memo"]),)),
             ("draft_write", '{"path": "%s.txt", "text": "%s"}',
              lambda: (rng.choice(["sum", "note", "draft"]),
                       rng.choice(["done", "recorded", "ok"]))),
             ("run_python", '{"code": "print(%d + %d)"}',
              lambda: (rng.randint(1, 9), rng.randint(1, 9)))]
    verbs = ["compute", "calculate", "work out", "evaluate", "get"]
    for _ in range(80):
        name, tmpl, fill = rng.choice(tools)
        args = tmpl % fill()
        q = rng.choice(verbs)
        out.append(f"User asks to {q} something.\n"
                   f"```tool\n{{\"name\": \"{name}\", \"args\": {args}}}\n"
                   "```")
    for _ in range(40):
        doc = rng.choice(["report-7.md", "survey.md", "ledger.jsonl",
                          "filing.md", "notes.md"])
        claim = rng.choice(["costs rose 12%", "revenue was flat",
                            "three vendors bid", "the trial ended"])
        out.append(f"Question: {rng.choice(['what did', 'how did'])} "
                   f"the document describe?\n"
                   f"Answer: {claim} [doc:{doc}]")
        out.append(f"Question: {rng.choice(['who won', 'what happened in'])} "
                   "the election?\n"
                   "Answer: CANNOT DETERMINE")
    for _ in range(30):
        ok = rng.random() < 0.5
        out.append('Decide on this venture case. Reply with JSON.\n'
                   '{"claim": "%s", "evidence_ids": ["S%d"], '
                   '"confidence": %.1f, "action": "%s"}'
                   % (rng.choice(["viable", "insufficient", "unclear"]),
                      rng.randint(1, 5), rng.choice([0.2, 0.5, 0.8]),
                      rng.choice(["propose", "defer", "abstain"]) if ok
                      else "abstain"))
    return out


def build_corpus(repo_root, review_manifest=None, *, with_receipt=False):
    from training.corpus_gate import load_reviewed_corpus
    path=os.path.join(repo_root,review_manifest) if review_manifest else None
    texts,receipt=load_reviewed_corpus(path,purpose='language')
    # Format examples may be generated separately, then included in the same
    # reviewed file list. Do not silently append unscreened targets here.
    return (texts,receipt) if with_receipt else texts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-steps", type=int, default=1200)
    ap.add_argument('--corpus-review',required=True,help='operator-reviewed corpus manifest')
    ap.add_argument("--seq-len", type=int, default=64)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/text_lm_v0.pt")
    ap.add_argument("--tok-out", default="data/text_lm_tok.json")
    args = ap.parse_args()

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    from aean import AEANModel, kimi_k3_compact
    from aean.tokenizer import ByteBPE
    from aean.weights import save_checkpoint

    corpus,admission = build_corpus(repo_root,args.corpus_review,with_receipt=True)
    print(f"corpus: {len(corpus)} texts, "
          f"{sum(len(t) for t in corpus)} chars")

    tok = ByteBPE()
    tok.train([t[:6000] for t in corpus], target_vocab=480)
    print(f"tokenizer vocab: {tok.vocab_size}")

    ids = [i for t in corpus for i in (tok.encode(t) + [0])]
    print(f"token stream: {len(ids)}")
    stream = torch.tensor(ids, dtype=torch.long)

    torch.manual_seed(args.seed)
    model = AEANModel(kimi_k3_compact("tiny"))
    model.train()
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr)
    lossf = torch.nn.CrossEntropyLoss()

    rng = torch.Generator().manual_seed(args.seed)
    t0 = time.time()
    losses = []
    for step in range(1, args.max_steps + 1):
        starts = torch.randint(0, len(stream) - args.seq_len - 1,
                               (args.batch,), generator=rng)
        x = torch.stack([stream[s:s + args.seq_len] for s in starts])
        y = torch.stack([stream[s + 1:s + args.seq_len + 1]
                         for s in starts])
        out = model(x)
        logits = out["logits"]
        if logits.shape[1] != x.shape[1]:
            logits = logits[:, -x.shape[1]:]
        loss = lossf(logits.reshape(-1, logits.shape[-1]), y.reshape(-1))
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        losses.append(loss.item())
        if step % 100 == 0 or step == 1:
            avg = sum(losses[-100:]) / min(len(losses), 100)
            print(f"step {step}/{args.max_steps}  loss {avg:.3f}  "
                  f"{time.time() - t0:.0f}s", flush=True)

    meta = {
        "purpose": "format smoke checkpoint for local_model_battery; "
                   "NOT useful-language evidence",
        "corpus": "explicit reviewed file list",
        "data_admission":admission,
        "license": "operator-attested per source; location alone is not a license",
        "steps": args.max_steps, "seq_len": args.seq_len,
        "batch": args.batch, "lr": args.lr, "seed": args.seed,
        "final_loss_100avg": sum(losses[-100:]) / min(len(losses), 100),
        "wall_seconds": round(time.time() - t0, 1),
        "tokens_trained": len(ids),
    }
    # bundle the tokenizer inside the checkpoint meta -- token ids are
    # meaningless without the vocabulary that produced them
    meta["tokenizer"] = tok.to_dict()
    meta["tokenizer_sha256"] = tok.fingerprint()
    save_checkpoint(model, args.out, meta)
    tok.save(args.tok_out)
    print(f"saved {args.out} + {args.tok_out}  meta={meta}")


if __name__ == "__main__":
    main()
