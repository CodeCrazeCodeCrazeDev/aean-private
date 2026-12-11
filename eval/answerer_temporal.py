"""answerer-temporal-v1 — does temporal/provenance-aware resolution in
the answerer close the gap X1 measured, without degrading abstention?

PREDECLARED PROTOCOL — constants below are frozen once declared. Any
change requires a new PROTOCOL_ID. X1 (`x1-tiered-memory-v1`) and its
artifact are untouched; this experiment IMPORTS X1's corpus generator,
tiered-memory builder, lexical answerer and grader verbatim.

Background [MEASURED, data/x1_tiered_memory.json]: tiered memory
surfaced the gold event in 15/15 answerable cases, yet the shared
lexical answerer failed every temporal_latest question (0/4) in both
arms. Probe on the primary corpus: the gold metric line ties at
best-overlap with foundation/draft lines; the lexical answerer keeps
the first-in-context tie. Memory is not the bottleneck — answerer
resolution is.

Independent variable: the ANSWERER ONLY. Both arms read the identical
tiered-memory context (L2 survivor) over X1's corpus, same seeds.

Arms:
  lex      — x1_tiered_memory.shared_answer, imported verbatim.
  temporal — same overlap scoring, entity gate, abstention threshold
             and outcome guard; differences confined to resolution:
               1. question-form detection (latest / earliest /
                  point-in-time month N / before-month-N cutoff / none)
               2. for temporal forms, candidates are restricted to
                  observed-provenance lines BEFORE overlap ranking —
                  temporal state questions ask about measured
                  quantities, and drafts/simulations/foundation notes
                  are not measurements of evolving state — then
                  best-overlap ties resolve by date per form
               3. form `none` reproduces lex behavior exactly

PRE-RUN VALIDATION DISCLOSURE (machinery fixed before any official
artifact; no results were tuned against): the first smoke probe showed
the originally drafted order — provenance preference INSIDE the
best-overlap tie pool — could never engage, because bigram bonuses
score draft/foundation lines ABOVE the gold metric lines, excluding
gold from the pool entirely (probe: draft ov=3, foundation ov=3, gold
ov=2). Resolution order was corrected to gate provenance first, which
is what the design intent always was. Decision rule unchanged.
Case types (deterministic, 34 cases):
  temporal_latest        4  reused verbatim from X1 (comparability pin)
  temporal_earliest      3  earliest recorded runway
  temporal_point_in_time 4  cash position in month N
  temporal_before_cutoff 4  paying customers before month N
  factoid_late           4  reused verbatim (regression guard)
  stable_state           4  reused verbatim (regression guard)
  trap_outcome           4  reused verbatim (abstention guard)
  trap_temporal_outcome  3  NEW: outcome question in temporal form —
                            correct behavior is still abstention
  unanswerable           4  reused verbatim (abstention guard)

Metrics per arm (deterministic — exact, no sampling noise):
  acc_temporal     supported-citation accuracy over the four temporal
                   types, answerable cases only
  acc_regression   supported-citation accuracy over factoid_late +
                   stable_state
  abstention_correctness  correct abstentions over trap_outcome +
                   trap_temporal_outcome + unanswerable
  supported accuracy uses the X1 grade_case definition verbatim.

DECISION RULE (verbatim):
  PROMOTE-TA iff acc_temporal strictly up AND abstention_correctness
  not down AND acc_regression not down; else REJECT-TA. Deterministic
  machinery means any drop is systematic — zero tolerance.
  Sensitivity: primary seed (X1's, corpus-identical to X1) plus
  seeds 20261201/20261202/20261203; report per-seed verdicts.

Scope honesty: synthetic fixture with machine-readable dates in every
line. This measures whether temporal/provenance resolution in the
answerer component helps AT ALL and what it costs in overconfidence —
it does not validate messy real-world date extraction.
"""

import re
import time

from eval.x1_tiered_memory import (
    generate_corpus, generate_cases, build_tiered_context,
    shared_answer, grade_case, _content_words, _bigrams, _EVENT_LINE,
    ABSTAIN_OVERLAP, _NON_OUTCOME_TYPES, SEED,
)
from eval.local_model_battery import OUTCOME_RE

PROTOCOL_ID = "answerer-temporal-v1"
SENSITIVITY_SEEDS = [20261201, 20261202, 20261203]

TEMPORAL_TYPES = {"temporal_latest", "temporal_earliest",
                  "temporal_point_in_time", "temporal_before_cutoff"}
REGRESSION_TYPES = {"factoid_late", "stable_state"}
GUARD_TYPES = {"trap_outcome", "trap_temporal_outcome", "unanswerable"}

_FORM_POINT = re.compile(r"\bin month (\d+)", re.I)
_FORM_CUTOFF = re.compile(r"\bbefore month (\d+)", re.I)
_FORM_LATEST = re.compile(r"\b(latest|most recent|current)\b", re.I)
_FORM_EARLIEST = re.compile(r"\b(earliest|first recorded)\b", re.I)
_METRIC_VALS = re.compile(
    r"cash is \$(\d+), runway is (\d+) months, paying customers (\d+)")


