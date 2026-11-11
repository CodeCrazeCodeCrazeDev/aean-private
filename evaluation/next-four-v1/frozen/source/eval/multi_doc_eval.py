"""Cross-document evaluation on a synthetic labelled corpus.

The corpus is FIXTURE text (not evidence) — the test is whether
retrieval + windowed encoding surface the RIGHT documents for
questions whose answers span two documents."""
import hashlib, math, os, tempfile

CORPUS = {
    "doc_a": ("Maya's plumbing business misses 8 calls per week. "
              "Each missed call costs a $120 booking."),
    "doc_b": ("Weekend demand is 3x weekday. Maya works alone; "
              "she cannot answer while on a job."),
    "doc_c": ("Unrelated: quarterly filing deadlines for LLCs "
              "in Delaware."),
}
QUESTIONS = {
    # answer needs BOTH doc_a and doc_b
    "how much does Maya lose per week on weekends": ["doc_a", "doc_b"],
    "what does a missed call cost": ["doc_a"],
    "filing deadline": ["doc_c"],
}

def _score(query, text):
    q = set(query.lower().split()); t = set(text.lower().split())
    return len(q & t) / max(len(q), 1)

def retrieve(query, corpus, k=2):
    return sorted(corpus, key=lambda d: -_score(query, corpus[d]))[:k]

def run():
    hits, total = 0, 0
    rows = []
    for q, need in QUESTIONS.items():
        got = retrieve(q, CORPUS, k=len(need))
        ok = set(need) <= set(got)
        hits += ok; total += 1
        rows.append({"q": q, "need": need, "got": got, "ok": ok})
    return {"multi_doc_recall": hits / total, "rows": rows,
            "note": "synthetic fixture — measures machinery, "
                    "not real-world retrieval"}

if __name__ == "__main__":
    import json; print(json.dumps(run(), indent=2))
