"""PII redaction for model calls (redact-v1).

Two layers, always applied before a prompt may leave the machine
(and by default before local calls too):

1. contact-book aware — a known address is replaced by its ledger
   alias ``<contact-007>`` so the model sees the same pseudonymous
   reference the ledger uses; a known *name* becomes ``[NAME-n]``.
2. pattern layer — unknown emails ``[EMAIL-n]``, phone-ish runs
   ``[PHONE-n]``, URL query strings ``[URLQ-n]``.

Every replacement lands in a restore map; ``restore`` exists for the
rare path that must re-render operator-side text — the remote call
path deliberately never calls it, so what leaves is exactly what the
scrub produced.
"""
from __future__ import annotations

import re

EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
URLQ_RE = re.compile(r"https?://[^\s]+\?[^\s]+")
# ISO-ish dates match the phone pattern shape but are not phone
# numbers -- scrubbing them mangled every dated prompt
_DATE_RE = re.compile(r"\d{4}-\d{1,2}-\d{1,2}")


class Redactor:
    def __init__(self, contact_book=None):
        self.book = contact_book
        self.map: dict[str, str] = {}
        self._counter = 0

    def _token(self, kind: str, original: str) -> str:
        self._counter += 1
        tok = f"[{kind}-{self._counter}]"
        self.map[tok] = original
        return tok

    def scrub(self, text: str) -> tuple[str, dict]:
        out = text or ""
        # layer 1: known contacts -> ledger aliases (already safe)
        if self.book is not None:
            for c in self.book.list(unmask=True):
                em, name = c["email"], c.get("name")
                if em and em.lower() in out.lower():
                    out = re.sub(re.escape(em), f"<{c['alias']}>",
                                 out, flags=re.I)
                if name and len(name) > 2:
                    out = re.sub(r"\b" + re.escape(name) + r"\b",
                                 self._token("NAME", name), out,
                                 flags=re.I)
        # layer 2: patterns
        out = URLQ_RE.sub(lambda m: self._token("URLQ", m.group(0)),
                          out)
        out = EMAIL_RE.sub(
            lambda m: (m.group(0) if m.group(0).startswith("<")
                       else self._token("EMAIL", m.group(0))), out)
        out = PHONE_RE.sub(
            lambda m: (m.group(0) if _DATE_RE.fullmatch(m.group(0))
                       else self._token("PHONE", m.group(0))), out)
        return out, dict(self.map)

    @staticmethod
    def restore(text: str, restore_map: dict) -> str:
        for tok, orig in restore_map.items():
            text = text.replace(tok, orig)
        return text
