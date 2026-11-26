"""X2 looped-deliberation artifact writer (protocol x2-looped-deliberation-v1)."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eval.x2_looped_deliberation import run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true",
                    help="plumbing probe only, NOT the verdict")
    ap.add_argument("--out", default="data/x2_looped_deliberation.json")
    args = ap.parse_args()
    art = run(smoke=args.smoke)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(art, f, indent=1)
    print(json.dumps({"verdict": art["verdict"],
                      "wall_seconds": art["wall_seconds"]}, indent=1))
    print(f"[saved] {args.out}")


if __name__ == "__main__":
    main()
