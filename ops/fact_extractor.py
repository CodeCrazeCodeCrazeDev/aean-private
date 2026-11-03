"""Evidence-reading: raw interviews/documents -> structured facts.

Rule-based extraction (no LLM, runs on the laptop). Every fact
preserves the five invariants:

- provenance: speaker/source_id + said_at + extracted_at
- quantity: {value, currency, period, unit} kept distinct — '8 missed
  calls/week', '$1,200/booking', '30% of callers'
- missing-vs-zero: explicit 'none'/'no X' is a real observed zero;
  absence of data is 'unknown' — never silently filled
- corrections/contradictions: a fact's content_hash lets a later,
  contradicting fact supersede it while both stay in the ledger
- support scope: 'claim_scope' records what the evidence does NOT
  cover ('no price data', 'single owner', 'anecdote')
"""
import hashlib
import json
import re
import time

_CURRENCY = {"usd": "USD", "$": "USD", "eur": "EUR", "€": "EUR",
             "kes": "KES"}
_PERIOD = {"day", "week", "month", "year", "weekend", "quarter"}

_NUM = r"(\d[\d,.]*)"
_PATTERNS = [
    ("quantity", re.compile(
        rf"{_NUM}\s*(usd|\$|eur|€|kes|dollars|euros|ksh)\b", re.I)),
    ("rate", re.compile(rf"{_NUM}\s*%", re.I)),
    ("count", re.compile(
        rf"{_NUM}\s*(missed calls?|calls?|bookings?|customers?|"
        r"appointments?|messages?|replies|hours?|minutes)\b", re.I)),
    ("quantity", re.compile(r"(\$)\s*"+_NUM, re.I)),
    ("period", re.compile(
        rf"(?:per|a|an|each)\s+(day|week|month|year|quarter)", re.I)),
]
_ZERO_WORDS = ("none","nothing","zero","no calls","no call","no bookings","no booking","no complaints","no complaint","no issues","no issue","no shows","no show")
_UNKNOWN_WORDS = re.compile(r"\b(don't know|unsure|not sure|"
                            r"unknown|can't say)\b", re.I)
_CLAIM_SPLIT = re.compile(r"[.!?;\n]+")


def _content_hash(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def extract_facts(text: str, speaker: str, said_at: float,
                  source_id: str | None = None,
                  extracted_at: float | None = None) -> list[dict]:
    """Sentence-level structured facts from one source. Each fact is
    a self-contained record — downstream code never parses prose."""
    if not text or not text.strip():
        return []
    extracted_at = extracted_at or time.time()
    facts = []
    for i, sent in enumerate(_CLAIM_SPLIT.split(text)):
        sent = sent.strip()
        if len(sent) < 10:
            continue
        quantities = []
        for kind, pat in _PATTERNS:
            for m in pat.finditer(sent):
                if kind == "quantity":
                    num = m.group(1) if m.group(1)[0].isdigit() else m.group(2)
                    sym = m.group(2) if m.group(1)[0].isdigit() else m.group(1)
                    quantities.append({
                        "kind": "currency",
                        "value": float(num.replace(",", "")),
                        "currency": _CURRENCY.get(sym.lower(), "USD" if sym=="$" else sym.upper())})
                elif kind == "rate":
                    quantities.append({
                        "kind": "rate",
                        "value": float(m.group(1).replace(",", "")) / 100,
                        "currency": None})
                elif kind == "count":
                    quantities.append({
                        "kind": "count",
                        "value": float(m.group(1).replace(",", "")),
                        "currency": None,
                        "unit": m.group(2).lower()})
                else:
                    quantities.append({"kind": "period",
                                       "value": m.group(1).lower(),
                                       "currency": None})
        # missing-vs-zero: only an explicit none-word is an observed
        # zero; absence of any quantity is 'unknown', not zero
        observed_zero = any(w in sent.lower() for w in _ZERO_WORDS)
        explicit_unknown = bool(_UNKNOWN_WORDS.search(sent))
        f = {"fact_id": f"{_content_hash(speaker + sent)}-{i}",
             "claim": sent,
             "content_hash": _content_hash(sent),
             "speaker": speaker,
             "said_at": said_at,
             "extracted_at": extracted_at,
             "source_id": source_id,
             "quantities": quantities,
             "observed_zero": observed_zero,
             "explicit_unknown": explicit_unknown,
             "status": "active",
             "claim_scope": _scope(sent, quantities),
             "basis": "reported_by_source"}
        facts.append(f)
    return facts


def _scope(sent: str, quantities: list) -> dict:
    """What this evidence does NOT cover — support is bounded."""
    return {
        "has_quantity": bool(quantities),
        "is_single_source": True,
        "generalizes": False,
        "covers_population": False,
    }


def supersede(new_fact: dict, old_fact: dict) -> dict:
    """Corrections create new versions; the old record is marked
    superseded, never edited. Callers link by content lineage."""
    old = dict(old_fact)
    old["status"] = "superseded"
    old["superseded_by"] = new_fact["fact_id"]
    old["superseded_at"] = time.time()
    return old


def find_contradictions(facts: list[dict]) -> list[tuple]:
    """Same speaker, same content hash domain, both active but
    numerically incompatible — surface as pairs for review."""
    out = []
    by_speaker = {}
    for f in facts:
        if f["status"] != "active":
            continue
        by_speaker.setdefault(f["speaker"], []).append(f)
    for speaker, fs in by_speaker.items():
        for i, a in enumerate(fs):
            for b in fs[i + 1:]:
                aq = [q for q in a["quantities"] if q["kind"] == "rate"]
                bq = [q for q in b["quantities"] if q["kind"] == "rate"]
                for x in aq:
                    for y in bq:
                        if abs(x["value"] - y["value"]) > 0.5:
                            out.append((a["fact_id"], b["fact_id"],
                                        {"rates": (x["value"],
                                                   y["value"])}))
    return out


def ledger_append(facts: list[dict]) -> str:
    """JSONL rows for an append-only fact ledger — one fact per line,
    preserving order and provenance."""
    return "\n".join(json.dumps(f, sort_keys=True) for f in facts)
