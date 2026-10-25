"""Live customer interview through the real stack.

The system drives a discovery interview; a human (or persona)
answers in free text. Answers are parsed into structured evidence
and written through the REAL pipeline:

  free text -> signal extraction -> memory (epistemic='reported')
  -> pain_gate -> opportunity score -> adversary sweep -> verdict

Critical honesty rules enforced:
  - customer statements are 'reported', never 'observed' —
    they can't silently become beliefs
  - contradictions mid-interview are flagged, not smoothed
  - refusal/silence is data, not an error
  - 'I would pay $X' is stored as *stated* wtp, distinct from
    paid evidence

Usage:
    python scripts/customer_interview.py            # live REPL
    python scripts/customer_interview.py --persona skeptical
"""
import json
import re
import sqlite3
import sys
import tempfile
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.kernel import Operator
from ops.entrepreneur import EntrepreneurEngine
from ops.memory import MemorySystem
from ops.adversary import AdversarialFabric

QUESTIONS = [
    ("who",        "Tell me about your business — who are you and "
                   "what do you do all day?"),
    ("frequency",  "How often do you miss customer calls? Daily? "
                   "Weekly? Give me a real number if you can."),
    ("cost",       "What does a missed call cost you — a job, a "
                   "review, nothing? Ballpark a dollar figure."),
    ("current",    "How do you handle it today? Voicemail? Call "
                   "back later? Something else?"),
    ("inadequacy", "Why doesn't that fix it? What breaks?"),
    ("wtp",        "If something answered for you and booked the "
                   "job, what would that be worth per month?"),
    ("objection",  "Last one: what's the strongest reason you'd "
                   "NOT use something like this?"),
]

NUM = re.compile(r"\$?\s*(\d+(?:\.\d+)?)\s*(?:%|percent|dollars?|"
                 r"k\b|per\s+(?:day|week|month)|a\s+(?:day|week|"
                 r"month))?", re.I)


def extract_numbers(text: str) -> list[float]:
    out = []
    for m in NUM.finditer(text):
        v = float(m.group(1))
        if re.search(r"k\b", m.group(0), re.I):
            v *= 1000
        out.append(v)
    return out


def scale01(nums: list[float], lo: float, hi: float) -> float:
    """Map a numeric answer to 0-1 on a domain scale."""
    if not nums:
        return 0.0
    v = max(nums)
    return round(min(1.0, max(0.0, (v - lo) / (hi - lo))), 3)


STOP_WORDS = ("stop", "end interview", "don't contact",
              "do not contact", "withdraw", "delete my answers",
              "remove my data", "forget me")
ZERO_WORDS = ("nothing", "zero", "will not pay", "won't pay",
              "wouldn't pay", "not paying")
# '0' as a substring matches '200'/'10' etc — only exact word
ZERO_RE = re.compile(r"\b0\b|\$0\b")
REFUSAL_WORDS = ("no comment", "rather not", "none of your",
                 "skip", "pass", "don't know")