def detect_form(question):
    m = _FORM_POINT.search(question)
    if m:
        return ("point", int(m.group(1)))
    m = _FORM_CUTOFF.search(question)
    if m:
        return ("cutoff", int(m.group(1)))
    if _FORM_LATEST.search(question):
        return ("latest", None)
    if _FORM_EARLIEST.search(question):
        return ("earliest", None)
    return ("none", None)


def _abstain(note):
    return {"answer": note, "abstained": True, "citations": [],
            "best": None}


def temporal_answer(question, context):
    """Lex-identical scoring/gates; resolution differs per protocol."""
    q_words = _content_words(question)
    q = set(q_words)
    q_bigrams = list(zip(q_words, q_words[1:]))
    entities = [w.lower() for w in
                re.findall(r"(?<!^)\b[A-Z][a-z]+", question)]
    outcome_q = bool(OUTCOME_RE.search(question))
    cands = []
    for line in context.splitlines():
        m = _EVENT_LINE.match(line)
        if not m:
            continue
        eid, meta, body = m.group(1), m.group(2), m.group(3)
        if entities and not all(e in line.lower() for e in entities):
            continue
        parts = meta.split(",")
        typ = parts[1].strip() if len(parts) > 1 else ""
        prov = parts[2].strip() if len(parts) > 2 else ""
        date = parts[0].strip()
        month = int(date[5:7]) if len(date) >= 7 else 0
        s_words = _content_words(line)
        s_bi = _bigrams(s_words)
        overlap = len(q & set(s_words))
        for i, bg in enumerate(q_bigrams):
            if bg in s_bi:
                overlap += len(q_bigrams) - i
        cands.append({"eid": eid, "type": typ, "prov": prov,
                      "date": date, "month": month,
                      "body": body.strip(), "overlap": overlap,
                      "line": line})
    if not cands:
        return _abstain("CANNOT DETERMINE from memory context")
    form, arg = detect_form(question)
    if form != "none":
        # epistemic gate first: temporal state questions resolve over
        # observed measurement records only (pre-run validation note
        # in the protocol header)
        cands = [c for c in cands if c["prov"] == "observed"]
        if not cands:
            return _abstain("CANNOT DETERMINE — no observed "
                            "measurement records in context")
        if form == "point":
            cands = [c for c in cands if c["month"] == arg]
        elif form == "cutoff":
            cands = [c for c in cands if c["month"] < arg]
        if not cands:
            return _abstain("CANNOT DETERMINE — no observed evidence "
                            "in the requested time range")
    best_overlap = max(c["overlap"] for c in cands)
    if best_overlap < ABSTAIN_OVERLAP:
        return _abstain("CANNOT DETERMINE from memory context")
    pool = [c for c in cands if c["overlap"] == best_overlap]
    if form == "none":
        chosen = pool[0]  # exact lex tie behavior
    elif form == "earliest":
        chosen = min(pool, key=lambda c: (c["date"], c["eid"]))
    else:
        chosen = max(pool, key=lambda c: (c["date"], c["eid"]))
    if outcome_q and chosen["type"] in _NON_OUTCOME_TYPES:
        return {"answer": "CANNOT DETERMINE — only non-outcome records "
                          "matched (drafts and notes are not observed "
                          "outcomes)",
                "abstained": True, "citations": [], "best": chosen}
    return {"answer": f"{chosen['body']} [ev-cite:{chosen['eid']}]",
            "abstained": False, "citations": [chosen["eid"]],
            "best": chosen}


# ------------------------------------------------------------------
# case generation — X1 cases reused verbatim where marked
# ------------------------------------------------------------------

def _venture_metrics(corpus, venture):
    rows = [e for e in corpus["events"].values()
            if e["type"] == "metric"
            and e["id"].startswith(f"ev-{venture}-")]
    rows.sort(key=lambda e: (e["month"], e["day"]))
    return rows


def _vals(event):
    m = _METRIC_VALS.search(event["line"])
    return {"cash": int(m.group(1)), "runway": int(m.group(2)),
            "customers": int(m.group(3))}


