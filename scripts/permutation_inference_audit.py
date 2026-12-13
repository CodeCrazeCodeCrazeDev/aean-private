"""Exact paired sign-flip audit of stored promotion statistics.

Protocol: permutation-inference-audit-v1

This is a read-only secondary analysis. It recomputes the inferential
step used by canonical-verdict-style artifacts from the stored paired
per-seed deltas. It never overwrites those artifacts and never treats a
synthetic promotion as real-world qualification.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
import time
from datetime import datetime, timezone
from typing import Any

from scripts.canonical_verdict import MIN_DELTA, holm_adjust

PROTOCOL_ID = "permutation-inference-audit-v1"
DEFAULT_ARTIFACTS = [
    "data/canonical_verdict.json",
    "data/ranker_ordering_eval.json",
    "data/ranker_ordering_eval_defer.json",
    "data/ranker_ordering_eval_defer_repl.json",
]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def exact_signflip_p(deltas: list[float]) -> dict[str, Any]:
    """Exact two-sided sign-flip permutation p for paired deltas.

    Zeros carry no sign information and are excluded from the sign
    assignments. The observed statistic is the sum (equivalently mean,
    because n is fixed within a cell). This is exact conditional on the
    observed absolute differences and the sign-exchangeability null; it
    is not a randomization proof unless that null is scientifically
    appropriate.
    """
    vals = [float(x) for x in deltas]
    nonzero = [x for x in vals if x != 0.0]
    observed = sum(vals)
    out = {
        "n_total": len(vals),
        "n_nonzero": len(nonzero),
        "n_zero": len(vals) - len(nonzero),
        "observed_sum": observed,
        "exact_p": float("nan"),
        "assignments": 0,
        "extreme_assignments": 0,
        "structural_zero_tie": not nonzero,
    }
    if not nonzero:
        return out
    n = len(nonzero)
    total = 0
    extreme = 0
    target = abs(observed)
    # n is 12 or 16 in the audited canonical artifacts; exhaustive is cheap.
    for signs in itertools.product((1.0, -1.0), repeat=n):
        total += 1
        stat = sum(s * x for s, x in zip(signs, nonzero))
        if abs(stat) >= target - 1e-12:
            extreme += 1
    out.update({
        "exact_p": extreme / total,
        "assignments": total,
        "extreme_assignments": extreme,
    })
    return out


def audit_artifact(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    cells = []
    flat = []
    for arm, per_table in sorted(data.get("deltas", {}).items()):
        for table, cell in sorted(per_table.items()):
            deltas = cell.get("per_seed_deltas")
            if not isinstance(deltas, list) or not deltas:
                raise ValueError(f"{path}:{arm}/{table} missing per_seed_deltas")
            exact = exact_signflip_p(deltas)
            flat.append((arm, table, exact["exact_p"]))
            cells.append({
                "arm": arm,
                "table": table,
                "delta_mean": cell.get("delta_mean"),
                "n_paired_cells": cell.get("n_paired_cells"),
                "normal_p_raw": cell.get("p_raw"),
                "normal_p_holm": cell.get("p_holm"),
                "normal_significant_win": bool(cell.get("significant_win")),
                "normal_significant_loss": bool(cell.get("significant_loss")),
                "exact": exact,
            })
    adj = holm_adjust([p for _, _, p in flat])
    exact_by_key = {}
    for (arm, table, _), padj in zip(flat, adj):
        exact_by_key[(arm, table)] = padj

    flips = []
    for cell in cells:
        key = (cell["arm"], cell["table"])
        padj = exact_by_key[key]
        mean = float(cell["delta_mean"])
        win = mean >= MIN_DELTA and not math.isnan(padj) and padj < 0.05
        loss = mean < 0 and not math.isnan(padj) and padj < 0.05
        cell["exact_p_raw"] = cell["exact"]["exact_p"]
        cell["exact_p_holm"] = padj
        cell["exact_significant_win"] = win
        cell["exact_significant_loss"] = loss
        cell["significance_label_flip"] = (
            win != cell["normal_significant_win"]
            or loss != cell["normal_significant_loss"]
        )
        if cell["significance_label_flip"]:
            flips.append({
                "arm": cell["arm"], "table": cell["table"],
                "normal": {"win": cell["normal_significant_win"],
                           "loss": cell["normal_significant_loss"],
                           "p_holm": cell["normal_p_holm"]},
                "exact": {"win": win, "loss": loss, "p_holm": padj},
            })
    return {
        "path": path,
        "sha256": sha256_file(path),
        "source_protocol": (data.get("protocol") or {}).get("id"),
        "cells": cells,
        "cell_count": len(cells),
        "significance_label_flips": flips,
        "zero_tie_cells": [
            {"arm": c["arm"], "table": c["table"]}
            for c in cells if c["exact"]["structural_zero_tie"]
        ],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifacts", default=",".join(DEFAULT_ARTIFACTS))
    ap.add_argument("--out", default="data/permutation_inference_audit.json")
    args = ap.parse_args(argv)

    t0 = time.time()
    paths = [p for p in args.artifacts.split(",") if p]
    audits = [audit_artifact(p) for p in paths]
    flips = [f for a in audits for f in a["significance_label_flips"]]
    zero_ties = sum(len(a["zero_tie_cells"]) for a in audits)
    verdict = (
        "STATISTICALLY_UNSTABLE_PRIOR" if flips else
        "INFERENCE_STABLE_WITHIN_SCOPE"
    )
    out = {
        "protocol": PROTOCOL_ID,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mutates_input_artifacts": False,
        "min_delta": MIN_DELTA,
        "alpha": 0.05,
        "interpretation_boundary": (
            "methodological audit of stored synthetic artifacts only; not "
            "independent qualification, not real-world evidence, and not a "
            "repair of adaptive-design bias or simulator validity"
        ),
        "artifacts": audits,
        "overall": {
            "artifact_count": len(audits),
            "cell_count": sum(a["cell_count"] for a in audits),
            "significance_label_flip_count": len(flips),
            "significance_label_flips": flips,
            "zero_tie_cell_count": zero_ties,
            "verdict": verdict,
        },
        "wall_seconds": time.time() - t0,
    }
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    os.replace(tmp, args.out)
    print(json.dumps(out["overall"], indent=2))
    print(f"[saved] {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
