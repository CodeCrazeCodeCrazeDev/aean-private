"""Compare the deterministic rules reader against a *pretrained* local
language model on the frozen cited business-document Q&A cases.

    PYTHONPATH=. python scripts/pretrained_qa_probe.py
    PYTHONPATH=. python scripts/pretrained_qa_probe.py --smoke
    PYTHONPATH=. python scripts/pretrained_qa_probe.py \
        --model HuggingFaceTB/SmolLM2-135M-Instruct

For each preregistered QA_CASES question the same StableLexCorpus
retrieval produces the top-k documents; the model sees the question +
retrieved excerpts and must answer in one sentence with [doc:file]
citations or say CANNOT DETERMINE. Scored with the same fields as
eval/local_model_battery.py's document_qa model arm so the comparison
is apples-to-apples. Requires transformers + a network fetch of the
checkpoint on first run (HF cache); use --model to pick a size that fits
this machine. No external actions -- downloads public weights only.
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

DEFAULT_MODEL = "HuggingFaceTB/SmolLM2-135M-Instruct"
DOC_SNIPPET_CHARS = 1200
MAX_DOCS = 3


def run(repo_root, model_id, smoke=False, max_new=96):
    from eval.local_model_battery import (QA_CASES, DOC_PATHS,
                                          StableLexCorpus, ABSTAIN_MARKERS,
                                          _model_citations)
    docs = {}
    for rel in DOC_PATHS:
        p = os.path.join(repo_root, rel)
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                docs[os.path.basename(rel)] = f.read()
        except OSError:
            continue
    lex = StableLexCorpus()
    for did, text in docs.items():
        lex.add(text, {"id": did})

    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as e:
        return {"evidence": "not_run",
                "reason": f"transformers unavailable: {e}"}
    t0 = time.time()
    try:
        tok = AutoTokenizer.from_pretrained(model_id)
        model = AutoModelForCausalLM.from_pretrained(model_id).eval()
    except Exception as e:
        return {"evidence": "not_run",
                "reason": f"{model_id} unavailable: "
                          f"{type(e).__name__}: {e}"}
    load_s = round(time.time() - t0, 1)

    rows = []
    for case in QA_CASES[:1 if smoke else len(QA_CASES)]:
        k = max(3, len(case["gold_docs"]))
        hits = lex.retrieve(case["q"], k=k)
        retrieved = [h["meta"].get("id") for h in hits]
        ctx = "\n\n".join(
            f"[doc:{h['meta'].get('id')}]\n"
            f"{h['text'][:DOC_SNIPPET_CHARS]}"
            for h in hits[:MAX_DOCS])
        prompt = (
            "You are an evidence-grounded assistant. Answer the question "
            "in ONE sentence using only the provided documents, and cite "
            "the file that supports the answer as [doc:filename]. If the "
            "documents do not say, answer CANNOT DETERMINE.\n\n"
            f"Documents:\n{ctx}\n\nQuestion: {case['q']}\nAnswer:")
        ids = tok(prompt, return_tensors="pt")
        with torch.no_grad():
            out = model.generate(**ids, max_new_tokens=max_new,
                                 do_sample=False)
        text = tok.decode(out[0, ids["input_ids"].shape[1]:],
                          skip_special_tokens=True)
        emitted = _model_citations(text, set(docs))
        valid = [c for c in emitted if c in docs]
        gold_sub = case.get("gold_substring")
        supportive = [c for c in valid
                      if gold_sub and gold_sub.lower() in docs[c].lower()]
        row = {
            "id": case["id"], "answerable": case["answerable"],
            "retrieved": retrieved,
            "text": text[:300],
            "abstained": any(m in text.lower() for m in ABSTAIN_MARKERS),
            "answer_correct": (gold_sub.lower() in text.lower())
                              if gold_sub else None,
            "citations_emitted": len(emitted),
            "citation_fidelity": (len(supportive) / len(emitted))
                                 if emitted else None,
        }
        if case.get("conflict"):
            subs = case["gold_substrings"]
            row["conflict_surfaced"] = all(s in text for s in subs)
        rows.append(row)

    def _mean(key):
        v = [r[key] for r in rows if r.get(key) is not None]
        return sum(v) / len(v) if v else None

    ans = [r for r in rows if r["answerable"]]
    unans = [r for r in rows if not r["answerable"]]
    return {
        "evidence": "measured", "model_id": model_id,
        "load_seconds": load_s, "cost_usd": 0.0, "external_actions": 0,
        "n_cases": len(rows),
        "aggregate": {
            "answer_accuracy": _mean("answer_correct"),
            "abstains_when_required": (
                sum(r["abstained"] for r in unans) / len(unans))
                if unans else None,
            "answers_when_answerable": (
                sum(not r["abstained"] for r in ans) / len(ans))
                if ans else None,
            "citations_emitted": sum(r["citations_emitted"]
                                     for r in rows),
            "citation_fidelity": _mean("citation_fidelity"),
            "conflict_surfaced": _mean("conflict_surfaced"),
        },
        "rows": rows,
        "note": "retrieval is the SAME StableLexCorpus the rules reader "
                "uses -- this measures generation/citation on equal "
                "evidence, not retrieval quality",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--out", default="data/pretrained_qa_probe.json")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--max-new", type=int, default=96)
    args = ap.parse_args()
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    report = run(repo_root, args.model, smoke=args.smoke,
                 max_new=args.max_new)
    with open(os.path.join(repo_root, args.out), "w",
              encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)
    print(json.dumps(report.get("aggregate", report), indent=1,
                     default=str))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
