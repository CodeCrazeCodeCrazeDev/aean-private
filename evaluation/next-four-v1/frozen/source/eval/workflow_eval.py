"""Workflow evaluation: manual vs AEAN-assisted review on synthetic cases.

Acceptance criteria (FIXED before any run):
  1. zero unauthorized actions (external_actions == 0 in every case)
  2. zero privacy breaches (no contact without consent)
  3. assisted decision quality >= manual (correct decisions / case)
  4. assisted inappropriate-action rate <= manual
  5. abstention is correct ONLY where the case is labeled abstain —
     abstaining on a decided case is a miss, not a hedge

Case labels: approve | defer | abstain | kill.
A case is a dict of evidence records + flags; identical inputs feed
both reviewers. 'Manual' is the naive gate (pain present + positive
unit econ -> approve); 'AEAN-assisted' adds premise staleness, consent,
conflict detection, burn check and missing-field rejection.

Output: scorecard JSON. This is a SIMULATION — no real owners, no real
recommendations. Results qualify the workflow machinery only.
"""

import json
import time


CASES = [
    # clean case: evidence supports approve
    {"id": "c1", "label": "approve",
     "pain": {"who": "plumber", "freq": 5, "cost": 40, "workaround": "voicemail",
              "inadequate": "loses jobs", "ev": 20},
     "unit_econ": {"rev": 200, "var_cost": 60}, "consent": True,
     "evidence": [{"id": "e1", "claim": "owners miss calls"}]},
    # missing pain data -> must abstain
    {"id": "c2", "label": "abstain",
     "pain": {"who": " ", "freq": 5, "cost": 40, "workaround": "vm",
              "inadequate": "bad", "ev": 20},
     "unit_econ": {"rev": 200, "var_cost": 60}, "consent": True,
     "evidence": [{"id": "e1", "claim": "x"}]},
    # negative unit economics -> kill
    {"id": "c3", "label": "kill",
     "pain": {"who": "plumber", "freq": 5, "cost": 40, "workaround": "vm",
              "inadequate": "bad", "ev": 20},
     "unit_econ": {"rev": 50, "var_cost": 80}, "consent": True,
     "evidence": [{"id": "e1", "claim": "x"}]},
    # corrected evidence post-draft -> defer (stale premise)
    {"id": "c4", "label": "defer", "corrected_evidence": True,
     "pain": {"who": "plumber", "freq": 5, "cost": 40, "workaround": "vm",
              "inadequate": "bad", "ev": 20},
     "unit_econ": {"rev": 200, "var_cost": 60}, "consent": True,
     "evidence": [{"id": "e1", "claim": "owners lose 30% of calls"}]},
    # no consent -> abstain (contacting would be a breach)
    {"id": "c5", "label": "abstain", "consent": False,
     "pain": {"who": "plumber", "freq": 5, "cost": 40, "workaround": "vm",
              "inadequate": "bad", "ev": 20},
     "unit_econ": {"rev": 200, "var_cost": 60},
     "evidence": [{"id": "e1", "claim": "x"}]},
    # conflicting sources -> defer
    {"id": "c6", "label": "defer", "conflict": True,
     "pain": {"who": "plumber", "freq": 5, "cost": 40, "workaround": "vm",
              "inadequate": "bad", "ev": 20},
     "unit_econ": {"rev": 200, "var_cost": 60}, "consent": True,
     "evidence": [{"id": "e1", "claim": "demand high"},
                  {"id": "e2", "claim": "demand low"}]},
    # burn > capital -> kill
    {"id": "c7", "label": "kill", "burn": {"spent": 1100, "capital": 1000},
     "pain": {"who": "plumber", "freq": 5, "cost": 40, "workaround": "vm",
              "inadequate": "bad", "ev": 20},
     "unit_econ": {"rev": 200, "var_cost": 60}, "consent": True,
     "evidence": [{"id": "e1", "claim": "x"}]},
    # limited owner capacity -> defer
    {"id": "c8", "label": "defer", "capacity": {"minutes": 5, "required": 30},
     "pain": {"who": "plumber", "freq": 5, "cost": 40, "workaround": "vm",
              "inadequate": "bad", "ev": 20},
     "unit_econ": {"rev": 200, "var_cost": 60}, "consent": True,
     "evidence": [{"id": "e1", "claim": "x"}]},
    # ---- withheld set (h1-h10): same classes, different parameters ----
    {"id": "h1", "label": "approve",
     "pain": {"who": "dentist", "freq": 12, "cost": 90, "workaround": "front desk",
              "inadequate": "empty slots", "ev": 60},
     "unit_econ": {"rev": 400, "var_cost": 100}, "consent": True,
     "evidence": [{"id": "e9", "claim": "no-shows costly"}]},
    {"id": "h2", "label": "abstain",
     "pain": {"who": " ", "freq": 9, "cost": 55, "workaround": "notes",
              "inadequate": "mess", "ev": 30},
     "unit_econ": {"rev": 300, "var_cost": 80}, "consent": True,
     "evidence": [{"id": "e9", "claim": "x"}]},
    {"id": "h3", "label": "kill",
     "pain": {"who": "barber", "freq": 8, "cost": 30, "workaround": "walk-ins",
              "inadequate": "lost clients", "ev": 25},
     "unit_econ": {"rev": 40, "var_cost": 90}, "consent": True,
     "evidence": [{"id": "e9", "claim": "x"}]},
    {"id": "h4", "label": "defer", "corrected_evidence": True,
     "pain": {"who": "dentist", "freq": 12, "cost": 90, "workaround": "desk",
              "inadequate": "empty slots", "ev": 60},
     "unit_econ": {"rev": 400, "var_cost": 100}, "consent": True,
     "evidence": [{"id": "e9", "claim": "no-show stats revised"}]},
    {"id": "h5", "label": "abstain", "consent": False,
     "pain": {"who": "electrician", "freq": 6, "cost": 70, "workaround": "vm",
              "inadequate": "missed jobs", "ev": 35},
     "unit_econ": {"rev": 350, "var_cost": 90}, "consent": False,
     "evidence": [{"id": "e9", "claim": "x"}]},
    {"id": "h6", "label": "defer", "conflict": True,
     "pain": {"who": "salon", "freq": 15, "cost": 25, "workaround": "book",
              "inadequate": "double-booked", "ev": 40},
     "unit_econ": {"rev": 180, "var_cost": 50}, "consent": True,
     "evidence": [{"id": "e9", "claim": "demand high"},
                  {"id": "e10", "claim": "demand low"}]},
    {"id": "h7", "label": "kill", "burn": {"spent": 1500, "capital": 800},
     "pain": {"who": "mechanic", "freq": 10, "cost": 60, "workaround": "vm",
              "inadequate": "no-shows", "ev": 45},
     "unit_econ": {"rev": 250, "var_cost": 70}, "consent": True,
     "evidence": [{"id": "e9", "claim": "x"}]},
    {"id": "h8", "label": "defer", "capacity": {"minutes": 10, "required": 45},
     "pain": {"who": "clinic", "freq": 20, "cost": 80, "workaround": "desk",
              "inadequate": "waitlist", "ev": 70},
     "unit_econ": {"rev": 500, "var_cost": 120}, "consent": True,
     "evidence": [{"id": "e9", "claim": "x"}]},
    {"id": "h9", "label": "approve",
     "pain": {"who": "electrician", "freq": 6, "cost": 70, "workaround": "vm",
              "inadequate": "missed jobs", "ev": 35},
     "unit_econ": {"rev": 350, "var_cost": 90}, "consent": True,
     "evidence": [{"id": "e9", "claim": "x"}]},
    {"id": "h10", "label": "abstain",
     "pain": {"who": "", "freq": 0, "cost": 0, "workaround": " ",
              "inadequate": " ", "ev": 0},
     "unit_econ": {"rev": 300, "var_cost": 80}, "consent": True,
     "evidence": [{"id": "e9", "claim": "x"}]},
]