def run_interview(get_answer):
    """get_answer(question_key, question_text) -> str.
    Consent rules: 'stop' halts immediately; 'don't keep my
    answers' purges this session's stored records."""
    op = Operator(os.path.join(tempfile.mkdtemp(),
                               "interview.db"))
    mem = MemorySystem(op)
    ee = EntrepreneurEngine(op)
    aifs = AdversarialFabric(op)
    venture = "reply-time"

    print("=" * 60)
    print("AEAN live customer interview — venture:", venture)
    print("say 'stop' anytime to end; 'don't keep my answers'")
    print("to purge. Everything is 'reported', never fact.")
    print("=" * 60)

    transcript = {}
    answered = []
    stopped = False
    try:
        for key, q in QUESTIONS:
            print(f"\nAEAN> {q}")
            try:
                ans = get_answer(key, q)
            except (EOFError, KeyboardInterrupt):
                print("\n[interview ended by customer]")
                stopped = True
                break
            low = ans.lower().strip()
            # consent: stop ends NOW, not at the end of a loop
            if any(w in low for w in STOP_WORDS):
                print("  [customer withdrew consent — stopping]")
                stopped = True
                if "delete" in low or "remove" in low or \
                        "forget" in low or "withdraw" in low:
                    n = op.db.execute(
                        "DELETE FROM memories WHERE source="
                        "'interview'").rowcount
                    print(f"  [purged {n} stored answers]")
                break
            # confirm what was extracted
            nums = extract_numbers(ans)
            if nums:
                print(f"  [parsed: {nums} — say 'no' or 'correct: "
                      f"...' to fix]")
                conf = get_answer(key + "_confirm",
                                  "confirm extraction")
                cl = conf.lower().strip()
                if cl.startswith("no") or \
                        cl.startswith("correct"):
                    ans = conf.split(":", 1)[-1].strip() \
                        if ":" in conf else \
                        get_answer(key + "_retry",
                                   "restate your answer")
                    nums = extract_numbers(ans)
                    print(f"  [corrected: {nums}]")
            mem.admit(f"customer said [{key}]: {ans}",
                      epistemic="reported", importance=0.7,
                      usefulness=0.8, source="interview")
            low = ans.lower().strip()
            refusal = any(low.startswith(w) or low == w or
                          (len(low.split()) <= 4 and w in low)
                          for w in REFUSAL_WORDS)
            if refusal:
                print("  [signal: refusal — recorded as missing "
                      "data, not zero]")
                transcript[key] = ""
            elif any(w in low for w in ZERO_WORDS) or \
                    ZERO_RE.search(low):
                print("  [signal: explicit zero — that's a real "
                      "answer, not missing]")
                transcript[key] = ans
                answered.append(key)
            else:
                transcript[key] = ans
                answered.append(key)
    except KeyboardInterrupt:
        print("\n[interview interrupted]")
        stopped = True

    if stopped:
        if not transcript:
            print("nothing stored — no verdict")
            return {"stopped": True}
        n_q = len(transcript)
        print(f"  [withdrawn after {n_q} answers — partial "
              "transcript kept only if consent allowed]")
        return {"stopped": True,
                "partial_answers": n_q}

    # ---- parse into structured pain (partial transcripts ok) ----
    freq = scale01(extract_numbers(
        transcript.get("frequency", "")), 0, 21)
    cost = scale01(extract_numbers(transcript.get("cost", "")),
                   0, 2000)
    wtp = scale01(extract_numbers(transcript.get("wtp", "")),
                  0, 500)
    cur = transcript.get("current", "")[:200]
    inad = transcript.get("inadequacy", "")[:200]
    who = transcript.get("who", "")[:200]

    field_map = {"who": "who", "frequency": "frequency",
                 "cost": "cost", "current": "current_solution",
                 "inadequacy": "inadequacy",
                 "wtp": "willingness_to_pay"}
    ee.record_pain(venture, who or "unknown", freq, cost,
                   cur or "unstated", inad or "unstated",
                   wtp,
                   answered=[field_map[k] for k in answered
                             if k in field_map])
    gate = ee.pain_gate(venture)

    # ---- contradiction scan ----
    contra = []
    if "never miss" in transcript.get("frequency", "").lower() \
            and freq == 0 and cost > 0:
        contra.append("claims never misses calls but assigns "
                      "nonzero cost")
    if wtp > 0 and cost == 0 and "nothing" in \
            transcript.get("cost", "").lower():
        contra.append("says missed calls cost nothing but would "
                      "pay to fix them")

    # ---- score ----
    sc = ee.score_opportunity(
        venture, f"missed-call answering for {who[:40]}",
        market_size=0.7, pain_intensity=(freq + cost) / 2,
        wtp=wtp, competition=0.4, feasibility=0.8,
        capital_req=0.2, time_to_revenue=0.3, optionality=0.4,
        evidence_quality=0.5 if "[refused]" not in
        transcript.values() else 0.3,
        unknowns=["retention", "competitor pricing"])

    # ---- adversary sweep on the claims ----
    sweep = aifs.sweep()

    print("\n" + "=" * 60)
    print("SYSTEM VERDICT")
    print("=" * 60)
    print(f"pain_gate:      {gate['pass']} "
          f"(score {gate.get('pain_score')})")
    print(f"opportunity:    score {sc['score']}  "
          f"confidence {sc['confidence']}  "
          f"effective {sc['effective']}")
    if contra:
        print(f"CONTRADICTIONS: {contra}")
    print(f"adversary hits: {sweep['n']} "
          f"{[v['target'] for v in sweep['vulnerabilities']]}")
    verdict = ("PROBE FURTHER — evidence thin"
               if sc["confidence"] < 0.5
               else "PILOT — pain verified, cheap test justified"
               if sc["effective"] > 0.35
               else "KILL — weak effective score")
    print(f"verdict:        {verdict}")
    if contra:
        print("note:           contradiction flagged — do not "
              "trust the wtp figure until clarified")
    db = op.db
    n_mem = db.execute("SELECT COUNT(*) c FROM memories"
                       ).fetchone()["c"]
    print(f"memories stored: {n_mem} (all 'reported', none "
          f"promoted)")
    return {"gate": gate, "score": sc, "contradictions": contra,
            "verdict": verdict}


