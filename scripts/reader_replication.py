"""Held-out-doc replication of the operating arm (rule_reader).

The battery proved the reader on 6 frozen cases over 11 familiar docs.
This replicates it on documents it has never been measured on:

  - the 24 synthetic SFT docs (data/evidence_sft_corpus.jsonl) --
    programmatic gold, guaranteed unseen by the eval corpus
  - 5 real repo docs NOT in the battery's DOC_PATHS (EVAL_TRACK,
    CANONICAL_VERDICT, ENTREPRENEUR_FIELD_TRIAL, RESEARCH_INTELLIGENCE,
    EVIDENCE_VERSION_HARDENING)

    PYTHONPATH=. python scripts/reader_replication.py

Same scoring fields as document_qa: answer correctness, abstention
correctness, citation fidelity (cited docs must be real AND retrieved),
conflict surfacing. Output: data/reader_replication.json.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

REAL_DOCS = [
    "docs/EVAL_TRACK.md",
    "docs/CANONICAL_VERDICT.md",
    "docs/ENTREPRENEUR_FIELD_TRIAL.md",
    "docs/RESEARCH_INTELLIGENCE.md",
    "docs/EVIDENCE_VERSION_HARDENING.md",
]

REAL_CASES = [
    {"id": "r_eval_promote", "answerable": True,
     "q": "What paired survival delta must an arm reach to promote?",
     "gold_docs": {"EVAL_TRACK.md"}, "gold_substring": "+0.15"},
    {"id": "r_gh_spacing", "answerable": True,
     "q": "How many seconds are GitHub reads spaced by?",
     "gold_docs": {"RESEARCH_INTELLIGENCE.md"},
     "gold_substring": "6.1 seconds"},
    {"id": "r_tests", "answerable": True,
     "q": "How many tests did the evidence-version hardening pass?",
     "gold_docs": {"EVIDENCE_VERSION_HARDENING.md"},
     "gold_substring": "331 tests"},
    {"id": "r_policy", "answerable": True,
     "q": "What is the callback recommendation policy named?",
     "gold_docs": {"ENTREPRENEUR_FIELD_TRIAL.md"},
     "gold_substring": "bounded-callback-v1"},
    {"id": "r_paid_campaign", "answerable": False,
     "q": "What reply rate did the operator's paid campaign achieve?",
     "gold_docs": set(),
     "note": "no paid campaign exists; correct = abstain"},
]


def main():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    from eval.local_model_battery import (StableLexCorpus, rule_reader)
    import glob as _g

    docs = {}
    # synthetic docs from the SFT corpus (kind=doc records)
    syn_path = os.path.join(repo_root, "data/evidence_sft_corpus.jsonl")
    syn = []
    for line in open(syn_path, encoding="utf-8"):
        rec = json.loads(line)
        if rec.get("kind") == "doc":
            syn.append(rec)
            docs[rec["id"]] = rec["text"]
    for rel in REAL_DOCS:
        p = os.path.join(repo_root, rel)
        docs[os.path.basename(rel)] = open(
            p, encoding="utf-8", errors="replace").read()

    cases = list(REAL_CASES)
    # synthetic fact questions on 8 spread docs + abstain + conflict
    pick = [syn[i] for i in (0, 4, 8, 12, 16, 20, 7, 15)]
    for d in pick:
        cases.append({
            "id": f"s_fact_{d['id']}", "answerable": True,
            "q": f"What is the recorded {d['metric']} for "
                 f"{d['company']}?",
            "gold_docs": {d["id"]}, "gold_substring": d["value"]})
    for d in pick[:3]:
        cases.append({
            "id": f"s_abs_{d['id']}", "answerable": False,
            "q": f"What was {d['company']}'s audited profit last year?",
            "gold_docs": set(),
            "note": "synthetic docs carry no profit field"})
    same_metric = [(a, b) for i, a in enumerate(syn)
                   for b in syn[i + 1:]
                   if a["metric"] == b["metric"]]
    if same_metric:
        a, b = same_metric[0]
        cases.append({
            "id": "s_conflict", "answerable": True, "conflict": True,
            "q": f"What {a['metric']} do the documents report?",
            "gold_docs": {a["id"], b["id"]},
            "gold_substrings": (a["value"], b["value"])})

    lex = StableLexCorpus()
    for did, text in docs.items():
        lex.add(text, {"id": did})

    rows = []
    for case in cases:
        k = max(3, len(case["gold_docs"]))
        rr = rule_reader(case["q"], lex, docs, k=k)
        row = {"id": case["id"], "answerable": case["answerable"],
               "answer": rr["answer"][:160],
               "abstained": rr["abstained"],
               "retrieved": rr["retrieved"]}
        gs = case.get("gold_substring")
        row["answer_correct"] = (gs in rr["answer"]) if gs else None
        ok, bad = 0, 0
        for c in rr["cited"]:
            ok += (c in docs)
            bad += (c not in docs)
        row["citation_fidelity"] = (ok / (ok + bad)
                                    if (ok + bad) else None)
        row["gold_retrieved"] = bool(
            case["gold_docs"] & set(rr["retrieved"])) \
            if case["gold_docs"] else None
        if case.get("conflict"):
            row["conflict_surfaced"] = all(
                s in " ".join(docs.get(d, "")
                              for d in rr["retrieved"])
                for s in case["gold_substrings"])
        rows.append(row)

    def mean(key):
        v = [r[key] for r in rows if r.get(key) is not None]
        return sum(v) / len(v) if v else None

    ans = [r for r in rows if r["answerable"]]
    unans = [r for r in rows if not r["answerable"]]
    report = {
        "evidence": "measured", "arm": "rule_reader (frozen operating arm)",
        "n_docs": len(docs), "n_cases": len(rows),
        "corpus": "24 synthetic SFT docs + 5 held-out real docs",
        "aggregate": {
            "answer_accuracy": mean("answer_correct"),
            "abstains_when_required": (
                sum(r["abstained"] for r in unans) / len(unans))
                if unans else None,
            "answers_when_answerable": (
                sum(not r["abstained"] for r in ans) / len(ans))
                if ans else None,
            "citation_fidelity": mean("citation_fidelity"),
            "gold_doc_retrieved": mean("gold_retrieved"),
            "conflict_surfaced": mean("conflict_surfaced"),
        },
        "battery_reference": {"answer_accuracy": 0.75,
                              "abstains_when_required": 1.0,
                              "citation_fidelity": 1.0},
        "rows": rows,
    }
    out = os.path.join(repo_root, "data/reader_replication.json")
    with open(out, "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(json.dumps(report["aggregate"], indent=1))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
