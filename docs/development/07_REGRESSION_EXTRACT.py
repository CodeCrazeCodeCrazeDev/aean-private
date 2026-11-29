"""Extract suite totals and test IDs from local pytest logs without copying raw evidence."""

import argparse
import json
import re
from pathlib import Path


def summarize(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    totals = lines[-1]
    counts = dict.fromkeys(("failed", "passed", "skipped", "errors", "deselected"), 0)
    for amount, label in re.findall(r"(\d+) (failed|passed|skipped|errors?|deselected)", totals):
        counts["errors" if label == "error" else label] = int(amount)
    if not counts["passed"]:
        raise ValueError(f"no completed suite summary in {path}")
    ids = []
    for line in lines:
        result = re.match(r"^(FAILED|ERROR) (tests/[^ ]+)", line)
        if result:
            ids.append({"status": result[1], "test_id": result[2]})
    seconds = re.search(r" in (\d+\.\d+)s", totals)
    return {"counts": counts, "seconds": float(seconds[1]), "failed_or_error": ids}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("codex_log")
    parser.add_argument("master_log")
    parser.add_argument("candidate_log")
    options = parser.parse_args()
    suites = {
        "codex": summarize(options.codex_log),
        "master": summarize(options.master_log),
        "candidate": summarize(options.candidate_log),
    }
    print(json.dumps(suites, indent=2))
