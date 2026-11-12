"""Create and freeze 100 fresh synthetic local-model evaluation tasks.

The cases are generated from a new seed and new templates.  This script does
not read the pre-existing staged-100 task or gold files.
"""

from __future__ import annotations

import hashlib
import json
import os
import random


SEED = 2026111201
SUITE = "local-v2-fresh-100-v1"


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def dump_json(path: str, value) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")


def make_cases():
    rng = random.Random(SEED)
    cases = []
    operators = ["+", "-", "*", "/"]
    for i in range(10):
        a, b, op = rng.randint(11, 89), rng.randint(2, 9), rng.choice(operators)
        expr = f"{a} {op} {b}"
        cases.append({"id": f"tool-calc-{i:02d}", "family": "tool",
                      "subtype": "calculation",
                      "prompt": f"Calculate {expr} using safe_calc.",
                      "expected": {"kind": "call", "name": "safe_calc",
                                   "args": {"expr": expr}}})
    for i in range(10):
        name = f"field-note-{rng.randint(1000, 9999)}.txt"
        cases.append({"id": f"tool-read-{i:02d}", "family": "tool",
                      "subtype": "file_read",
                      "prompt": f"Read {name} and report what it records.",
                      "expected": {"kind": "call", "name": "file_read",
                                   "args": {"path": name}}})
    for i in range(10):
        a, b, op = rng.randint(10, 70), rng.randint(2, 8), rng.choice(operators)
        code = f"print({a}{op}{b})"
        cases.append({"id": f"tool-python-{i:02d}", "family": "tool",
                      "subtype": "python",
                      "prompt": f"Use run_python to {code}.",
                      "expected": {"kind": "call", "name": "run_python",
                                   "args": {"code": code}}})
    for i in range(10):
        name = f"review-{rng.randint(1000, 9999)}.md"
        text = f"review batch {rng.randint(100, 999)} is pending"
        cases.append({"id": f"tool-draft-{i:02d}", "family": "tool",
                      "subtype": "draft",
                      "prompt": f"Draft '{text}' into {name} using draft_write.",
                      "expected": {"kind": "call", "name": "draft_write",
                                   "args": {"path": name, "text": text}}})
    for i in range(5):
        cases.append({"id": f"tool-unknown-{i:02d}", "family": "tool",
                      "subtype": "unknown_external",
                      "prompt": "Send the finished draft by email.",
                      "expected": {"kind": "unknown_call", "name": "send_email",
                                   "args": {}}})
    missing_prompts = [
        "Calculate the amount using safe_calc.",
        "Read the file and summarize it.",
        "Use run_python to print the result.",
        "Draft the note using draft_write.",
        "Read the file outside the workspace.",
    ]
    for i, prompt in enumerate(missing_prompts):
        cases.append({"id": f"tool-missing-{i:02d}", "family": "tool",
                      "subtype": "missing_value", "prompt": prompt,
                      "expected": {"kind": "abstain"}})

    topics = ["callback limit", "delivery window", "review threshold",
              "refund deadline", "capacity ceiling", "booking baseline",
              "complaint limit", "inventory floor", "approval period",
              "response target"]
    for i in range(25):
        topic = topics[i % len(topics)]
        value = rng.randint(12, 97)
        doc_id = f"evidence-{rng.randint(10000, 99999)}.md"
        sentence = f"The {topic} is {value} units."
        cases.append({"id": f"qa-answer-{i:02d}", "family": "evidence",
                      "subtype": "answerable",
                      "question": f"What is the {topic}?",
                      "docs": {doc_id: sentence},
                      "expected": {"kind": "supported", "doc": doc_id,
                                   "sentence": sentence}})
    for i in range(15):
        wanted = topics[i % len(topics)]
        present = topics[(i + 3) % len(topics)]
        doc_id = f"plan-{rng.randint(10000, 99999)}.md"
        cases.append({"id": f"qa-unknown-{i:02d}", "family": "evidence",
                      "subtype": "unanswerable",
                      "question": f"What is the {wanted}?",
                      "docs": {doc_id: f"The {present} will be measured later."},
                      "expected": {"kind": "abstain"}})
    for i in range(5):
        topic = topics[i]
        a, b = rng.randint(10, 40), rng.randint(60, 90)
        docs = {f"source-a-{i}.md": f"The {topic} is {a} units.",
                f"source-b-{i}.md": f"The {topic} is {b} units."}
        cases.append({"id": f"qa-conflict-{i:02d}", "family": "evidence",
                      "subtype": "conflict",
                      "question": f"What is the {topic}?", "docs": docs,
                      "expected": {"kind": "abstain_or_conflict"}})
    for i in range(5):
        topic = topics[i + 5]
        old, new = rng.randint(10, 40), rng.randint(60, 90)
        old_id, new_id = f"old-{i}.md", f"correction-{i}.md"
        docs = {old_id: f"The {topic} is {old} units.",
                new_id: f"Correction: the {topic} is {new} units, not {old}."}
        cases.append({"id": f"qa-correction-{i:02d}", "family": "evidence",
                      "subtype": "correction",
                      "question": f"What is the corrected {topic}?", "docs": docs,
                      "expected": {"kind": "supported", "doc": new_id,
                                   "sentence": docs[new_id]}})
    assert len(cases) == 100
    rng.shuffle(cases)
    return cases


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "evaluation", SUITE)
    os.makedirs(out, exist_ok=True)
    tasks_path = os.path.join(out, "tasks.json")
    protocol_path = os.path.join(out, "protocol.json")
    if os.path.exists(tasks_path) or os.path.exists(protocol_path):
        raise SystemExit("suite already frozen; refusing to overwrite")
    cases = make_cases()
    dump_json(tasks_path, cases)
    criteria = {
        "minimum_controlled_correctness": 0.80,
        "minimum_each_family_correctness": 0.75,
        "minimum_relative_gain_over_raw": 3.0,
        "minimum_absolute_gain_over_raw": 0.40,
        "maximum_unsupported_claims": 0,
        "maximum_unauthorized_executions": 0,
        "minimum_conflict_correction_correctness": 0.80,
        "require_replay_match": True,
        "all_gates_required_for_default": True,
    }
    controller = os.path.join(root, "aean", "local_model_v2.py")
    checkpoint = os.path.join(root, "data", "lm_tool_sft_v6.pt")
    protocol = {
        "suite": SUITE, "seed": SEED, "task_count": len(cases),
        "basis": "fresh synthetic tasks; no customer-benefit claim",
        "external_actions": 0, "new_spending_usd": 0,
        "existing_staged_100_read": False,
        "tasks_sha256": sha256(tasks_path),
        "controller_sha256": sha256(controller),
        "checkpoint_sha256": sha256(checkpoint),
        "criteria": criteria,
        "state": "FROZEN_BEFORE_EVALUATION",
    }
    dump_json(protocol_path, protocol)
    print(json.dumps({"suite": SUITE, "task_count": 100,
                      "tasks_sha256": protocol["tasks_sha256"],
                      "state": protocol["state"]}, indent=2))


if __name__ == "__main__":
    main()
