"""Development-only comparison for the evidence-constrained local model.

This intentionally filters the frozen battery to its development split.  It
does not read the staged-100 reserved tasks or gold labels.
"""

import argparse
import hashlib
import json
import os
import time
import uuid

import torch

torch.set_num_threads(1)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="data/lm_tool_sft_v6.pt")
    ap.add_argument("--out", default="data/local_model_v2_dev.json")
    ap.add_argument("--rerun-raw", action="store_true",
                    help="rerun slow raw inference instead of using its saved measured rows")
    args = ap.parse_args()

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ckpt = os.path.join(root, args.ckpt)
    out_path = os.path.join(root, args.out)

    from training.pipeline import load_any_checkpoint, tokenizer_from_meta
    import eval.local_model_battery as battery
    from aean.local_model_v2 import ControlledLocalModel, answer_from_evidence
    from aean.toolcall import default_registry

    model, meta = load_any_checkpoint(ckpt)
    model.eval()
    tok = tokenizer_from_meta(meta)
    if tok is None:
        raise SystemExit("checkpoint has no bundled tokenizer")
    raw = battery.LocalModelArm(model, tok)
    controlled = ControlledLocalModel(raw)

    # The held-out rows remain excluded even though their specifications live
    # in source code.  This run makes no confirmation claim.
    original = battery.TOOL_CASES
    dev_cases = [c for c in original if c.get("split") == "dev"]
    battery.TOOL_CASES = dev_cases
    t0 = time.perf_counter()
    work = os.path.join(root, "data", "local_model_v2_eval_work",
                        uuid.uuid4().hex)
    raw_root = os.path.join(work, "raw")
    ctl_root = os.path.join(work, "controlled")
    os.makedirs(raw_root)
    os.makedirs(ctl_root)
    try:
        if args.rerun_raw:
            raw_rows = battery.run_tool_use(
                raw, tok, raw_root, default_registry(raw_root), scripted=False)
            split = time.perf_counter()
            raw_seconds = split - t0
            raw_basis = "rerun"
        else:
            prior_path = os.path.join(
                root, "data", "local_model_battery_toolv6_hybrid.json")
            with open(prior_path, encoding="utf-8") as f:
                prior = json.load(f)
            raw_rows = [r for r in prior["tool_use"]["model_rows"]
                        if r.get("split") == "dev"]
            split = time.perf_counter()
            raw_seconds = None
            raw_basis = "saved_measured_rows"
        ctl_rows = battery.run_tool_use(
            controlled, tok, ctl_root, default_registry(ctl_root), scripted=False)
        end = time.perf_counter()
    finally:
        battery.TOOL_CASES = original

    qa_cases = [
        {"id": "qa1", "q": "What is the experiment stop rule?",
         "docs": {"brief.md": "The experiment stop rule is 40 sends or two weeks."},
         "status": "supported"},
        {"id": "qa2", "q": "How many customers paid?",
         "docs": {"plan.md": "We plan to contact customers next week."},
         "status": "abstain"},
        {"id": "qa3", "q": "What currency is the budget?",
         "docs": {"budget.md": "The authorized budget is KES 0."},
         "status": "supported"},
        {"id": "qa4", "q": "What was the cancellation rate?",
         "docs": {}, "status": "abstain"},
    ]
    qa_rows = []
    for case in qa_cases:
        res = answer_from_evidence(case["q"], case["docs"])
        qa_rows.append({"id": case["id"], "status": res.status,
                        "expected": case["status"],
                        "passed": res.status == case["status"],
                        "text": res.text, "audit": dict(res.audit)})

    raw_score = battery.score_tool_use(raw_rows)
    ctl_score = battery.score_tool_use(ctl_rows)
    report = {
        "evidence": "measured",
        "scope": "development_only_synthetic",
        "claim_limit": "not confirmation and not a 100x general-capability claim",
        "checkpoint": args.ckpt,
        "checkpoint_sha256": _sha256(ckpt),
        "reserved_staged_100_opened": False,
        "external_actions": 0,
        "new_spending_usd": 0,
        "tool_cases": len(dev_cases),
        "raw": raw_score,
        "controlled": ctl_score,
        "absolute_pass_rate_gain": (
            ctl_score["case_pass_rate"] - raw_score["case_pass_rate"]),
        "relative_pass_rate_gain": (
            ctl_score["case_pass_rate"] / raw_score["case_pass_rate"]
            if raw_score["case_pass_rate"] else None),
        "raw_seconds": raw_seconds,
        "raw_basis": raw_basis,
        "controlled_seconds": end - split,
        "controlled_neural_calls": controlled.neural_calls,
        "work_artifacts": os.path.relpath(work, root),
        "qa": {"passed": sum(r["passed"] for r in qa_rows),
               "cases": len(qa_rows), "rows": qa_rows},
        "raw_rows": raw_rows,
        "controlled_rows": ctl_rows,
        "controller_audit": controlled.audit_log,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps({k: report[k] for k in (
        "scope", "checkpoint_sha256", "raw", "controlled",
        "absolute_pass_rate_gain", "relative_pass_rate_gain", "qa")},
        indent=2))
    print(out_path)


if __name__ == "__main__":
    main()
