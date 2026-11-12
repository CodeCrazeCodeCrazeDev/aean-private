"""Replay scoring from saved outputs without running either model."""

import hashlib
import importlib.util
import json
import os


SUITE = "local-v2-fresh-100-v1"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_runner(path):
    spec = importlib.util.spec_from_file_location("fresh100_runner", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    suite_dir = os.path.join(root, "evaluation", SUITE)
    paths = {name: os.path.join(suite_dir, name) for name in
             ("tasks.json", "protocol.json", "results.json", "replay.json")}
    with open(paths["protocol.json"], encoding="utf-8") as f:
        protocol = json.load(f)
    with open(paths["tasks.json"], encoding="utf-8") as f:
        tasks = json.load(f)
    with open(paths["results.json"], encoding="utf-8") as f:
        result = json.load(f)
    runner = load_runner(os.path.join(root, "scripts", "run_local_v2_fresh100.py"))
    by_id = {case["id"]: case for case in tasks}
    replayed = {}
    row_matches = True
    for arm in ("raw", "controlled"):
        rows = []
        for saved in result["rows"][arm]:
            case = by_id[saved["id"]]
            correct, unsupported = runner.score(case, saved["output"])
            row_matches &= (correct == saved["correct"] and
                            unsupported == saved["unsupported"])
            rows.append({**saved, "correct": correct,
                         "unsupported": unsupported})
        replayed[arm] = runner.aggregate(rows)
    summary_matches = all(
        replayed[arm][key] == result[arm][key]
        for arm in ("raw", "controlled")
        for key in ("tasks", "correct", "correctness", "unsupported_claims",
                    "by_family", "conflict_correction_correctness"))
    frozen_checks = {
        "tasks": sha256(paths["tasks.json"]) == protocol["tasks_sha256"],
        "controller": sha256(os.path.join(root, "aean", "local_model_v2.py")) ==
                      protocol["controller_sha256"],
        "checkpoint": sha256(os.path.join(root, "data", "lm_tool_sft_v6.pt")) ==
                      protocol["checkpoint_sha256"],
    }
    receipt = {"suite": SUITE, "mode": "saved-output replay; no inference",
               "row_matches": row_matches, "summary_matches": summary_matches,
               "frozen_checks": frozen_checks,
               "replay_match": row_matches and summary_matches and
                               all(frozen_checks.values()),
               "results_sha256_before_receipt": sha256(paths["results.json"])}
    with open(paths["replay.json"], "w", encoding="utf-8", newline="\n") as f:
        json.dump(receipt, f, indent=2, sort_keys=True)
        f.write("\n")
    result["gates"]["replay_match"] = receipt["replay_match"]
    result["eligible_for_default"] = all(result["gates"].values())
    result["default_changed"] = False
    result["replay_receipt"] = "replay.json"
    with open(paths["results.json"], "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
