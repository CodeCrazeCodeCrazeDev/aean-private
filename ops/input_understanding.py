"""Input-understanding items 5-9: ambiguity questions, date
resolution, entity matching, table parsing, multilingual flags.

Rule-based, local, honest about coverage — these handle the common
forms, not all language."""

import re
import unicodedata
from datetime import datetime, timedelta, timezone


# 5. ambiguity -> one focused question -----------------------------
def ambiguity_question(text: str, options: dict) -> dict | None:
    """If two readings of the same input would change the decision,
    return ONE focused question. options maps reading->decision."""
    if len(options) <= 1:
        return None
    decisions = set(options.values())
    if len(decisions) <= 1:
        return None
    return {"question": f"Which did you mean: "
            + " or ".join(sorted(options)) + "?",
            "why": "readings lead to different decisions",
            "options": sorted(options)}


# 6. date resolution against the recorded date ---------------------
_DAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
         "friday": 4, "saturday": 5, "sunday": 6}

def resolve_relative_date(text: str, known_at: datetime,
                          tz=timezone.utc) -> dict | None:
    """'last Friday'/'this Monday'/'yesterday' resolved against the
    RECORDED date, not 'now' — the same expression must resolve the
    same way when replayed later."""
    t = text.lower()
    if known_at.tzinfo is None or known_at.utcoffset() is None:
        raise ValueError('known_at needs a recorded timezone; do not infer the laptop timezone')
    known_at = known_at.astimezone(tz)
    for word, d in _DAYS.items():
        if f"last {word}" in t:
            delta = (known_at.weekday() - d) % 7 or 7
            return {"resolved": (known_at - timedelta(days=delta)).date().isoformat(),
                    "basis": "recorded known_at", "expr": f"last {word}"}
        if f"this {word}" in t:
            # 'this' means the current ISO week, including earlier days.
            delta = d - known_at.weekday()
            return {"resolved": (known_at + timedelta(days=delta)).date().isoformat(),
                    "basis": "recorded known_at", "expr": f"this {word}"}
    if "yesterday" in t:
        return {"resolved": (known_at - timedelta(days=1)).date().isoformat(),
                "basis": "recorded known_at", "expr": "yesterday"}
    return None


# 7. entity matching -----------------------------------------------
def match_entities(mentions: list[str],
                   registry: dict[str, dict]) -> list[dict]:
    """Match a mention to a registered entity (owner/customer/
    business/product) by normalized name; 'Acme Plumbing' and
    'acme plumbing' match, 'Acme' alone flags as ambiguous."""
    def norm(s):
        s = unicodedata.normalize('NFKC', s).casefold()
        return ' '.join(re.sub(r'[^\w\s]', ' ', s).split())
    out = []
    for m in mentions:
        nm = norm(m)
        exact = [e for name, e in registry.items() if nm and norm(name) == nm]
        partial = [e for name, e in registry.items()
                   if nm and (' '+nm+' ') in (' '+norm(name)+' ') and norm(name) != nm]
        out.append({"mention": m,
                    "match": exact[0] if len(exact) == 1 else None,
                    "ambiguous": len(exact)>1 or (not exact and bool(partial)),
                    "candidates": [c["id"] for c in (exact if len(exact)>1 else partial)]
                    if len(exact)!=1 else []})
    return out


# 8. table understanding -------------------------------------------
def parse_markdown_table(text: str) -> dict:
    """Preserve heading->row->value->footnote relationships; a cell
    keeps its column header, never just a bare number."""
    # Consume one contiguous table; never silently merge different sections.
    lines = []
    for line in text.splitlines():
        if line.strip().startswith('|'):
            lines.append(line.strip())
        elif lines:
            break
    if len(lines) < 2:
        return {"headers": [], "rows": [], "footnotes": []}
    def cells(line):
        return [c.strip().replace(r'\|','|') for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]
    headers = cells(lines[0])
    separators = cells(lines[1])
    errors = []
    if len(headers)!=len(set(headers)) or any(not h for h in headers):
        errors.append('duplicate or empty headers; clarify before using values')
    if len(separators)!=len(headers) or any(not re.fullmatch(r':?-{3,}:?',s) for s in separators):
        errors.append('invalid table separator')
    rows = []
    if not errors:
        for number, ln in enumerate(lines[2:], 3):
            values = cells(ln)
            if len(values)!=len(headers):
                errors.append(f'row {number}: expected {len(headers)} cells, got {len(values)}')
            else:
                rows.append(dict(zip(headers, values)))
    definitions = dict(re.findall(r'^\[\^([^\]]+)\]:\s*(.+)$',text,re.M))
    foots = list(dict.fromkeys(re.findall(r'\[\^([^\]]+)\]', '\n'.join(lines))))
    return {"headers": headers, "rows": rows,
            "footnotes": foots, 'footnote_definitions': definitions,
            'errors': errors, 'usable': not errors,
            "n_rows": len(rows)}


# 9. multilingual input flagging -----------------------------------
_SW = {"na", "ya", "kwa", "sasa", "sana", "biashara", "wateja",
       "pesa", "wiki", "mteja", "bei", "malipo", "soko"}
_EN = {'i','we','my','the','calls','customers','per','week','cost','booking',
       'bookings','miss','missed','price','business','pay','owner','and','is'}

def language_profile(text: str) -> dict:
    """Flag English / Kiswahili / mixed so a downstream step knows
    extraction confidence differs — not a translator."""
    toks = set(re.findall(r"[a-zA-Z']+", text.lower()))
    sw = len(toks & _SW)
    frac = sw / max(len(toks), 1)
    en = len(toks & _EN)
    lang = 'mixed' if sw and en else 'kiswahili' if sw else 'english' if en else 'unknown'
    return {"language": lang, "sw_hits": sw, "tokens": len(toks),
            'method': 'small vocabulary heuristic; not translation or fluency evaluation',
            "extraction_confidence": "low" if lang != "english"
            else "normal"}


# 11. claim-level evidence link ------------------------------------
def link_claim_to_passage(claim: str, passages: dict[str, str]) -> dict:
    """Connect a claim to its best supporting passage by token
    overlap — a LINK for review, not asserted entailment."""
    ct = set(claim.lower().split())
    scored = sorted(
        passages.items(),
        key=lambda kv: -len(ct & set(kv[1].lower().split())))
    if not scored:
        return {"claim": claim, "passage_id": None, "support": "none"}
    pid, p = scored[0]
    overlap = len(ct & set(p.lower().split())) / max(len(ct), 1)
    return {"claim": claim, "passage_id": pid,
            "overlap": round(overlap, 3),
            "support": ("linked" if overlap >= 0.4 else
                        "weak_link_needs_review")}
