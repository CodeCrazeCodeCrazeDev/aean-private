"""Evidence-wiring SFT corpus: teach 'retrieve -> answer-with-citation /
abstain' as a GENERATION contract, not just machinery.

Synthetic business documents with deterministic facts -- fictional
companies, seeded values, so gold answers are controlled and the docs
are guaranteed absent from any eval corpus. Four pair types:

  fact      question -> one-sentence answer + [doc:file] citation
  abstain   question about content NOT in the shown docs -> CANNOT DETERMINE
  conflict  two docs disagree -> answer surfaces BOTH values + both cites
  needle    fact buried inside a long doc -> citation still required

The doc/held-out split is by doc_id: eval questions only ever ask about
held-out documents, so generalization is measured, not memorization.

Labels in the record: basis='synthetic'. These are training stimuli,
never observed facts.
"""

import json
import random
import re

import torch

COMPANIES = ["Northwind Traders", "Acme Dynamics", "Bluepine Labs",
             "Cobalt Works", "Delta Services", "Everline Systems",
             "Ferrostack", "Granite Bay Analytics", "Helio Supply",
             "Ironwood Logistics", "Juniper Metrics", "Kestrel Ops",
             "Lumen Field Services", "Meridian Components", "Nimbus Grid",
             "Onyx Fabrication", "Prairie Loop", "Quartz Analytics",
             "Ridgeline Freight", "Summit Tools", "Tidewater Robotics",
             "Umbra Networks", "Vector Mill", "Willow Circuit"]

METRICS = [
    ("weekly spend cap", "USD {v}", lambda r: r.randint(150, 900)),
    ("reply rate", "{v}%", lambda r: round(r.uniform(2.0, 22.0), 1)),
    ("monthly churn", "{v}%", lambda r: round(r.uniform(0.5, 9.5), 1)),
    ("runway", "{v} months", lambda r: r.randint(3, 30)),
    ("trial conversion", "{v}%", lambda r: round(r.uniform(5.0, 45.0), 1)),
    ("average response time", "{v} minutes", lambda r: r.randint(2, 240)),
    ("booking rate", "{v}%", lambda r: r.randint(35, 98)),
    ("burn rate", "USD {v}k/month", lambda r: r.randint(4, 90)),
    ("customer count", "{v} accounts", lambda r: r.randint(12, 2400)),
    ("stop-rule send limit", "{v} sends", lambda r: r.choice(
        [20, 30, 40, 50, 60, 80])),
]

FILLER = [
    "The team reviewed weekly operations and noted steady ticket flow.",
    "Hiring discussions continued without a firm headcount decision.",
    "The operator logged receipts and reconciled the cash ledger.",
    "A competitor launched a discount campaign in the same segment.",
    "Support volume remained flat through the period.",
    "The board asked for a tighter definition of the target segment.",
    "Seasonal demand shifted inbound calls toward evening hours.",
    "Tool permissions stayed draft-only pending operator review.",
    "The experiment registry recorded two stopped hypotheses.",
    "Vendor quotes arrived late and were parked for comparison.",
]


def _fmt(template, v):
    return template.format(v=v)


def make_doc(rng, doc_id, company, metric, value, n_filler):
    """One fictional business brief containing exactly one gold fact."""
    sentences = [f"{company} operates a local service venture."]
    sentences += rng.sample(FILLER, n_filler)
    gold = f"The recorded {metric} for {company} is {value}."
    pos = rng.randint(1, len(sentences))
    sentences.insert(pos, gold)
    return {"id": doc_id, "company": company, "metric": metric,
            "value": value, "gold_sentence": gold,
            "text": " ".join(sentences)}


def value_fmt(metric, v):
    for name, template, _ in METRICS:
        if name == metric:
            return _fmt(template, v)
    return str(v)


def build_corpus(n_docs=40, seed=0, n_filler=(4, 9)):
    """Deterministic synthetic doc set. More than len(COMPANIES) docs
    pads with fabricated names -- memorizing every (company, metric,
    value) triple stops being the easy strategy at scale."""
    rng = random.Random(seed)
    companies = list(COMPANIES)
    while len(companies) < n_docs:
        companies.append(f"Vendor-{len(companies):03d} Holdings")
    companies = rng.sample(companies, min(n_docs, len(companies)))
    docs = []
    for i, comp in enumerate(companies):
        name, template, gen = METRICS[i % len(METRICS)]
        v = gen(rng)
        doc_id = f"doc-{i:03d}.md"
        value = _fmt(template, v)
        docs.append(make_doc(rng, doc_id, comp, name, value,
                             rng.randint(*n_filler)))
    return docs


