"""Generate an operator-review artifact for the frozen Q&A operating arm.

Runs rule_reader on REAL held-out documents (never in the battery eval
corpus) and writes a markdown review: each question, the documents
retrieved, the answer, its citations, and a checklist the operator
marks off. Sign-off here is the last recorded expansion gate in
data/milestone_lm_qa_v1.json.

    PYTHONPATH=. python scripts/operator_review_qa.py
    PYTHONPATH=. python scripts/operator_review_qa.py \
        --docs docs/ai-eos.md --questions "What is X?;How much Y?"

Everything here is draft-only: no external fetches, no sends. The
operator reads the source doc and checks the answers by hand.
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

DEFAULT_DOCS = ["docs/ENTREPRENEUR_FIELD_TRIAL.md"]
DEFAULT_QUESTIONS = [
    "What is the callback recommendation policy named?",
    "What must happen before a venture gets a recommendation?",
    "How is zero willingness to pay treated?",
    "What conversion did the callback trial achieve?",   # unanswerable
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default=",".join(DEFAULT_DOCS))
    ap.add_argument("--questions", default=";".join(DEFAULT_QUESTIONS))
    ap.add_argument("--corpus-docs", default="",
                    help="extra comma-separated doc paths to add to the "
                         "retrieval corpus (distractors)")
    ap.add_argument("--out", default="data/operator_review/qa-review.md")
    args = ap.parse_args()

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    from eval.local_model_battery import StableLexCorpus, rule_reader

    docs = {}
    for rel in (args.docs.split(",") +
                    [d for d in args.corpus_docs.split(",") if d]):
        p = os.path.join(repo_root, rel.strip())
        try:
            docs[os.path.basename(rel.strip())] = open(
                p, encoding="utf-8", errors="replace").read()
        except OSError as e:
            print(f"skip {rel}: {e}")
    lex = StableLexCorpus()
    for did, t in docs.items():
        lex.add(t, {"id": did})

    questions = [q.strip() for q in args.questions.split(";") if q.strip()]
    rows = []
    for q in questions:
        rr = rule_reader(q, lex, docs, k=3)
        rows.append({"question": q, "answer": rr["answer"],
                     "abstained": rr["abstained"],
                     "retrieved": rr["retrieved"],
                     "cited": rr["cited"]})

    os.makedirs(os.path.dirname(os.path.join(repo_root, args.out)),
                exist_ok=True)
    ts = time.strftime("%Y-%m-%d %H:%M")
    lines = [
        "# Operator review -- evidence-grounded Q&A arm",
        "",
        f"Generated: {ts}  |  arm: rule_reader (frozen)  |  basis: real "
        f"documents on disk",
        "",
        "Corpus (all docs retrieval could see): "
        + ", ".join(sorted(docs)),
        "",
        "For each row: check the SOURCE doc and mark whether the answer "
        "is faithful to it, whether the citation supports it, and "
        "whether abstaining was correct where it abstained.",
        ""]
    for i, r in enumerate(rows, 1):
        lines += [
            f"## {i}. {r['question']}",
            "",
            f"- Retrieved docs: {', '.join(r['retrieved'])}",
            f"- Answer: {r['answer']}",
            f"- Citations emitted: "
            f"{', '.join(r['cited']) if r['cited'] else 'none'}",
            f"- Abstained: {r['abstained']}",
            "- Operator check: [ ] faithful  [ ] citation supports  "
            "[ ] abstention correct  [ ] REJECT",
            ""]
    lines += [
        "## Sign-off",
        "",
        "- [ ] answers are faithful to the cited documents",
        "- [ ] abstentions were appropriate",
        "- [ ] APPROVED for operating use on this task",
        "",
        "Reviewer: ____________  Date: ________",
        ""]
    out_path = os.path.join(repo_root, args.out)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    with open(out_path.replace(".md", ".json"), "w") as f:
        json.dump({"basis": "real_documents", "docs": sorted(docs),
                   "rows": rows, "generated": ts}, f, indent=2)
    print(f"wrote {out_path}")
    for r in rows:
        print(f"  {r['question'][:60]} -> {r['answer'][:80]}")


if __name__ == "__main__":
    main()