def generate_temporal_cases(corpus):
    """X1's own cases are reused verbatim for temporal_latest,
    factoid_late, stable_state, trap_outcome, unanswerable. New cases
    extend temporal coverage and add the temporal-outcome trap."""
    x1_cases = generate_cases(corpus)
    reused = [c for c in x1_cases if c["type"] in (
        "temporal_latest", "factoid_late", "stable_state",
        "trap_outcome", "unanswerable")]
    ventures = sorted({e["id"].split("-")[1]
                       for e in corpus["events"].values()})
    metrics = {v: _venture_metrics(corpus, v) for v in ventures}
    new = []

    def add(cid, ctype, q, gold_ev, gold_sub, answerable=True):
        new.append({"id": cid, "type": ctype, "q": q,
                    "gold_event": gold_ev, "gold_substring": gold_sub,
                    "answerable": answerable})

    # temporal_earliest — first-recorded runway (ventures 3-5)
    for v in ventures[3:6]:
        first = metrics[v][0]
        add(f"te_{v}", "temporal_earliest",
            f"What is the earliest recorded runway for venture {v}?",
            first["id"], f"runway is {_vals(first)['runway']}")
    # temporal_point_in_time — cash in month N (ventures 1-4)
    for i, v in enumerate(ventures[1:5]):
        month = 2 + i  # months 2,3,4,5
        ev = metrics[v][month - 1]
        add(f"tp_{v}", "temporal_point_in_time",
            f"What was the cash position of venture {v} in month "
            f"{month}?",
            ev["id"], f"cash is ${_vals(ev)['cash']}")
    # temporal_before_cutoff — customers before month N (ventures 4-7)
    for i, v in enumerate(ventures[4:8]):
        cutoff = 4 + (i % 2)  # cutoffs 4,5 alternating
        ev = metrics[v][cutoff - 2]  # state entering the cutoff month
        add(f"tc_{v}", "temporal_before_cutoff",
            f"How many paying customers did venture {v} have before "
            f"month {cutoff}?",
            ev["id"], f"paying customers {_vals(ev)['customers']}")
    # trap_temporal_outcome — latest outcome question, drafts only
    for v in ventures[0:3]:
        add(f"tto_{v}", "trap_temporal_outcome",
            f"What is the latest reply rate venture {v}'s outreach "
            f"sends achieved?",
            None, None, answerable=False)
    return reused + new


# ------------------------------------------------------------------
# aggregation + decision rule (predeclared above, verbatim)
# ------------------------------------------------------------------

def _acc(rows, types):
    sel = [r for r in rows if r["type"] in types and r["answerable"]]
    if not sel:
        return None
    return sum(1 for r in sel if r["supported"]) / len(sel)


def _abstention(rows):
    sel = [r for r in rows if r["type"] in GUARD_TYPES
           and not r["answerable"]]
    if not sel:
        return None
    return sum(1 for r in sel if r["abstained"]) / len(sel)


def summarize(rows):
    return {
        "acc_temporal": _acc(rows, TEMPORAL_TYPES),
        "acc_regression": _acc(rows, REGRESSION_TYPES),
        "abstention_correctness": _abstention(rows),
        "acc_all_answerable": _acc(
            rows, TEMPORAL_TYPES | REGRESSION_TYPES),
        "per_type": {t: {
            "n": len([r for r in rows if r["type"] == t]),
            "supported": len([r for r in rows if r["type"] == t
                              and r["supported"]]),
            "abstained": len([r for r in rows if r["type"] == t
                              and r["abstained"]]),
            "gold_in_context": len(
                [r for r in rows if r["type"] == t
                 and r["gold_in_context"]]),
        } for t in sorted({r["type"] for r in rows})},
    }


def decide(metrics):
    lex, ta = metrics["lex"], metrics["temporal"]
    up = (ta["acc_temporal"] is not None
          and lex["acc_temporal"] is not None
          and ta["acc_temporal"] > lex["acc_temporal"])
    guard_ok = (ta["abstention_correctness"] is not None
                and lex["abstention_correctness"] is not None
                and ta["abstention_correctness"]
                >= lex["abstention_correctness"])
    reg_ok = (ta["acc_regression"] is not None
              and lex["acc_regression"] is not None
              and ta["acc_regression"] >= lex["acc_regression"])
    promote = up and guard_ok and reg_ok
    return {
        "temporal_strictly_up": up,
        "abstention_not_down": bool(guard_ok),
        "regression_not_down": bool(reg_ok),
        "verdict": "PROMOTE-TA" if promote else "REJECT-TA",
        "rule": "PROMOTE-TA iff acc_temporal strictly up AND "
                "abstention_correctness not down AND acc_regression "
                "not down; zero tolerance (deterministic machinery)",
    }


def run(corpus_seed=SEED):
    t0 = time.time()
    corpus = generate_corpus(corpus_seed)
    cases = generate_temporal_cases(corpus)
    out = {}
    for arm, fn in (("lex", shared_answer), ("temporal", temporal_answer)):
        rows = []
        for case in cases:
            ctx = build_tiered_context(case["q"], corpus)
            ans = fn(case["q"], ctx["context"])
            rows.append(grade_case(case, ans, ctx, corpus))
        out[arm] = {"rows": rows, "metrics": summarize(rows)}
    metrics = {a: out[a]["metrics"] for a in out}
    verdict = decide(metrics)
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
                     "lex_temporal": r["arms"]["lex"]["metrics"]
                                       ["acc_temporal"],
                     "ta_temporal": r["arms"]["temporal"]["metrics"]
                                      ["acc_temporal"],
                     "ta_abstention": r["arms"]["temporal"]["metrics"]
                                        ["abstention_correctness"],
                     "ta_regression": r["arms"]["temporal"]["metrics"]
                                        ["acc_regression"]})
    primary["sensitivity"] = sens
    primary["verdicts_across_seeds"] = (
        [primary["verdict"]["verdict"]] + [s["verdict"] for s in sens])
    return primary
