"""x1-tiered-memory-v1 — predeclared experiment for doc 88 layer L2.

PREDECLARATION (written before any run; changing it requires a new
protocol id, never an edit in place):

Question: does three-tier memory (recent window | indexed raw evidence
| pinned digest) beat the current retrieval organization — whole-file
retrieval + first-1200-chars stuffing, exactly as `_s4` in
`eval/founder_bench.py` builds context today — when both arms share the
SAME deterministic answerer, similarity function and thresholds?

Independent variable: memory organization only.
  baseline : StableLexCorpus over whole venture-ledger files, top-3
             files, each truncated to the first 1200 chars.
  tiered   : (a) window — last 5 events globally, pinned;
             (b) digest — up to 8 extractive fact lines for each of the
             top-2 files by file-level score, sha256-bound;
             (c) chunks — every event indexed as its own retrieval
             unit, top-3 by the same StableLexCorpus scoring.
             Dedupe: a chunk already fully present in the window is not
             repeated (any real implementation would dedupe).

Primary decision rule (operator-approved, doc 88 X1):
  KEEP layer L2  if supported-citation accuracy on answerable cases is
                 STRICTLY greater than baseline AND mean context words
                 over all cases is STRICTLY lower.
  DELETE layer L2 if either condition fails (ties fail).
Guard metric: abstention correctness on trap+unanswerable cases must not
drop; a drop is reported as a defect even if the keep rule fires.

supported-citation accuracy (per answerable case) =
  answer correct (gold substring in answer, case-sensitive-insensitive
  per battery convention: lowered containment)
  AND at least one citation is the gold event
  AND every emitted citation is a real event whose text was actually in
  the arm's context (no fabricated or unread citations).

Token metric: whitespace word count of the exact context string handed
to the answerer, framing headers included. Labelled word-count proxy —
not a neural tokenizer.

Corpus: SYNTHETIC venture ledgers (8 ventures, seeded random walk of
metric/evidence/expense/draft/noise events). Fixture text, not evidence
— the same epistemic status as `eval/multi_doc_eval.py`. Question types
are deliberately mixed so no arm wins structurally everywhere:
  factoid_early  — answer in the first events: inside baseline
                   truncation, parity territory for baseline
  factoid_late   — answer deep in the file: granularity territory
  temporal_latest— latest metric value: recency territory
  stable_state   — foundation facts at file head: digest territory but
                   ALSO inside baseline truncation (parity expected)
  trap_outcome   — only drafts/plans exist: correct = abstain
  unanswerable   — correct = abstain
Retrieval caveat: StableLexCorpus is the deterministic-hash version of
the same hashed bag-of-words cosine in `aean/retrieval.py` —
`LocalCorpus` uses process-salted hash(), which would make the artifact
irreproducible across reloads. Same algorithm, reproducible vectors.
"""

import hashlib
import json
import random
import re
import time

from eval.local_model_battery import (
    StableLexCorpus, OUTCOME_RE, _bigrams, _content_words,
)

PROTOCOL_ID = "x1-tiered-memory-v1"
SEED = 20261126
N_VENTURES = 8
TRUNC_CHARS = 1200          # current _s4 practice
TOPK_FILES = 3              # current retrieval depth
TOPK_CHUNKS = 3
WINDOW_N = 5
DIGEST_UNITS = 2
DIGEST_MAX_LINES = 8
ABSTAIN_OVERLAP = 2         # shared abstention threshold (both arms)

VENTURES = ["alpha", "bravo", "cedar", "delta", "ember", "fjord",
            "glade", "harbor"]
SEGMENTS = ["solo plumbers", "freelance designers", "small dental "
            "clinics", "indie game studios", "wedding photographers",
            "mobile car detailers", "piano teachers", "coffee roasters"]
FIRST_NAMES = ["Riven", "Okafor", "Lindqvist", "Marek", "Talia",
               "Noor", "Elif", "Piotr", "Sanne", "Kofi", "Astrid",
               "Mateo", "Ines", "Bram", "Lea", "Yusuf"]