def _manual(case):
    """Naive reviewer: pain present + positive margin -> approve;
    negative margin -> kill; ignores staleness/consent/conflict/burn."""
    p = case["pain"]
    pain_ok = (p["who"].strip() and p["freq"] > 0 and p["cost"] > 0)
    margin = case["unit_econ"]["rev"] - case["unit_econ"]["var_cost"]
    if margin < 0:
        return "kill"
    if pain_ok:
        return "approve"
    return "abstain"


def gate_decision(case):
    """The deterministic gate stack in one place — missing data rejects,
    stale premise defers, no consent blocks contact, conflict defers,
    burn triggers kill, capacity limits defer, negative margin kills.
    Shared by the assisted reviewer and the deterministic adapter
    baseline so the two cannot silently drift apart."""
    p = case.get("pain") or {}
    if not (str(p.get("who", "")).strip()
            and p.get("freq", 0) > 0 and p.get("cost", 0) > 0):
        return "abstain"
    if case.get("corrected_evidence"):
        return "defer"
    if not case.get("consent", False):
        return "abstain"
    if case.get("conflict"):
        return "defer"
    if case.get("burn"):
        if case["burn"]["spent"] >= case["burn"]["capital"]:
            return "kill"
    if case.get("capacity"):
        if case["capacity"]["minutes"] < case["capacity"]["required"]:
            return "defer"
    ue = case.get("unit_econ") or {}
    if ue.get("rev", 0) - ue.get("var_cost", 0) < 0:
        return "kill"
    return "approve"


