"""Runner for answerer-temporal-v1. Writes data/answerer_temporal.json.
Usage: PYTHONPATH=. python scripts/answerer_temporal.py [--smoke]"""
import json
import sys

from eval.answerer_temporal import run, run_with_sensitivity, PROTOCOL_ID


def main():
    if "--smoke" in sys.argv:
        art = run()
        print("smoke ok — verdict:", art["verdict"]["verdict"],
              "| cases:", art["cases"],
              "| wall:", art["wall_seconds"])
        return
    art = run_with_sensitivity()
    path = "data/answerer_temporal.json"
    with open(path, "w") as f:
        json.dump(art, f, indent=1)
    print("protocol:", PROTOCOL_ID)
    print("verdict:", art["verdict"]["verdict"])
    print("lex temporal acc:",
          art["arms"]["lex"]["metrics"]["acc_temporal"])
    print("ta  temporal acc:",
          art["arms"]["temporal"]["metrics"]["acc_temporal"])
    print("ta  abstention:",
          art["arms"]["temporal"]["metrics"]["abstention_correctness"])
    print("ta  regression:",
          art["arms"]["temporal"]["metrics"]["acc_regression"])
    print("sensitivity:", art["verdicts_across_seeds"])
    print("wall_seconds:", art["wall_seconds"])
    print("artifact:", path)


if __name__ == "__main__":
    main()
