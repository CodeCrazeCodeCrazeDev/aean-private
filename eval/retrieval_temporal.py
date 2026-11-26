"""retrieval-temporal-v1 — does temporally-aware retrieval close the
memory-miss gap the answerer experiment measured, without degrading
anything else?

PREDECLARED PROTOCOL — constants frozen once declared; any change
needs a new PROTOCOL_ID. X1, answerer-temporal-v1 and their artifacts
are untouched; this experiment IMPORTS them verbatim.

Background [MEASURED, data/answerer_temporal.json]: with the answerer
held fixed, temporal_latest and point-in-time resolve 8/8 wherever the
gold evidence is in context, but temporal_earliest (0/3) and
temporal_before_cutoff (0/4) fail in BOTH answerer arms because lexical
retrieval never surfaces the gold month-1/month-4 metric lines
(gold-in-context 0). Retrieval is lexically-aware but temporally
blind: nothing in the retrieval path understands that "earliest"
selects the first record of a series or "before month N" selects the
state entering month N.

Independent variable: the RETRIEVAL component ONLY. Both arms use the
identical PROMOTE-TA temporal answerer (imported verbatim) over X1's
corpus and the verbatim 34-case fixture of answerer-temporal-v1.

Arms:
  lexret      — X1's tiered memory (build_tiered_context), unchanged.
  temporalret — the same tiered memory PLUS a temporal-index section,
                added only when the question carries a temporal form
                (detect_form != none) AND names a venture:
                the ledger is indexed by (venture, type=metric, month)
                — structural metadata only, never answer values — and
                the section loads the metric records the form selects:
                  earliest -> first 2 metric records of the venture
                  latest   -> last 2
                  point N  -> records with month == N
                  cutoff N -> last 2 records with month < N
                (2 deep so resolution has neighbors to choose among;
                lines already in context are not duplicated). Form
                `none` returns the lexret context BYTE-IDENTICAL —
                regression types are pinned by construction.

Metrics per arm (deterministic — exact):
  acc_temporal / acc_regression / abstention_correctness — same
  definitions and same case partition as answerer-temporal-v1, graded
  by X1's grade_case verbatim.

DECISION RULE (verbatim):
  PROMOTE-TR iff acc_temporal strictly up AND acc_regression not down
  AND abstention_correctness not down; else REJECT-TR. Zero tolerance
  — deterministic machinery. Sensitivity: primary seed plus
  20261201/20261202/20261203.

Scope honesty: synthetic fixture; the index is restricted to metric
measurement records (the series temporal questions ask about).
Extending the index to all event types is future work. This measures
whether temporal structure in retrieval helps AT ALL — not production
retrieval quality.
"""

import re
import time

from eval.x1_tiered_memory import (
    generate_corpus, build_tiered_context, grade_case, SEED,
)
from eval.answerer_temporal import (
    detect_form, temporal_answer, generate_temporal_cases, summarize,
    decide, SENSITIVITY_SEEDS,
)

PROTOCOL_ID = "retrieval-temporal-v1"
INDEX_DEPTH = 2

_VENTURE_RE = re.compile(r"\bventure ([a-z]+)\b")


def temporal_tiered_context(question, corpus):
    base = build_tiered_context(question, corpus)
    form, arg = detect_form(question)
    if form == "none":
        return base
    vm = _VENTURE_RE.search(question)
    if not vm:
        return base
    venture = vm.group(1)
    evs = [e for e in corpus["events"].values()
           if e["id"].startswith(f"ev-{venture}-")
           and e["type"] == "metric"]
    evs.sort(key=lambda e: (e["month"], e["day"]))
    if form == "earliest":
        sel = evs[:INDEX_DEPTH]
    elif form == "latest":
        sel = evs[-INDEX_DEPTH:]
    elif form == "point":
        sel = [e for e in evs if e["month"] == arg]
    else:  # cutoff
        before = [e for e in evs if e["month"] < arg]
        sel = before[-INDEX_DEPTH:]
    read = set(base["read_events"])
    newlines = []
    for e in sel:
        if e["id"] not in read:
            newlines.append(e["line"][:200])
            read.add(e["id"])
    if not newlines:
        return {"context": base["context"], "read_events": read}
    return {"context": base["context"] + "\n#temporal-index\n"
                       + "\n".join(newlines),
            "read_events": read}


def decide_retrieval(metrics):
    """Same rule shape as answerer-temporal-v1, verbatim logic —
    lexret plays the control role lex played there."""
    mapped = {"lex": metrics["lexret"], "temporal": metrics["temporalret"]}
    d = decide(mapped)
    d["verdict"] = "PROMOTE-TR" if d["verdict"] == "PROMOTE-TA" \
        else "REJECT-TR"
    return d


def run(corpus_seed=SEED):
    t0 = time.time()
    corpus = generate_corpus(corpus_seed)
    cases = generate_temporal_cases(corpus)
    out = {}
    for arm, ctxfn in (("lexret", build_tiered_context),
                       ("temporalret", temporal_tiered_context)):
        rows = []
        for case in cases:
            ctx = ctxfn(case["q"], corpus)
            ans = temporal_answer(case["q"], ctx["context"])
            rows.append(grade_case(case, ans, ctx, corpus))
        out[arm] = {"rows": rows, "metrics": summarize(rows)}
    metrics = {a: out[a]["metrics"] for a in out}
    verdict = decide_retrieval(metrics)
    return {
        "protocol": PROTOCOL_ID,
        "corpus_seed": corpus_seed,
        "cases": len(cases),
        "arms": {a: {"metrics": out[a]["metrics"],
                     "rows": out[a]["rows"]} for a in out},
        "verdict": verdict,
        "wall_seconds": round(time.time() - t0, 2),
    }


def run_with_sensitivity():
    primary = run(SEED)
    sens = []
    for s in SENSITIVITY_SEEDS:
        r = run(s)
        sens.append({"corpus_seed": s,
                     "verdict": r["verdict"]["verdict"],
                     "lexret_temporal": r["arms"]["lexret"]["metrics"]
                                          ["acc_temporal"],
                     "tr_temporal": r["arms"]["temporalret"]["metrics"]
                                       ["acc_temporal"],
                     "tr_abstention": r["arms"]["temporalret"]
                                        ["metrics"]
                                        ["abstention_correctness"],
                     "tr_regression": r["arms"]["temporalret"]["metrics"]
                                        ["acc_regression"]})
    primary["sensitivity"] = sens
    primary["verdicts_across_seeds"] = (
        [primary["verdict"]["verdict"]] + [s["verdict"] for s in sens])
    return primary
