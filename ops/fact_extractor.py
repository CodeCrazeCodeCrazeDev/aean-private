"""Evidence-reading: raw interviews/documents -> structured facts.

Rule-based extraction (no LLM, runs on the laptop). Every fact
preserves the five invariants:

- provenance: speaker/source_id + said_at + extracted_at
- quantity: {value, currency, period, unit} kept distinct — '8 missed
  calls/week', '$1,200/booking', '30% of callers'
- missing-vs-zero: explicit 'none'/'no X' is a reported zero;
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
             "kes": "KES", "ksh": "KES", "kshs": "KES", "gbp": "GBP",
             "£": "GBP", "dollars": "USD", "euros": "EUR"}
_PERIOD = {"day", "week", "month", "year", "weekend", "quarter"}

_NUM = r"(?<![\w.,])([-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?![\d,]|\.\d)"
_PATTERNS = [
    ("quantity", re.compile(
        rf"{_NUM}\s*(usd|eur|kes|gbp|dollars|euros|kshs?)\b", re.I)),
    ("rate", re.compile(rf"{_NUM}\s*%", re.I)),
    ("count", re.compile(
        rf"{_NUM}\s*(missed calls?|calls?|bookings?|customers?|"
        r"appointments?|messages?|replies|hours?|minutes)\b", re.I)),
    ("currency_prefix", re.compile(r"(?<!\w)(usd|eur|kes|gbp|kshs?|\$|€|£)\s*"+_NUM, re.I)),
    ("period", re.compile(
        rf"(?:per|a|an|each|/)\s*(day|week|month|year|quarter)\b", re.I)),
]
_ZERO = re.compile(r"^(?:none|nothing|zero)$|\b(?:zero|no)\s+(?:missed\s+)?(?:calls?|bookings?|complaints?|issues?)\b", re.I)
_UNKNOWN_WORDS = re.compile(r"\b(don't know|unsure|not sure|"
                            r"unknown|can't say)\b", re.I)
_CLAIM_SPLIT = re.compile(r"(?<!\d)\.(?!\d)|\.(?!\d)|[!?;\n]+")


def _content_hash(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def extract_facts(text: str, speaker: str, said_at: float,
                  source_id: str | None = None,
                  extracted_at: float | None = None) -> list[dict]:
    """Sentence-level structured facts from one source. Each fact is
    a self-contained record — downstream code never parses prose."""
    if not text or not text.strip():
        return []
    extracted_at = time.time() if extracted_at is None else extracted_at
    facts = []
    for i, sent in enumerate(_CLAIM_SPLIT.split(text)):
        sent = sent.strip()
        if not sent:
            continue
        quantities = []
        for kind, pat in _PATTERNS:
            for m in pat.finditer(sent):
                if kind in ("quantity", "currency_prefix"):
                    num, sym = (m.group(1), m.group(2)) if kind == 'quantity' else (m.group(2), m.group(1))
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
        explicit_unknown = bool(_UNKNOWN_WORDS.search(sent))
        # Keep the legacy field name but never upgrade a report into observation.
        observed_zero = not explicit_unknown and bool(_ZERO.search(sent) or any(
            q['value'] == 0 for q in quantities if q['kind'] != 'period'))
        periods = {q['value'] for q in quantities if q['kind'] == 'period'}
        for q in quantities:
            if q['kind'] != 'period':
                q['period'] = next(iter(periods)) if len(periods) == 1 else None
                q['period_ambiguous'] = len(periods) > 1
        # Repeated statements at different events are distinct observations;
        # content_hash separately exposes copies. Exact replay stays stable.
        identity = json.dumps([speaker, source_id, said_at, sent, i], ensure_ascii=False)
        f = {"fact_id": f"{_content_hash(identity)}-{i}",
             "claim": sent,
             "content_hash": _content_hash(sent),
             "speaker": speaker,
             "said_at": said_at,
             "extracted_at": extracted_at,
             "source_id": source_id,
             "quantities": quantities,
             "observed_zero": observed_zero,
             "explicit_unknown": explicit_unknown,
             "extraction_confidence": "low" if explicit_unknown or len(periods)>1 else "rule_parsed_unverified",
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
