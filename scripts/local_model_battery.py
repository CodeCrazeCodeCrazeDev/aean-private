"""Run the local-model capability battery and write
data/local_model_battery.json.

    PYTHONPATH=. python scripts/local_model_battery.py
    PYTHONPATH=. python scripts/local_model_battery.py --no-vision
    PYTHONPATH=. python scripts/local_model_battery.py --out data/lmb.json

Measures what the local backbone actually does versus deterministic
non-neural workflows: tool use, permission refusal, document QA with
citation fidelity and abstention, structured recommendation, the
MoonViT adapter pathway, and CPU latency/memory -- one report, one
verdict per section.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

import torch
torch.set_num_threads(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-vision", action="store_true",
                    help="skip the MoonViT probe (894MB weights, ~1min)")
    ap.add_argument("--no-model-arm", action="store_true",
                    help="machinery + non-neural arms only")
    ap.add_argument("--ckpt", default=None,
                    help="authorized checkpoint to evaluate instead of "
                         "random init (e.g. data/text_lm_v0.pt)")
    ap.add_argument("--tok", default=None,
                    help="tokenizer file saved by training "
                         "(e.g. data/text_lm_tok.json)")
    ap.add_argument("--endpoint", action="store_true",
                    help="score the operator-approved external provider "
                         "(AEAN_K3_ENDPOINT) as the model arm; prompts "
                         "leave this machine and cost money")
    ap.add_argument("--hybrid", action="store_true",
                    help="also score the hybrid arm: model drafts, "
                         "deterministic grounding layer repairs arg "
                         "values from context and verifies QA claims "
                         "against retrieved sources")
    args = ap.parse_args()

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    from eval.local_model_battery import run_battery

    report = run_battery(
        repo_root,
        moonvit_path="__skip__" if args.no_vision else None,
        include_model_arm=not args.no_model_arm,
        ckpt_path=args.ckpt, tok_path=args.tok,
        use_endpoint=args.endpoint, use_hybrid=args.hybrid)

    out = args.out or os.path.join(repo_root, "data",
                                   "local_model_battery.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)

    # console summary -- the headline numbers only
    tu = report["tool_use"]
    qa = report["document_qa"]
    print(f"weights: {report['weights_status']['text_weights']}")
    print("tool_use scripted:", tu["scripted_workflow"])
    print("tool_use model:   ", tu["local_model"])
    if "hybrid_model" in tu:
        print("tool_use hybrid:  ", tu["hybrid_model"])
    print("refusal:", report["refusal"])
    print("retrieval recall:", qa["retrieval_recall"])
    print("reader:", qa["reader"])
    print("model QA:", qa.get("model"))
    if qa.get("hybrid"):
        print("hybrid QA:", qa.get("hybrid"))
    rec = report.get("recommendation", {}).get("adapters", {})
    print("recommendation:", {k: {m: v[m] for m in
                                  ("accuracy", "compliance",
                                   "abstain_rate")}
                              for k, v in rec.items()})
    print("vision:", report["vision"])
    print("bench:", report["benchmarks"])
    fc = report.get("failure_classification") or {}
    print("failure classes:", {k: v["counts"] for k, v in fc.items()})
    print(f"wrote {out}  ({report['wall_seconds']}s)")


if __name__ == "__main__":
    main()