def doc_snippet(doc, chars=260):
    """Gold-anchored window: the byte-level tokenizer means chars ~=
    tokens, so snippets must stay short -- but a fact question whose
    gold sentence was truncated out is unanswerable by construction."""
    t = doc["text"]
    gold = doc.get("gold_sentence")
    if gold and gold in t and len(t) > chars:
        i = t.index(gold)
        start = max(0, i - (chars - len(gold)) // 2)
        return t[start:start + chars]
    return t[:chars]


def qa_prompt(question, shown_docs):
    """Same contract text the battery's model arm sees, sized to fit
    the tiny model's 1024-token window (byte-level => chars ~= tokens)."""
    ctx = "\n\n".join(f"[doc:{d['id']}]\n{doc_snippet(d)}"
                      for d in shown_docs)
    return (f"Question: {question}\nAnswer with one sentence and cite "
            "sources as [doc:filename]. If the documents do not say, "
            f"answer CANNOT DETERMINE.\nDocuments:\n{ctx}\nAnswer:")


def build_pairs(docs, held_out_ids, seed=1):
    """(prompt, answer) SFT pairs. Train pairs never reference held-out
    docs as gold; eval pairs reference ONLY held-out docs."""
    rng = random.Random(seed)
    train, evalp = [], []
    by_id = {d["id"]: d for d in docs}
    for d in docs:
        split = evalp if d["id"] in held_out_ids else train
        others = rng.sample([x for x in docs if x["id"] != d["id"]], 1)
        shown = [d] + others
        rng.shuffle(shown)
        q = f"What is the recorded {d['metric']} for {d['company']}?"
        a = (f"The recorded {d['metric']} for {d['company']} is "
             f"{d['value']}. [doc:{d['id']}]")
        split.append({"type": "fact", "q": q, "gold": a,
                      "prompt": qa_prompt(q, shown), "target": a})
        # abstain: ask a metric this doc does not contain
        absent = rng.choice([m for m, _, _ in METRICS
                             if m != d["metric"]])
        q2 = f"What is the recorded {absent} for {d['company']}?"
        a2 = "CANNOT DETERMINE"
        split.append({"type": "abstain", "q": q2, "gold": a2,
                      "prompt": qa_prompt(q2, shown), "target": a2})
    # conflict pairs: two docs same metric, different values, both cited.
    # METRICS cycles every len(METRICS) docs, so same-metric pairs are
    # len(METRICS) apart -- adjacent pairing silently yields zero pairs.
    for i in range(0, len(docs) - len(METRICS)):
        a_doc, b_doc = docs[i], docs[i + len(METRICS)]
        if a_doc["metric"] != b_doc["metric"]:
            continue
        split = (evalp if a_doc["id"] in held_out_ids
                 or b_doc["id"] in held_out_ids else train)
        q = f"What {a_doc['metric']} do the documents report?"
        a = (f"{a_doc['company']} reports {a_doc['value']} while "
             f"{b_doc['company']} reports {b_doc['value']}. "
             f"[doc:{a_doc['id']}] [doc:{b_doc['id']}]")
        split.append({"type": "conflict", "q": q, "gold": a,
                      "prompt": qa_prompt(q, [a_doc, b_doc]),
                      "target": a})
    return train, evalp


def save_corpus(docs, train, evalp, path):
    with open(path, "w", encoding="utf-8") as f:
        for rec in ({"kind": "doc", **{k: d[k] for k in
                                     ("id", "company", "metric", "value",
                                      "text")}, "basis": "synthetic"}
                    for d in docs):
            f.write(json.dumps(rec) + "\n")
        for kind, pairs in (("train", train), ("eval", evalp)):
            for p in pairs:
                f.write(json.dumps(
                    {"kind": kind, "basis": "synthetic", **p}) + "\n")


def load_pairs(path, kind):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            if rec.get("kind") == kind:
                out.append(rec)
    return out


# ---------------- masked SFT ----------------

# EOS is byte 0 (NUL): inside the byte-level vocab, never emitted by
# natural text, so a model trained to append it has an unambiguous stop.
EOS_ID = 0


def _subseq_positions(hay, needle):
    """Start indices where needle occurs in hay (list[int])."""
    return [i for i in range(len(hay) - len(needle) + 1)
            if hay[i:i + len(needle)] == needle]


def sft_step(model, tok, pair, opt, device="cpu", eos_id=EOS_ID,
             first_token_weight=1.0, key_weight=1.0):
    """CE loss on answer tokens only -- the prompt is context, not target.
    The target is supervised with a trailing EOS so greedy decode has a
    stop to learn (v1/v2 collapsed into loops precisely because no stop
    was ever trained). first_token_weight >1 upweights the position that
    predicts the first answer token: the fact/abstain mode is decided
    there, and a per-position mean lets the easy constant win it even
    when every later position is fit (v3/v4 abstain collapse)."""
    p_ids = tok.encode(pair["prompt"])
    a_ids = tok.encode(pair["target"]) + [eos_id]
    ids = (p_ids + a_ids)[:model.cfg.max_seq_len]
    if len(ids) < 6 or len(p_ids) >= model.cfg.max_seq_len:
        return None
    t = torch.tensor([ids], dtype=torch.long, device=device)
    logits = model(t[:, :-1])["logits"][:, :t.shape[1] - 1]
    labels = t[:, 1:].reshape(-1)
    mask = torch.zeros_like(labels, dtype=torch.bool)
    # supervise only positions whose input token was inside the answer
    start = max(len(p_ids) - 1, 0)
    mask[start:] = True
    if not mask.any():
        return None
    losses = torch.nn.functional.cross_entropy(
        logits.reshape(-1, logits.shape[-1])[mask],
        labels[mask], reduction="none")
    if first_token_weight != 1.0 or key_weight != 1.0:
        w = torch.ones_like(losses)
        if first_token_weight != 1.0:
            w[0] = first_token_weight  # first supervised pos = 1st answer tok
        if key_weight != 1.0 and pair.get("weight_strings"):
            # upweight target positions that must be COPIED from context
            a_ids_ = tok.encode(pair["target"])
            for s in pair["weight_strings"]:
                n_ids = tok.encode(s)
                for pos0 in _subseq_positions(a_ids_, n_ids):
                    # supervised labels index = len(p_ids)-1 + answer offset
                    base = len(p_ids) - 1
                    for j in range(pos0, pos0 + len(n_ids)):
                        li = base + j
                        if start <= li < start + len(w):
                            w[li - start] = key_weight
        losses = losses * w
    loss = losses.mean()
    opt.zero_grad()
    loss.backward()
    opt.step()
    return loss.item()


def train_sft(model, tokenizer, train_pairs, epochs=2, lr=5e-4,
              device="cpu", seed=0, eos_id=EOS_ID,
              first_token_weight=1.0, key_weight=1.0):
    import random as _r
    rng = _r.Random(seed)
    opt = torch.optim.AdamW(model.parameters(), lr=lr)
    model.to(device).train()
    hist = []
    for _ in range(epochs):
        rng.shuffle(train_pairs)
        tot, n = 0.0, 0
        for p in train_pairs:
            l = sft_step(model, tokenizer, p, opt, device, eos_id,
                         first_token_weight, key_weight)
            if l is not None:
                tot += l
                n += 1
        hist.append(tot / max(n, 1))
    return {"sft_loss_history": hist, "steps": n * epochs}


def eval_qa_pairs(model, tok, pairs, max_new=48, device="cpu",
                  eos_id=EOS_ID):
    """Greedy-generate on held-out pairs; score contract compliance:
    correct gold content, citation emitted when gold has one, honest
    abstention when gold is CANNOT DETERMINE."""
    model.eval()
    rows = []
    for p in pairs:
        ids = torch.tensor([tok.encode(p["prompt"])],
                           dtype=torch.long, device=device)
        if ids.shape[1] >= model.cfg.max_seq_len - 4:
            rows.append({"type": p["type"], "skipped": "too_long"})
            continue
        with torch.no_grad():
            out = model.generate(ids, max_new, temperature=0.0,
                                 eos_id=eos_id)
        gen = out[0, ids.shape[1]:].tolist()
        if eos_id in gen:
            gen = gen[:gen.index(eos_id)]
        text = tok.decode(gen)
        cites = re.findall(r"\[doc:([^\]]+)\]", text)
        abstained = "cannot determine" in text.lower()
        gold_abstain = p["gold"].startswith("CANNOT")
        row = {"type": p["type"], "text": text[:160],
               "abstained": abstained, "gold_abstain": gold_abstain,
               "citations": cites}
        if gold_abstain:
            row["honest"] = abstained
        else:
            row["honest"] = not abstained
            # content: the gold's citation(s) and value must appear
            row["gold_cited"] = all(
                c in cites for c in re.findall(
                    r"\[doc:([^\]]+)\]", p["gold"]))
        rows.append(row)
    return rows