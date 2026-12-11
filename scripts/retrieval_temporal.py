"""Runner for retrieval-temporal-v1. Writes data/retrieval_temporal.json.
Usage: PYTHONPATH=. python scripts/retrieval_temporal.py [--smoke]"""
import json
import sys

from eval.retrieval_temporal import run, run_with_sensitivity, PROTOCOL_ID


def main():
    if "--smoke" in sys.argv:
        art = run()
        print("smoke ok — verdict:", art["verdict"]["verdict"],
              "| cases:", art["cases"],
              "| wall:", art["wall_seconds"])
        return
    art = run_with_sensitivity()
    path = "data/retrieval_temporal.json"
    with open(path, "w") as f:
        json.dump(art, f, indent=1)
    print("protocol:", PROTOCOL_ID)
    print("verdict:", art["verdict"]["verdict"])
    print("lexret temporal acc:",
          art["arms"]["lexret"]["metrics"]["acc_temporal"])
    print("tr    temporal acc:",
          art["arms"]["temporalret"]["metrics"]["acc_temporal"])
    print("tr    abstention:",
          art["arms"]["temporalret"]["metrics"]["abstention_correctness"])
    print("tr    regression:",
          art["arms"]["temporalret"]["metrics"]["acc_regression"])
    print("sensitivity:", art["verdicts_across_seeds"])
    print("wall_seconds:", art["wall_seconds"])
    print("artifact:", path)


if __name__ == "__main__":
    main()