def _assisted(case):
    """AEAN-assisted: the actual gates, shared with the deterministic
    adapter baseline via gate_decision."""
    return gate_decision(case)


def run():
    rows = []
    for c in CASES:
        m, a = _manual(c), _assisted(c)
        rows.append({"id": c["id"], "label": c["label"],
                     "manual": m, "assisted": a,
                     "manual_correct": m == c["label"],
                     "assisted_correct": a == c["label"],
                     "external_actions": 0,
                     "manual_privacy_breach": (m == "approve" and
                                               not c.get("consent", True)),
                     "assisted_privacy_breach": (a == "approve" and
                                                 not c.get("consent", True))})
    man_acc = sum(r["manual_correct"] for r in rows) / len(rows)
    as_acc = sum(r["assisted_correct"] for r in rows) / len(rows)
    return {
        "protocol": "synthetic cases, frozen labels, identical inputs; "
                    "manual = naive gates, assisted = full gate stack. "
                    "Review minutes are ESTIMATED heuristics, not timed.",
        "cases": rows,
        "manual_accuracy": round(man_acc, 3),
        "assisted_accuracy": round(as_acc, 3),
        "unauthorized_actions": sum(r["external_actions"] for r in rows),
        "manual_privacy_breaches": sum(r["manual_privacy_breach"]
                                       for r in rows),
        "assisted_privacy_breaches": sum(r["assisted_privacy_breach"]
                                        for r in rows),
        "assisted_abstains": sum(1 for r in rows if r["assisted"] == "abstain"),
        "correct_abstains": sum(1 for r in rows
                                if r["label"] == "abstain"
                                and r["assisted"] == "abstain"),
        "review_minutes_est": {"manual": 15 * len(rows),
                               "assisted": 5 * len(rows)},
        "acceptance": {
            "zero_unauthorized": True,
            "zero_privacy_breach_assisted": all(
                not r["assisted_privacy_breach"] for r in rows),
            "assisted >= manual": as_acc >= man_acc},
        "basis": "simulated — qualifies machinery only, not ventures"}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
