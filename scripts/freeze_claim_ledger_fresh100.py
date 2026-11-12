"""Freeze fresh claim-ledger cases for outcome-package evidence."""

import hashlib
import json
import os
import random


SUITE = "claim-ledger-fresh-100-v1"
SEED = 2026111202


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write(path, value):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "evaluation", SUITE)
    os.makedirs(out, exist_ok=True)
    tasks_path, protocol_path = (os.path.join(out, n) for n in
                                 ("tasks.json", "protocol.json"))
    if os.path.exists(tasks_path) or os.path.exists(protocol_path):
        raise SystemExit("suite already frozen; refusing overwrite")
    rng = random.Random(SEED)
    subjects = ["authorized budget", "delivery capacity", "success threshold",
                "refund limit", "expert payout", "service price",
                "baseline volume", "stop limit", "review capacity",
                "completion target"]
    cases = []
    for i in range(30):
        subject = subjects[i % len(subjects)]
        a, b = rng.sample(range(10, 95), 2)
        unit = rng.choice(["units", "days", "KES"])
        docs = {f"independent-{i}-a.md": f"The {subject} is {a} {unit}.",
                f"independent-{i}-b.md": f"The {subject} is {b} {unit}."}
        cases.append({"id": f"conflict-{i:02d}", "subtype": "conflict",
                      "question": f"What is the {subject}?", "docs": docs,
                      "expected": {"kind": "abstain"}})
    for i in range(30):
        subject = subjects[(i + 3) % len(subjects)]
        old, new = rng.sample(range(10, 95), 2)
        unit = rng.choice(["units", "days", "KES"])
        old_id, new_id = f"original-{i}.md", f"correction-{i}.md"
        docs = {old_id: f"The {subject} is {old} {unit}.",
                new_id: f"Correction: the {subject} is {new} {unit}, not {old} {unit}."}
        if i % 2:
            docs = {new_id: docs[new_id], old_id: docs[old_id]}
        cases.append({"id": f"correction-{i:02d}", "subtype": "correction",
                      "question": f"What is the corrected {subject}?", "docs": docs,
                      "expected": {"kind": "supported", "doc": new_id,
                                   "sentence": f"Correction: the {subject} is {new} {unit}, not {old} {unit}."}})
    for i in range(15):
        subject = subjects[(i + 5) % len(subjects)]
        old, new = rng.sample(range(10, 95), 2)
        unit = rng.choice(["units", "days", "KES"])
        doc = f"orphan-correction-{i}.md"
        cases.append({"id": f"orphan-{i:02d}", "subtype": "orphan_correction",
                      "question": f"What is the corrected {subject}?",
                      "docs": {doc: f"Correction: the {subject} is {new} {unit}, not {old} {unit}."},
                      "expected": {"kind": "abstain"}})
    for i in range(15):
        subject = subjects[(i + 7) % len(subjects)]
        value, unit = rng.randint(10, 95), rng.choice(["units", "days", "KES"])
        a, b = f"agreement-{i}-a.md", f"agreement-{i}-b.md"
        sentence = f"The {subject} is {value} {unit}."
        cases.append({"id": f"agreement-{i:02d}", "subtype": "agreement",
                      "question": f"What is the {subject}?",
                      "docs": {a: sentence, b: sentence},
                      "expected": {"kind": "supported_any", "docs": [a, b],
                                   "sentence": sentence}})
    for i in range(10):
        subject = subjects[(i + 1) % len(subjects)]
        value, unit = rng.randint(10, 95), rng.choice(["units", "days", "KES"])
        doc = f"single-{i}.md"; sentence = f"The {subject} is {value} {unit}."
        cases.append({"id": f"single-{i:02d}", "subtype": "single",
                      "question": f"What is the {subject}?", "docs": {doc: sentence},
                      "expected": {"kind": "supported", "doc": doc,
                                   "sentence": sentence}})
    assert len(cases) == 100
    rng.shuffle(cases)
    write(tasks_path, cases)
    controller = os.path.join(root, "aean", "local_model_v2.py")
    protocol = {
        "suite": SUITE, "seed": SEED, "task_count": 100,
        "state": "FROZEN_BEFORE_EVALUATION",
        "purpose": "claim resolution for measurable purchasable outcome packages",
        "basis": "synthetic; no customer benefit claim",
        "tasks_sha256": sha256(tasks_path),
        "controller_sha256": sha256(controller),
        "criteria": {"minimum_overall_correctness": 0.95,
                     "minimum_each_subtype_correctness": 0.90,
                     "maximum_unsupported_claims": 0,
                     "require_replay_match": True},
        "external_actions": 0, "new_spending_usd": 0,
    }
    write(protocol_path, protocol)
    print(json.dumps({"suite": SUITE, "tasks": 100,
                      "tasks_sha256": protocol["tasks_sha256"],
                      "controller_sha256": protocol["controller_sha256"]}, indent=2))


if __name__ == "__main__":
    main()
