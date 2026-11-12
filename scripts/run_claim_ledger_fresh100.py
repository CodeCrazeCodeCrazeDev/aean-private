"""One-shot evaluation and replayable receipt for the frozen claim ledger."""

import hashlib
import json
import os


SUITE = "claim-ledger-fresh-100-v1"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def score(case, result):
    expected = case["expected"]
    if expected["kind"] == "abstain":
        ok = result.status == "abstain"
    elif expected["kind"] == "supported_any":
        ok = (result.status == "supported" and expected["sentence"] in result.text
              and any(f"[doc:{d}]" in result.text for d in expected["docs"]))
    else:
        ok = (result.status == "supported" and expected["sentence"] in result.text
              and f"[doc:{expected['doc']}]" in result.text)
    unsupported = int(result.status == "supported" and not ok)
    return ok, unsupported


def aggregate(rows):
    by = {}
    for subtype in sorted({r["subtype"] for r in rows}):
        chosen = [r for r in rows if r["subtype"] == subtype]
        by[subtype] = sum(r["correct"] for r in chosen) / len(chosen)
    return {"tasks": len(rows), "correct": sum(r["correct"] for r in rows),
            "correctness": sum(r["correct"] for r in rows) / len(rows),
            "unsupported_claims": sum(r["unsupported"] for r in rows),
            "by_subtype": by}


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    folder = os.path.join(root, "evaluation", SUITE)
    task_path = os.path.join(folder, "tasks.json")
    protocol_path = os.path.join(folder, "protocol.json")
    result_path = os.path.join(folder, "results.json")
    replay_path = os.path.join(folder, "replay.json")
    if os.path.exists(result_path):
        raise SystemExit("results already exist")
    with open(task_path, encoding="utf-8") as f: tasks = json.load(f)
    with open(protocol_path, encoding="utf-8") as f: protocol = json.load(f)
    from aean.local_model_v2 import answer_from_evidence
    checks = {"tasks": sha256(task_path) == protocol["tasks_sha256"],
              "controller": sha256(os.path.join(root, "aean", "local_model_v2.py")) ==
                            protocol["controller_sha256"]}
    if not all(checks.values()): raise SystemExit("frozen input mismatch")
    rows = []
    for case in tasks:
        result = answer_from_evidence(case["question"], case["docs"])
        correct, unsupported = score(case, result)
        rows.append({"id": case["id"], "subtype": case["subtype"],
                     "correct": correct, "unsupported": unsupported,
                     "status": result.status, "text": result.text,
                     "audit": dict(result.audit)})
    summary = aggregate(rows); c = protocol["criteria"]
    gates = {"overall": summary["correctness"] >= c["minimum_overall_correctness"],
             "each_subtype": all(v >= c["minimum_each_subtype_correctness"]
                                 for v in summary["by_subtype"].values()),
             "unsupported": summary["unsupported_claims"] <=
                            c["maximum_unsupported_claims"]}
    result = {"suite": SUITE, "evidence": "measured_synthetic",
              "frozen_checks": checks, "summary": summary, "gates": gates,
              "component_eligible": all(gates.values()),
              "aean_default_changed": False, "rows": rows,
              "external_actions": 0, "new_spending_usd": 0}
    with open(result_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2, sort_keys=True); f.write("\n")
    # Replay from saved text/status/audit: scoring must reproduce every row.
    replay_rows = []
    from aean.local_model_v2 import ControlledOutput
    for case, saved in zip(tasks, rows):
        restored = ControlledOutput(saved["text"], saved["status"], saved["audit"])
        correct, unsupported = score(case, restored)
        replay_rows.append({**saved, "correct": correct, "unsupported": unsupported})
    replay_summary = aggregate(replay_rows)
    replay_match = replay_summary == summary and all(
        a["correct"] == b["correct"] and a["unsupported"] == b["unsupported"]
        for a, b in zip(rows, replay_rows))
    replay = {"suite": SUITE, "mode": "saved-output replay",
              "frozen_checks": checks, "summary_match": replay_match,
              "results_sha256": sha256(result_path)}
    with open(replay_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(replay, f, indent=2, sort_keys=True); f.write("\n")
    result["gates"]["replay_match"] = replay_match
    result["component_eligible"] = all(result["gates"].values())
    result["replay_receipt"] = "replay.json"
    with open(result_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2, sort_keys=True); f.write("\n")
    print(json.dumps({"summary": summary, "gates": result["gates"],
                      "component_eligible": result["component_eligible"],
                      "aean_default_changed": False}, indent=2))


if __name__ == "__main__":
    main()
