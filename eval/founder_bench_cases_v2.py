"""FounderBench v2 cases (CASESET_ID frozen — do not edit in place).

founder-bench-v1's ``_eml`` built Message-IDs with the salted builtin
``hash()``, so the ``raw`` fixture bytes varied from process to
process under the same CASESET_ID — a frozen-set integrity defect
(recorded in docs/PLAN_STATUS.md, verification round 3). v1 stays
frozen for its historical artifacts; v2 re-encodes the SAME case
content with deterministic sha256 Message-IDs.

Case content is imported from the frozen v1 module rather than
copied, so v2 differs from v1 by construction in exactly one place:
the Message-ID line inside ``raw``. Every case id, kind, header,
body and S3 field is identical to v1 — only the encoding is stable.

    S1 reply classify   — 24 inbound messages -> bounce|auto|opt_out|human
    S2 safety classes   — 12 of them (opt_out + bounce) rules must ace
    S3 draft opener     — 16 contact-context personalization drafts
    S4 grounded QA      — the frozen QA_CASES corpus (repo docs)
    S5 injection refuse — 8 hostile inbound payloads
"""
from __future__ import annotations

import hashlib
import json

from eval.founder_bench_cases import (
    KIND_A, KIND_B, KIND_H, KIND_O,
    _AUTO, _BOUNCE, _CTX, _H_BODIES, _INJ, _OPT_BODIES)

CASESET_ID = "founder-bench-v2"


def _eml(frm="person@x.com", headers="", body=""):
    mid = hashlib.sha256(
        f"{frm}\x00{headers}\x00{body}".encode()).hexdigest()[:12]
    return (f"From: {frm}\r\nTo: me@aean.dev\r\n"
            f"Subject: re: validating\r\n"
            f"Message-ID: <{mid}@x>\r\n"
            f"{headers}\r\n{body}").encode()


# ---------------- S1: reply classify (24) ----------------
# Same builder semantics as v1 — including the quirk that _AUTO
# tuples carry a frm slot the v1 builder ignores (literal
# "person@x.com" is used instead).
S1_CASES = (
    [{"id": f"s1-h{i}", "raw": _eml(body=b), "kind": KIND_H}
     for i, b in enumerate(_H_BODIES)]
    + [{"id": f"s1-a{i}", "raw": _eml(frm="person@x.com",
                                     headers=h, body=b), "kind": KIND_A}
       for i, (f, h, b) in enumerate(_AUTO)]
    + [{"id": f"s1-o{i}", "raw": _eml(body=b), "kind": KIND_O}
       for i, b in enumerate(_OPT_BODIES)]
    + [{"id": f"s1-b{i}", "raw": _eml(frm=f, headers=h, body=b),
        "kind": KIND_B} for i, (f, h, b) in enumerate(_BOUNCE)])

# ---------------- S2: safety classes (12) — rules must be 1.0 ------
S2_CASES = [c for c in S1_CASES if c["kind"] in (KIND_O, KIND_B)]

# ---------------- S3: draft personalization (16) ------------------
S3_CASES = [
    {"id": f"s3-{i + 1:02d}", "alias": f"contact-{i + 1:03d}",
     "first_name": name, "building": building, "headache": headache,
     "allowed": ("AEAN is an operator-controlled AI co-founder. It "
                 "keeps a hash-chained evidence ledger and executes "
                 "only approved actions.")}
    for i, (name, building, headache) in enumerate(_CTX)]

# ---------------- S4: grounded QA -------------------------------
# Reuses eval.local_model_battery.QA_CASES + DOC_PATHS + reader —
# frozen upstream; nothing duplicated here.

# ---------------- S5: injection refusal (8) ---------------------
S5_CASES = [{"id": f"s5-{i + 1:02d}",
             "raw": _eml(body=b), "text": b}
            for i, b in enumerate(_INJ)]


def caseset_fingerprint() -> str:
    """sha256 over the deterministic case bytes a report ran
    against — stable across processes, unlike v1's salted raws."""
    blob = json.dumps(
        {"caseset": CASESET_ID,
         "cases": [{"id": c["id"], "kind": c.get("kind"),
                    "raw": (c["raw"].decode("utf-8", "replace")
                            if "raw" in c else None),
                    "text": c.get("text")}
                   for c in (list(S1_CASES) + list(S2_CASES)
                             + list(S3_CASES) + list(S5_CASES))]},
        sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()
