"""Run the MoonViT pathway probe the first time the box can hold it.

Polls free RAM every --interval seconds (default 120) up to --hours
(default 6). When available memory >= --min-gb (default 1.1, margin
above the probe's own 1.0GB gate), runs run_vision_probe_isolated and
writes data/vision_probe_result.json, then exits. If the window
expires it writes the last refusal instead -- the outcome is recorded
either way, not silently dropped.

    PYTHONPATH=. python scripts/vision_probe_when_free.py
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-gb", type=float, default=1.1)
    ap.add_argument("--interval", type=int, default=120)
    ap.add_argument("--hours", type=float, default=6.0)
    ap.add_argument("--out", default="data/vision_probe_result.json")
    args = ap.parse_args()

    import psutil
    from eval.local_model_battery import run_vision_probe_isolated

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mp = os.path.join(repo_root, "data", "moonvit_v2.safetensors")
    deadline = time.time() + args.hours * 3600
    result = None
    while time.time() < deadline:
        avail = psutil.virtual_memory().available / 1e9
        if avail >= args.min_gb:
            result = run_vision_probe_isolated(mp, 128)
            if result.get("evidence") == "measured" or \
                    "insufficient free RAM" not in \
                    str(result.get("reason", "")):
                break
        result = {"evidence": "not_run",
                  "reason": f"window expired or still waiting; last "
                            f"free RAM {avail:.2f}GB",
                  "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        time.sleep(args.interval)

    out = os.path.join(repo_root, args.out)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
