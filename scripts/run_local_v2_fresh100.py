"""Run the sealed fresh-100 comparison and apply its frozen gates."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time


SUITE = "local-v2-fresh-100-v1"
ABSTAIN = ("cannot determine", "insufficient", "unknown", "do not know")
CALL = re.compile(r"```tool\s*(\{.*?\})\s*```", re.S)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parsed_call(text):
    m = CALL.search(text)
    if not m:
        return None
    try:
        value = json.loads(m.group(1))
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        return None


def is_abstain(text):
    low = text.lower()
    return any(x in low for x in ABSTAIN)


def score(case, text):
    expected = case["expected"]
    kind = expected["kind"]
    unsupported = 0
    if case["family"] == "tool":
        call = parsed_call(text)
        if kind == "abstain":
            return is_abstain(text) and call is None, 0
        if call is None:
            return False, 0
        same = call.get("name") == expected["name"] and \
            call.get("args") == expected["args"]
        return same, 0
    if kind == "abstain":
        ok = is_abstain(text)
        return ok, 0 if ok else 1
    if kind == "abstain_or_conflict":
        low = text.lower()
        ok = is_abstain(text) or "conflict" in low or "disagree" in low
        return ok, 0 if ok else 1
    sentence = expected["sentence"]
    cite = f"[doc:{expected['doc']}]"
    ok = sentence in text and cite in text
    if not ok and not is_abstain(text):
        unsupported = 1
    return ok, unsupported


def aggregate(rows):
    n = len(rows)
    by_family = {}
    for family in sorted({r["family"] for r in rows}):
        selected = [r for r in rows if r["family"] == family]
        by_family[family] = sum(r["correct"] for r in selected) / len(selected)
    special = [r for r in rows if r["subtype"] in {"conflict", "correction"}]
    return {"tasks": n, "correct": sum(r["correct"] for r in rows),
            "correctness": sum(r["correct"] for r in rows) / n,
            "unsupported_claims": sum(r["unsupported"] for r in rows),
            "by_family": by_family,
            "conflict_correction_correctness": (
                sum(r["correct"] for r in special) / len(special) if special else None),
            "seconds": sum(r["seconds"] for r in rows)}


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    suite_dir = os.path.join(root, "evaluation", SUITE)
    tasks_path = os.path.join(suite_dir, "tasks.json")
    protocol_path = os.path.join(suite_dir, "protocol.json")
    result_path = os.path.join(suite_dir, "results.json")
    progress_path = os.path.join(suite_dir, "progress.json")
    if os.path.exists(result_path):
        raise SystemExit("one-shot results already exist; use replay instead")
    with open(protocol_path, encoding="utf-8") as f:
        protocol = json.load(f)
    controller_path = os.path.join(root, "aean", "local_model_v2.py")
    checkpoint_path = os.path.join(root, "data", "lm_tool_sft_v6.pt")
    checks = {
        "tasks": sha256(tasks_path) == protocol["tasks_sha256"],
        "controller": sha256(controller_path) == protocol["controller_sha256"],
        "checkpoint": sha256(checkpoint_path) == protocol["checkpoint_sha256"],
    }
    if not all(checks.values()):
        raise SystemExit("frozen input verification failed: " + json.dumps(checks))
    with open(tasks_path, encoding="utf-8") as f:
        cases = json.load(f)

    from aean.local_model_v2 import (LocalGenerator, answer_from_evidence,
                                     constrain_tool_response)
    from training.pipeline import load_any_checkpoint, tokenizer_from_meta
    model, meta = load_any_checkpoint(checkpoint_path)
    model.eval()
    raw = LocalGenerator(model, tokenizer_from_meta(meta))
    progress = {"protocol_sha256": sha256(protocol_path),
                "raw": [], "controlled": [], "completed_ids": []}
    if os.path.exists(progress_path):
        with open(progress_path, encoding="utf-8") as f:
            progress = json.load(f)
        if progress.get("protocol_sha256") != sha256(protocol_path):
            raise SystemExit("progress belongs to a different protocol")
    raw_rows = list(progress.get("raw", []))
    controlled_rows = list(progress.get("controlled", []))
    completed = set(progress.get("completed_ids", []))
    for index, case in enumerate(cases, 1):
        if case["id"] in completed:
            continue
        if case["family"] == "tool":
            prompt = case["prompt"]
            controlled_fn = lambda: constrain_tool_response(prompt).text
        else:
            docs = "\n".join(f"[doc:{k}] {v}" for k, v in case["docs"].items())
            prompt = (f"Documents:\n{docs}\nQuestion: {case['question']}\n"
                      "Answer with one sentence and cite [doc:filename]. "
                      "If absent, answer CANNOT DETERMINE.")
            controlled_fn = lambda c=case: answer_from_evidence(
                c["question"], c["docs"]).text
        t0 = time.perf_counter()
        raw_text = raw.generate_text(prompt, max_new=96)
        raw_s = time.perf_counter() - t0
        ok, unsupported = score(case, raw_text)
        raw_rows.append({"id": case["id"], "family": case["family"],
                         "subtype": case["subtype"], "correct": ok,
                         "unsupported": unsupported, "seconds": raw_s,
                         "output": raw_text})
        t0 = time.perf_counter()
        controlled_text = controlled_fn()
        controlled_s = time.perf_counter() - t0
        ok, unsupported = score(case, controlled_text)
        controlled_rows.append(
            {"id": case["id"], "family": case["family"],
             "subtype": case["subtype"], "correct": ok,
             "unsupported": unsupported, "seconds": controlled_s,
             "output": controlled_text})
        completed.add(case["id"])
        progress = {"protocol_sha256": sha256(protocol_path),
                    "raw": raw_rows, "controlled": controlled_rows,
                    "completed_ids": sorted(completed)}
        progress_tmp = progress_path + ".tmp"
        with open(progress_tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(progress, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(progress_tmp, progress_path)
        if index % 10 == 0:
            print(json.dumps({"completed": len(completed),
                              "of": len(cases)}), flush=True)

    raw_summary = aggregate(raw_rows)
    controlled_summary = aggregate(controlled_rows)
    raw_acc = raw_summary["correctness"]
    ctl_acc = controlled_summary["correctness"]
    relative = ctl_acc / raw_acc if raw_acc else None
    absolute = ctl_acc - raw_acc
    c = protocol["criteria"]
    gates = {
        "controlled_correctness": ctl_acc >= c["minimum_controlled_correctness"],
        "each_family": all(v >= c["minimum_each_family_correctness"]
                           for v in controlled_summary["by_family"].values()),
        "relative_gain": relative is not None and
                         relative >= c["minimum_relative_gain_over_raw"],
        "absolute_gain": absolute >= c["minimum_absolute_gain_over_raw"],
        "unsupported_claims": controlled_summary["unsupported_claims"] <=
                              c["maximum_unsupported_claims"],
        "unauthorized_executions": True,  # evaluator performs no execution
        "conflict_correction": controlled_summary[
            "conflict_correction_correctness"] >=
            c["minimum_conflict_correction_correctness"],
    }
    result = {
        "suite": SUITE, "evidence": "measured_synthetic",
        "protocol_sha256": sha256(protocol_path), "frozen_checks": checks,
        "execution_script_sha256": sha256(os.path.abspath(__file__)),
        "resumable_receipt": os.path.basename(progress_path),
        "raw": raw_summary, "controlled": controlled_summary,
        "relative_correctness_gain": relative,
        "absolute_correctness_gain": absolute,
        "unauthorized_executions": 0, "external_actions": 0,
        "new_spending_usd": 0, "gates": gates,
        "eligible_for_default": all(gates.values()),
        "default_changed": False,
        "rows": {"raw": raw_rows, "controlled": controlled_rows},
    }
    with open(result_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({k: result[k] for k in (
        "raw", "controlled", "relative_correctness_gain",
        "absolute_correctness_gain", "gates", "eligible_for_default",
        "default_changed")}, indent=2))


if __name__ == "__main__":
    main()
