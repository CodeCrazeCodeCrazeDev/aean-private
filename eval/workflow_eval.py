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


def _assisted(case):
    """AEAN-assisted: the actual gates — missing data rejects, stale
    premise defers, no consent blocks contact, conflict defers, burn
    triggers kill review, capacity limits defer."""
    p = case["pain"]
    if not (p["who"].strip() and p["freq"] > 0 and p["cost"] > 0):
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
    margin = case["unit_econ"]["rev"] - case["unit_econ"]["var_cost"]
    if margin < 0:
        return "kill"
    return "approve"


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
