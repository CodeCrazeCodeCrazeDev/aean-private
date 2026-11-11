"""Train ByteBPE only from an explicit operator-reviewed local file list.

Use --corpus-review PATH. Folder location does not establish training rights.
Venture records are never collected by wildcard. Protected evaluation text is
screened through a fingerprint index before tokenizer training. This program
performs training only when explicitly invoked with applicable authorization.
The receipt records source hashes, review expiry and transformations.
"""

import argparse
import glob
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

MAX_VOCAB = 80000  # production ceiling; this run stays far below it


def _sha_path(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_corpus(repo_root, review_manifest=None):
    """Only current reviewed files; never glob venture records into training."""
    from training.corpus_gate import load_reviewed_corpus
    path=os.path.join(repo_root,review_manifest) if review_manifest else None
    texts,receipt=load_reviewed_corpus(path,purpose='tokenizer')
    return [text[:20000] for text in texts],receipt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-vocab", type=int, default=2048)
    ap.add_argument('--corpus-review',required=True,help='operator-reviewed file list with protected evaluation fingerprints')
    ap.add_argument("--out", default="data/real_corpus_tok.json")
    ap.add_argument("--manifest",
                    default="data/real_corpus_tok.manifest.json")
    args = ap.parse_args()
    if not 257 <= args.target_vocab <= MAX_VOCAB:
        raise SystemExit(
            f"target-vocab must be in (256, {MAX_VOCAB}]")

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    texts, admission = build_corpus(repo_root,args.corpus_review)
    print(f"corpus: {len(texts)} files, "
          f"{sum(len(t) for t in texts)} chars used")

    from aean.tokenizer import ByteBPE
    tok = ByteBPE()
    t0 = time.time()
    tok.train(texts, target_vocab=args.target_vocab)
    print(f"vocab: {tok.vocab_size}  merges: {len(tok.merges)}  "
          f"{time.time() - t0:.0f}s")

    out_path = os.path.join(repo_root, args.out)
    tok.save(out_path)
    manifest = {
        "artifact": os.path.relpath(out_path, repo_root),
        "vocab_size": tok.vocab_size,
        "target_vocab": args.target_vocab,
        "fingerprint": tok.fingerprint(),
        "sources": admission['source_files'],
        'data_admission':admission,
        'applied_transformations':['truncate admitted text to first 20000 characters'],
        "wall_seconds": round(time.time() - t0, 1),
        "reserved_ranges": {
            "action_token_start": tok.action_token_start,
            "belief_token_start": tok.belief_token_start,
            "note": "reserved ids are allocated per tokenizer ABOVE "
                    "vocab_size (aean.tokenizer.ByteBPE properties); "
                    "the flat 300/320 module constants are the legacy "
                    "untrained layout only. Merge ids can never "
                    "collide with structured tokens under this scheme.",
        },
        "note": "locally learned merges on operator-reviewed text; vocab "
                "far below the 80K production target. Round-trip and "
                "compression checks are the quality gate, not the "
                "merge count.",
    }
    man_path = os.path.join(repo_root, args.manifest)
    with open(man_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    print(f"saved {out_path} + {man_path}")
    print(f"fingerprint: {manifest['fingerprint']}")


if __name__ == "__main__":
    main()