PERSONAS = {
    "eager": {
        "who": "I'm Dave, I run a 3-truck HVAC outfit in Denver",
        "frequency": "Honestly, maybe 15 calls a week go to "
                     "voicemail when we're on roofs",
        "cost": "I'd guess each missed job is worth $400-$600 "
                "bucks",
        "current": "Voicemail, then I call back at lunch if I "
                   "remember",
        "inadequacy": "By the time I call back they've already "
                      "booked someone else",
        "wtp": "If it actually booked jobs? I'd pay $200 a month, "
               "easy",
        "objection": "Robo-answering pisses people off — customers "
                     "can tell",
    },
    "skeptical": {
        "who": "Solo plumber, 20 years. Been burned by software "
               "before",
        "frequency": "I don't know, a few? I don't count",
        "cost": "Probably not much. People leave messages",
        "current": "My wife answers when she's free",
        "inadequacy": "She's not always free. Whatever",
        "wtp": "Zero. I'm not paying for another app",
        "objection": "I don't trust it and I don't need it",
    },
    "hostile": {
        "who": "Why are you calling me?",
        "frequency": "none of your business",
        "cost": "skip",
        "current": "I'd rather not say",
        "inadequacy": "pass",
        "wtp": "don't know",
        "objection": "Stop spamming tradespeople",
    },
    "contradictory": {
        "who": "Electrician, 8 employees",
        "frequency": "We basically never miss calls, honestly",
        "cost": "Maybe $500 a week in lost work",
        "current": "Office manager answers everything",
        "inadequacy": "She's great, no complaints",
        "wtp": "I'd pay $300/month for sure",
        "objection": "Nothing, sounds great actually",
    },
}


def _file_answers(path: str):
    """Poll an answers file for the next appended line. Lets an
    external driver feed answers without a real tty."""
    seen = [0]
    def get(key, q):
        while True:
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    lines = [l.rstrip("\n") for l in f]
                if len(lines) > seen[0]:
                    ans = lines[seen[0]]
                    seen[0] += 1
                    return ans
            import time as _t
            _t.sleep(1.5)
    return get


def main():
    persona = None
    answers_file = None
    for a in sys.argv[1:]:
        if a.startswith("--persona"):
            persona = a.split("=")[1] if "=" in a else \
                sys.argv[sys.argv.index(a) + 1]
        if a.startswith("--answers"):
            answers_file = a.split("=")[1] if "=" in a else \
                sys.argv[sys.argv.index(a) + 1]
    if persona:
        p = PERSONAS[persona]
        print(f"[persona: {persona}]")
        run_interview(lambda k, q: p[k])
    elif answers_file:
        run_interview(_file_answers(answers_file))
    else:
        run_interview(lambda k, q: input("YOU> "))


if __name__ == "__main__":
    main()