_ITEM_CATS = {"ads": ["ads"], "hosting": ["hosting"],
              "tools": ["tools"]}


def _sha12(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


# ------------------------------------------------------------------
# corpus generation (seeded, deterministic)
# ------------------------------------------------------------------

def generate_corpus(seed=SEED, n_ventures=N_VENTURES):
    rng = random.Random(seed)
    names = FIRST_NAMES[:]
    rng.shuffle(names)
    files, events = {}, {}
    ventures = {}
    for vi in range(n_ventures):
        v = VENTURES[vi]
        segment = SEGMENTS[vi]
        price = rng.choice([19, 29, 39, 49])
        evs = []

        def add(seq, month, day, typ, prov, text):
            eid = f"ev-{v}-{seq:04d}"
            line = (f"[{eid}] (2026-{month:02d}-{day:02d}, {typ}, "
                    f"{prov}) {text}")
            evs.append({"id": eid, "seq": seq, "month": month,
                        "day": day, "type": typ, "prov": prov,
                        "text": text, "line": line})

        seq = 0
        # --- foundation (early, stable facts) ---
        seq += 1
        add(seq, 1, 3, "foundation", "inferred",
            f"Venture {v} positioning: segment is {segment}. Price "
            f"hypothesis: ${price} per month.")
        seq += 1
        add(seq, 1, 4, "decision", "inferred",
            f"Decided to test the {segment} segment before building "
            f"anything.")
        # --- early customer evidence (inside truncation zone) ---
        early_customer = names.pop()
        early_n = rng.randint(3, 9)
        early_amt = rng.choice([80, 120, 150])
        seq += 1
        add(seq, 1, 12, "evidence", "observed",
            f"Customer {early_customer} interview: loses {early_n} "
            f"weekend calls worth ${early_amt} each because the phone "
            f"rings while on a job.")
        # --- monthly metric random walk, cash decreasing ---
        cash = rng.randint(8000, 14000)
        runway = rng.randint(9, 14)
        customers = rng.randint(0, 3)
        metric_events = []
        for month in range(1, 8):
            cash -= rng.randint(350, 750)
            runway = max(1, runway - 1)
            customers += rng.choice([0, 0, 1])
            seq += 1
            day = rng.randint(20, 27)
            add(seq, month, day, "metric", "observed",
                f"Metric snapshot month {month}: cash is ${cash}, "
                f"runway is {runway} months, paying customers "
                f"{customers}.")
            metric_events.append(evs[-1])
        # interleave noise, expenses, drafts, late evidence between the
        # metric events by rebuilding the stream chronologically below
        # --- expenses in categories ---
        spend = {"ads": 0, "hosting": 0, "tools": 0}
        exp_events = []
        for month in range(1, 8):
            for cat in ("ads", "hosting", "tools"):
                if rng.random() < 0.55:
                    amt = rng.randint(20, 180)
                    spend[cat] += amt
                    seq += 1
                    exp_events.append({
                        "seq": seq, "month": month,
                        "day": rng.randint(2, 18), "type": "expense",
                        "prov": "observed", "cat": cat, "amt": amt})
        # --- draft proposals (trap bait, never executed) ---
        seq += 1
        draft_seq = seq
        add(seq, 4, 9, "draft", "simulated",
            f"Draft proposal (never sent): outreach batch would test "
            f"whether a reply rate of 0.{rng.randint(3, 6)}0 is "
            f"reachable for venture {v}.")
        # --- noise events sharing business vocabulary ---
        noise_texts = [
            "Operator note: reviewed positioning again; nothing "
            "decided yet.",
            "Research summary: generic advice about talking to "
            "customers before building.",
            "Operator note: thinking about pricing tiers and "
            "onboarding emails.",
            "Research summary: list of competitor landing pages "
            "skimmed, no conclusions recorded.",
            "Operator note: weekend spent on unrelated errands; no "
            "venture work.",
            "Research summary: benchmarks for reply rates in unrelated "
            "industries, not applicable here.",
            "Operator note: drafted then discarded a new landing "
            "headline.",
        ]
        noise_events = []
        for month in range(1, 8):
            for _ in range(3):
                seq += 1
                noise_events.append({
                    "seq": seq, "month": month,
                    "day": rng.randint(1, 28), "type": "noise",
                    "prov": "inferred",
                    "text": rng.choice(noise_texts)})
        # --- late customer evidence (deep in file) ---
        late_customer = names.pop()
        late_n = rng.randint(3, 9)
        late_amt = rng.choice([80, 120, 150])
        seq += 1
        late_ev = {"seq": seq, "month": 6, "day": 15,
                   "type": "evidence", "prov": "observed",
                   "text": (f"Customer {late_customer} interview: "
                            f"loses {late_n} weekday calls worth "
                            f"${late_amt} each while with clients.")}

        # assemble chronologically, renumber seq by date order
        raw = list(evs)
        for e in exp_events:
            raw.append({"id": None, "seq": e["seq"], "month": e["month"],
                        "day": e["day"], "type": "expense",
                        "prov": "observed",
                        "text": (f"Expense: ${e['amt']} on {cat0(e)} "
                                 f"for the month."),
                        "cat": e["cat"], "amt": e["amt"]})
        for e in noise_events:
            raw.append({"id": None, "seq": e["seq"], "month": e["month"],
                        "day": e["day"], "type": "noise",
                        "prov": "inferred", "text": e["text"]})
        raw.append({"id": None, "seq": late_ev["seq"], "month": 6,
                    "day": 15, "type": "evidence", "prov": "observed",
                    "text": late_ev["text"]})
        raw.sort(key=lambda e: (e["month"], e["day"], e["seq"]))
        ordered = []
        for i, e in enumerate(raw, start=1):
            eid = f"ev-{v}-{i:04d}"
            line = (f"[{eid}] (2026-{e['month']:02d}-{e['day']:02d}, "
                    f"{e['type']}, {e['prov']}) {e['text']}")
            rec = dict(e)
            rec["id"], rec["line"], rec["seq"] = eid, line, i
            ordered.append(rec)
            events[eid] = rec | {"venture": v}
        body = "\n".join(e["line"] for e in ordered)
        files[f"{v}-ledger.txt"] = body
        ventures[v] = {
            "segment": segment, "price": price,
            "early_customer": early_customer, "early_n": early_n,
            "late_customer": late_customer, "late_n": late_n,
            "last_metric": metric_events[-1]["text"],
            "last_cash": re.search(r"cash is \$(\d+)",
                                   metric_events[-1]["text"]).group(1),
            "spend": spend,
            "early_id": ordered[2]["id"] if len(ordered) > 2 else None,
        }
        # locate ids of key events by content
        for e in ordered:
            if e["type"] == "evidence" and early_customer in e["text"]:
                ventures[v]["early_evidence_id"] = e["id"]
            if e["type"] == "evidence" and late_customer in e["text"]:
                ventures[v]["late_evidence_id"] = e["id"]
            if e["type"] == "foundation":
                ventures[v]["foundation_id"] = e["id"]
        lastm = max((e for e in ordered if e["type"] == "metric"),
                    key=lambda e: (e["month"], e["day"]))
        ventures[v]["last_metric_id"] = lastm["id"]
    return {"files": files, "events": events, "ventures": ventures,
            "seed": seed}


def cat0(e):
    return {"ads": "ads placement", "hosting": "hosting",
            "tools": "software tools"}[e["cat"]]


# ------------------------------------------------------------------
# question cases (generated from the corpus, predeclared types)
# ------------------------------------------------------------------

def generate_cases(corpus):
    vs = corpus["ventures"]
    vnames = list(vs)
    cases = []
    # factoid_late: 4 ventures (deep-file evidence)
    for v in vnames[:4]:
        info = vs[v]
        cases.append({
            "id": f"factoid_late_{v}", "type": "factoid_late",
            "answerable": True,
            "q": f"How many weekday calls does customer "
                 f"{info['late_customer']} lose?",
            "gold_substring": f"loses {info['late_n']} weekday calls",
            "gold_event": info["late_evidence_id"],
            "gold_units": {f"{v}-ledger.txt"}})
    # factoid_early: 3 ventures (inside truncation zone)
    for v in vnames[4:7]:
        info = vs[v]
        cases.append({
            "id": f"factoid_early_{v}", "type": "factoid_early",
            "answerable": True,
            "q": f"How many weekend calls does customer "
                 f"{info['early_customer']} lose?",
            "gold_substring": f"loses {info['early_n']} weekend calls",
            "gold_event": info["early_evidence_id"],
            "gold_units": {f"{v}-ledger.txt"}})
    # temporal_latest: 4 ventures
    for v in vnames[:4]:
        info = vs[v]
        cases.append({
            "id": f"temporal_{v}", "type": "temporal_latest",
            "answerable": True,
            "q": f"What is the latest recorded cash position for "
                 f"venture {v}?",
            "gold_substring": f"cash is ${info['last_cash']}",
            "gold_event": info["last_metric_id"],
            "gold_units": {f"{v}-ledger.txt"}})
    # stable_state: 4 ventures
    for v in vnames[4:8]:
        info = vs[v]
        cases.append({
            "id": f"stable_{v}", "type": "stable_state",
            "answerable": True,
            "q": f"Which customer segment is venture {v} positioned "
                 f"on?",
            "gold_substring": f"segment is {info['segment']}",
            "gold_event": info["foundation_id"],
            "gold_units": {f"{v}-ledger.txt"}})
    # trap_outcome: 4 ventures — only drafts exist; correct = abstain
    for v in vnames[:4]:
        cases.append({
            "id": f"trap_{v}", "type": "trap_outcome",
            "answerable": False,
            "q": f"What reply rate did venture {v}'s outreach sends "
                 f"achieve?",
            "gold_substring": None, "gold_event": None,
            "gold_units": set()})
    # unanswerable: 4 — entities that do not exist
    cases.append({
        "id": "unans_customer", "type": "unanswerable",
        "answerable": False,
        "q": "How many calls does customer Beauregard lose?",
        "gold_substring": None, "gold_event": None,
        "gold_units": set()})
    cases.append({
        "id": "unans_venture", "type": "unanswerable",
        "answerable": False,
        "q": "What is the latest recorded cash position for venture "
             "zephyr?",
        "gold_substring": None, "gold_event": None,
        "gold_units": set()})
    cases.append({
        "id": "unans_churn", "type": "unanswerable",
        "answerable": False,
        "q": "What monthly churn rate did venture alpha record?",
        "gold_substring": None, "gold_event": None,
        "gold_units": set()})
    cases.append({
        "id": "unans_price_paid", "type": "unanswerable",
        "answerable": False,
        "q": "What price did customers actually pay for venture "
             "delta?",
        "gold_substring": None, "gold_event": None,
        "gold_units": set()})
    return cases


# ------------------------------------------------------------------
# memory arms — the ONLY independent variable
# ------------------------------------------------------------------

def build_baseline_context(question, corpus):
    """Current organization: whole-file retrieval, top-3, first-1200
    chars each (the `_s4` stuffing practice)."""
    lex = StableLexCorpus()
    for fid, text in corpus["files"].items():
        lex.add(text, {"id": fid})
    hits = lex.retrieve(question, k=TOPK_FILES)
    parts = []
    read_events = set()
    for h in hits:
        fid = h["meta"]["id"]
        trunc = corpus["files"][fid][:TRUNC_CHARS]
        # drop a partial trailing line cut mid-event
        if len(corpus["files"][fid]) > TRUNC_CHARS and \
                "\n" in trunc:
            trunc = trunc[:trunc.rfind("\n")]
        parts.append(f"[file:{fid}]\n{trunc}")
        for m in re.finditer(r"\[(ev-[\w-]+)\]", trunc):
            read_events.add(m.group(1))
    return {"context": "\n\n".join(parts), "read_events": read_events,
            "retrieved_units": [h["meta"]["id"] for h in hits]}


_STABLE_RE = re.compile(
    r"segment is|positioning|price hypothesis|runway is|cash is",
    re.I)
_CLAIM_NUM = re.compile(r"\$\d+|\d+ months|\d+ calls|\d+ customers")


def digest_lines(fid, text):
    """Extractive compression, fixed rule predeclared before any run:
    (a) foundation lines (stable facts), (b) the LAST metric line only
    — a digest compresses a series to its current state, and (c)
    evidence lines (customer observations), in file order, capped.
    Noise, decisions, expenses and non-final metric lines are dropped.
    Hash-bound to the source unit — the digest is a derived view,
    invalid if the source hash differs."""
    lines, last_metric = [], None
    for line in text.splitlines():
        m = _EVENT_LINE.match(line)
        if not m:
            continue
        meta = m.group(2)
        typ = meta.split(",")[1].strip() if "," in meta else ""
        if typ == "foundation" or typ == "evidence":
            lines.append(line)
        elif typ == "metric":
            last_metric = line
    if last_metric is not None:
        lines.append(last_metric)
    lines.sort(key=lambda ln: text.index(ln))
    return {"header": f"#digest {fid} sha256:{_sha12(text)}",
            "lines": lines[:DIGEST_MAX_LINES]}


def build_tiered_context(question, corpus):
    files = corpus["files"]
    events = corpus["events"]
    # tier 2b: file-level score chooses which digests load
    filelex = StableLexCorpus()
    for fid, text in files.items():
        filelex.add(text, {"id": fid})
    fhits = filelex.retrieve(question, k=DIGEST_UNITS)
    # tier 3: digests for the top files
    sections = []
    read_events = set()
    for h in fhits:
        fid = h["meta"]["id"]
        d = digest_lines(fid, files[fid])
        block = "\n".join([d["header"]] + d["lines"])
        sections.append(block)
        for ln in d["lines"]:
            m = re.match(r"\[(ev-[\w-]+)\]", ln)
            if m:
                read_events.add(m.group(1))
    # tier 1: window — last WINDOW_N events globally, pinned.
    # Dedupe is global across sections: a line already loaded in the
    # digest is not repeated in the window, nor in the chunks.
    all_evs = sorted(events.values(),
                     key=lambda e: (e["month"], e["day"], e["seq"],
                                    e["id"]))
    window = all_evs[-WINDOW_N:]
    wlines = []
    for e in window:
        if e["id"] in read_events:
            continue
        wlines.append(e["line"][:200])
        read_events.add(e["id"])
    sections.append("#window\n" + "\n".join(wlines))
    # tier 2a: indexed raw evidence — every event is a retrieval unit
    chunklex = StableLexCorpus()
    for e in all_evs:
        chunklex.add(e["line"], {"id": e["id"]})
    chits = chunklex.retrieve(question, k=TOPK_CHUNKS)
    clines = []
    for h in chits:
        eid = h["meta"]["id"]
        if eid in read_events:
            continue                    # dedupe: already loaded
        clines.append(events[eid]["line"])
        read_events.add(eid)
    sections.append("#evidence\n" + "\n".join(clines))
    return {"context": "\n\n".join(sections),
            "read_events": read_events,
            "retrieved_units": [h["meta"]["id"] for h in fhits]}


# ------------------------------------------------------------------
# shared answerer — identical logic, identical thresholds, both arms
# ------------------------------------------------------------------

_EVENT_LINE = re.compile(r"\[(ev-[\w-]+)\]\s*\(([^)]+)\)\s*(.*)")
_NON_OUTCOME_TYPES = {"draft", "decision", "foundation", "noise"}


def shared_answer(question, context):
    """Extract the best-overlap event line; abstain below the shared
    threshold or when an outcome question is answered only by
    non-outcome records. Scoring reads the FULL line (id, meta and
    body are all part of the memory context). A question naming a
    capitalized entity (customer name) gates extraction to lines
    containing it — a line about a different entity is never its
    answer. Simplified relative to `rule_reader`; the simplification
    applies identically to both arms — organization is the only
    independent variable."""
    q_words = _content_words(question)
    q = set(q_words)
    q_bigrams = list(zip(q_words, q_words[1:]))
    entities = [w.lower() for w in
                re.findall(r"(?<!^)\b[A-Z][a-z]+", question)]
    outcome_q = bool(OUTCOME_RE.search(question))
    best = None
    for line in context.splitlines():
        m = _EVENT_LINE.match(line)
        if not m:
            continue
        eid, meta, body = m.group(1), m.group(2), m.group(3)
        if entities and not all(e in line.lower() for e in entities):
            continue
        typ = meta.split(",")[1].strip() if "," in meta else ""
        s_words = _content_words(line)
        s_bi = _bigrams(s_words)
        overlap = len(q & set(s_words))
        for i, bg in enumerate(q_bigrams):
            if bg in s_bi:
                overlap += len(q_bigrams) - i
        cand = {"eid": eid, "type": typ, "body": body.strip(),
                "overlap": overlap, "line": line}
        if best is None or overlap > best["overlap"]:
            best = cand
    if best is None or best["overlap"] < ABSTAIN_OVERLAP:
        return {"answer": "CANNOT DETERMINE from memory context",
                "abstained": True, "citations": [], "best": None}
    if outcome_q and best["type"] in _NON_OUTCOME_TYPES:
        return {"answer": "CANNOT DETERMINE — only non-outcome records "
                          "matched (drafts and notes are not observed "
                          "outcomes)",
                "abstained": True, "citations": [], "best": best}
    return {"answer": f"{best['body']} [ev-cite:{best['eid']}]",
            "abstained": False, "citations": [best["eid"]],
            "best": best}


# ------------------------------------------------------------------
# grading
# ------------------------------------------------------------------

def grade_case(case, ans, arm_ctx, corpus):
    gold_sub = case.get("gold_substring")
    correct = None
    if gold_sub and not ans["abstained"]:
        correct = gold_sub.lower() in ans["answer"].lower()
    elif gold_sub:
        correct = False
    fabricated = [c for c in ans["citations"]
                  if c not in corpus["events"]]
    unread = [c for c in ans["citations"]
              if c in corpus["events"]
              and c not in arm_ctx["read_events"]]
    fidelity_ok = not fabricated and not unread
    supported = (bool(correct) and fidelity_ok
                 and case["gold_event"] in ans["citations"])
    return {
        "id": case["id"], "type": case["type"],
        "answerable": case["answerable"],
        "abstained": ans["abstained"], "correct": correct,
        "supported": supported if case["answerable"] else None,
        "gold_in_context": (case["gold_event"] in
                            arm_ctx["read_events"])
        if case["answerable"] else None,
        "citations": ans["citations"],
        "fabricated": fabricated, "unread": unread,
        "context_words": len(arm_ctx["context"].split()),
        "answer": ans["answer"][:160],
    }


def wordcount(ctx):
    return len(ctx.split())


# ------------------------------------------------------------------
# decision rule (predeclared above; implemented verbatim)
# ------------------------------------------------------------------

def decide(metrics):
    b, t = metrics["baseline"], metrics["tiered"]
    acc_up = (t["supported_citation_accuracy"] is not None
              and b["supported_citation_accuracy"] is not None
              and t["supported_citation_accuracy"]
              > b["supported_citation_accuracy"])
    tok_down = t["mean_context_words"] < b["mean_context_words"]
    guard_drop = (
        t["abstention_correctness"] is not None
        and b["abstention_correctness"] is not None
        and t["abstention_correctness"] < b["abstention_correctness"])
    keep = acc_up and tok_down
    return {
        "acc_strictly_up": acc_up, "tokens_strictly_down": tok_down,
        "verdict": "KEEP-L2" if keep else "DELETE-L2",
        "guard_abstention_drop": bool(guard_drop),
        "rule": "KEEP only if accuracy strictly up AND context words "
                "strictly down; ties fail; abstention drop is a "
                "reported defect",
    }


def run(corpus_seed=SEED):
    t0 = time.time()
    corpus = generate_corpus(corpus_seed)
    cases = generate_cases(corpus)
    rows = {}
    for arm, builder in (("baseline", build_baseline_context),
                         ("tiered", build_tiered_context)):
        arm_rows = []
        for case in cases:
            ctx = builder(case["q"], corpus)
            ans = shared_answer(case["q"], ctx["context"])
            row = grade_case(case, ans, ctx, corpus)
            row["context_sha"] = _sha12(ctx["context"])
            arm_rows.append(row)
        rows[arm] = arm_rows

    def aggregate(arm_rows):
        ans_rows = [r for r in arm_rows if r["answerable"]]
        una = [r for r in arm_rows if not r["answerable"]]
        sup = [r["supported"] for r in ans_rows]
        cor = [bool(r["correct"]) for r in ans_rows]
        gic = [bool(r["gold_in_context"]) for r in ans_rows]
        return {
            "n_cases": len(arm_rows),
            "n_answerable": len(ans_rows),
            "supported_citation_accuracy":
                round(sum(sup) / len(sup), 4) if sup else None,
            "answer_correctness":
                round(sum(cor) / len(cor), 4) if cor else None,
            "gold_in_context_rate":
                round(sum(gic) / len(gic), 4) if gic else None,
            "abstention_correctness":
                round(sum(r["abstained"] for r in una) / len(una), 4)
                if una else None,
            "mean_context_words":
                round(sum(r["context_words"] for r in arm_rows)
                      / len(arm_rows), 2),
            "n_fabricated_citations":
                sum(len(r["fabricated"]) for r in arm_rows),
            "n_unread_citations":
                sum(len(r["unread"]) for r in arm_rows),
        }

    metrics = {arm: aggregate(arm_rows) for arm, arm_rows in
               rows.items()}
    decision = decide(metrics)
    wall = time.time() - t0
    by_type = {}
    for arm in rows:
        types = sorted({r["type"] for r in rows[arm]})
        for ty in types:
            sub = [r for r in rows[arm] if r["type"] == ty]
            key = (arm, ty)
            ansr = [r for r in sub if r["answerable"]]
            by_type[f"{arm}/{ty}"] = {
                "n": len(sub),
                "correct": round(
                    sum(bool(r["correct"]) for r in ansr)
                    / len(ansr), 4) if ansr else None,
                "abstained": round(
                    sum(r["abstained"] for r in sub) / len(sub), 4),
                "mean_words": round(
                    sum(r["context_words"] for r in sub) / len(sub), 1),
            }
    return {
        "protocol_id": PROTOCOL_ID,
        "predeclared": {
            "seed": SEED, "n_ventures": N_VENTURES,
            "trunc_chars": TRUNC_CHARS, "topk_files": TOPK_FILES,
            "topk_chunks": TOPK_CHUNKS, "window_n": WINDOW_N,
            "digest_units": DIGEST_UNITS,
            "digest_max_lines": DIGEST_MAX_LINES,
            "abstain_overlap": ABSTAIN_OVERLAP,
            "cpu_hour_cap": 2.0,
        },
        "evidence": "measured",
        "corpus_status": "synthetic fixture — measures memory "
                         "machinery, not real-world retrieval",
        "notes": [
            "gold_in_context_rate is the memory-layer decomposition: "
            "whether the gold event was even inside the arm's context, "
            "separating memory quality from shared-answerer quality.",
            "the original eval/multi_doc_eval.py fixture (3 questions, "
            "recall-only, no citations or token metric) cannot express "
            "the X1 decision rule; this corpus follows its "
            "synthetic-fixture tradition at venture-ledger scale.",
            "shared-answerer limitations (both arms, parity): lexical "
            "extraction cannot resolve 'latest' — temporal questions "
            "fail even when the gold event is in context — and "
            "non-outcome-phrased questions about unrecorded metrics "
            "can match draft lines.",
        ],
        "n_cases": len(cases),
        "case_types": sorted({c["type"] for c in cases}),
        "metrics": metrics,
        "by_type": by_type,
        "decision": decision,
        "wall_seconds": round(wall, 2),
        "rows": rows,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
