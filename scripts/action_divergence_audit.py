"""Action-divergence and effective-support audit.

Protocol: action-divergence-effective-sample-v1

Read-only secondary analysis of the ungated trt_w06 decision-audit
step sidecar. It does not measure the defer-gated arm and is not a
promotion gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

PROTOCOL_ID = "action-divergence-effective-sample-v1"
ACTION_NAMES = ["PRICE", "BUILD", "BUY", "HIRE", "FIRE", "RAISE",
                "SPEND", "PARTNER", "PIVOT", "KILL", "WAIT"]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def action_key(row: dict) -> str:
    a = int(row["a_rk"])
    p0 = float(row["p_rk"][0]) if row.get("p_rk") else 0.0
    ru = int(row["a_ru"])
    rp0 = float(row["p_ru"][0]) if row.get("p_ru") else 0.0
    name = ACTION_NAMES[a] if 0 <= a < len(ACTION_NAMES) else str(a)
    rname = ACTION_NAMES[ru] if 0 <= ru < len(ACTION_NAMES) else str(ru)
    return f"{name}(p0={p0:.2f})_vs_rules_{rname}(p0={rp0:.2f})"


def is_price_aggression(row: dict) -> bool:
    return (int(row["a_rk"]) == 0 and float(row["p_rk"][0]) >= 0.6
            and (int(row["a_ru"]) != 0
                 or float(row["p_ru"][0]) < float(row["p_rk"][0])))


def _empty_stats() -> dict[str, Any]:
    return {
        "steps": 0,
        "episodes": set(),
        "divergent_steps": 0,
        "divergent_episodes": set(),
        "deltas": [],
        "episode_delta_sum": defaultdict(float),
        "episode_delta_count": defaultdict(int),
        "positive_mass_by_pair": Counter(),
        "negative_mass_by_pair": Counter(),
        "price_aggressive": {"steps": 0, "positive_mass": 0.0,
                             "negative_mass": 0.0, "net_delta": 0.0},
    }


def _add(st: dict[str, Any], row: dict) -> None:
    ep = (row["table"], row["ep_seed"])
    st["steps"] += 1
    st["episodes"].add(ep)
    if not row.get("diverged"):
        return
    st["divergent_steps"] += 1
    st["divergent_episodes"].add(ep)
    d = row.get("delta")
    if d is None:
        return
    d = float(d)
    st["deltas"].append(d)
    st["episode_delta_sum"][ep] += d
    st["episode_delta_count"][ep] += 1
    key = action_key(row)
    if d > 0:
        st["positive_mass_by_pair"][key] += d
    elif d < 0:
        st["negative_mass_by_pair"][key] += -d
    if is_price_aggression(row):
        pa = st["price_aggressive"]
        pa["steps"] += 1
        pa["net_delta"] += d
        if d > 0:
            pa["positive_mass"] += d
        elif d < 0:
            pa["negative_mass"] += -d


def _finish(st: dict[str, Any]) -> dict[str, Any]:
    deltas = st["deltas"]
    pos = sum(d for d in deltas if d > 0)
    neg = sum(-d for d in deltas if d < 0)
    net = sum(deltas)
    pos_total = sum(st["positive_mass_by_pair"].values())
    neg_total = sum(st["negative_mass_by_pair"].values())
    top_pos = st["positive_mass_by_pair"].most_common(5)
    top_neg = st["negative_mass_by_pair"].most_common(5)
    n_ep = len(st["episodes"])
    n_div_ep = len(st["divergent_episodes"])
    divergence_rate = (st["divergent_steps"] / st["steps"]
                       if st["steps"] else 0.0)
    top_pos_share = (top_pos[0][1] / pos_total
                     if top_pos and pos_total else 0.0)
    top_neg_share = (top_neg[0][1] / neg_total
                     if top_neg and neg_total else 0.0)
    sparse = bool(divergence_rate < 0.50
                  and (top_pos_share >= 0.50 or top_neg_share >= 0.50))
    ep_net = list(st["episode_delta_sum"].values())
    return {
        "steps": st["steps"],
        "episodes": n_ep,
        "divergent_steps": st["divergent_steps"],
        "divergence_rate": divergence_rate,
        "divergent_episodes": n_div_ep,
        "divergent_episode_fraction": n_div_ep / n_ep if n_ep else 0.0,
        "delta_count": len(deltas),
        "delta_mean": net / len(deltas) if deltas else None,
        "positive_delta_mass": pos,
        "negative_delta_mass": neg,
        "net_delta_mass": net,
        "positive_delta_steps": sum(d > 0 for d in deltas),
        "negative_delta_steps": sum(d < 0 for d in deltas),
        "zero_delta_steps": sum(d == 0 for d in deltas),
        "top_positive_mass_pairs": [
            {"pair": k, "mass": v, "share": v / pos_total if pos_total else 0.0}
            for k, v in top_pos],
        "top_negative_mass_pairs": [
            {"pair": k, "mass": v, "share": v / neg_total if neg_total else 0.0}
            for k, v in top_neg],
        "top_positive_pair_share": top_pos_share,
        "top_negative_pair_share": top_neg_share,
        "price_aggressive_divergence": {
            **st["price_aggressive"],
            "positive_mass_share": (st["price_aggressive"]["positive_mass"] / pos_total
                                    if pos_total else 0.0),
            "negative_mass_share": (st["price_aggressive"]["negative_mass"] / neg_total
                                    if neg_total else 0.0),
        },
        "episode_net_delta_positive": sum(x > 0 for x in ep_net),
        "episode_net_delta_negative": sum(x < 0 for x in ep_net),
        "episode_net_delta_zero_or_unscored": n_ep - len(ep_net) + sum(x == 0 for x in ep_net),
        "sparse_support_rule": {
            "divergent_step_rate_below_0.50": divergence_rate < 0.50,
            "top_pair_positive_share_at_least_0.50": top_pos_share >= 0.50,
            "top_pair_negative_share_at_least_0.50": top_neg_share >= 0.50,
            "classification": "SPARSE_EFFECT_SUPPORT" if sparse else "BROAD_OR_MIXED_SUPPORT",
        },
    }


def audit(path: str) -> dict[str, Any]:
    tables = defaultdict(lambda: _empty_stats())
    overall = _empty_stats()
    rows = 0
    required = {"table", "ep_seed", "a_rk", "p_rk", "a_ru", "p_ru",
                "diverged", "delta"}
    with open(path, encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, 1):
            row = json.loads(line)
            missing = required - set(row)
            if missing:
                raise ValueError(f"line {line_no} missing {sorted(missing)}")
            rows += 1
            _add(overall, row)
            _add(tables[row["table"]], row)
    table_out = {name: _finish(st) for name, st in sorted(tables.items())}
    overall_out = _finish(overall)
    sparse_tables = [name for name, t in table_out.items()
                     if t["sparse_support_rule"]["classification"]
                     == "SPARSE_EFFECT_SUPPORT"]
    broad_tables = [name for name, t in table_out.items()
                    if t["sparse_support_rule"]["classification"]
                    != "SPARSE_EFFECT_SUPPORT"]
    classification = (
        "SPARSE_EFFECT_SUPPORT" if len(sparse_tables) >= len(broad_tables)
        and overall_out["sparse_support_rule"]["classification"] == "SPARSE_EFFECT_SUPPORT"
        else "BROAD_OR_MIXED_SUPPORT"
    )
    return {
        "input_path": path,
        "input_sha256": sha256_file(path),
        "rows": rows,
        "tables": table_out,
        "overall": overall_out,
        "classification": classification,
        "sparse_tables": sparse_tables,
        "broad_or_mixed_tables": broad_tables,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/trt_w06_steps.jsonl")
    ap.add_argument("--out", default="data/action_divergence_effective_sample.json")
    args = ap.parse_args(argv)
    t0 = time.time()
    res = audit(args.input)
    out = {
        "protocol": PROTOCOL_ID,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mutates_input_artifact": False,
        "input_semantics": (
            "ungated trt_w06 ranker-PUCT vs rules; not trt_w06_defer. "
            "Counterfactual deltas are simulated paired estimates under rules "
            "follow-on; diagnosis, not a promotion gate."
        ),
        "sparse_support_rule": (
            "SPARSE_EFFECT_SUPPORT iff divergent-step rate <0.50 and either "
            "the top divergent action/parameter pair accounts for >=0.50 of "
            "positive delta mass or >=0.50 of absolute negative delta mass"
        ),
        **res,
        "wall_seconds": time.time() - t0,
    }
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    os.replace(tmp, args.out)
    print(json.dumps({
        "classification": out["classification"],
        "rows": out["rows"],
        "overall_divergence_rate": out["overall"]["divergence_rate"],
        "sparse_tables": out["sparse_tables"],
    }, indent=2))
    print(f"[saved] {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
