"""continuous-cash-residual-headroom-audit-v1.

Cheap identifiability/headroom gate before any new sequence-memory model.
The audit asks whether residuals of the true settlement accounting
constructor contain *additional history-dependent* signal after a simple
local ridge correction. It uses no neural training and no real evidence.

Primary logic: if the constructor is already near the next-burn oracle,
or if local state/action features capture the residual as well as longer
history features, there is no cheap evidence for a sequence-memory
bottleneck. This is a synthetic methodological gate, not qualification.
"""
import argparse
import hashlib
import json
import os
import sys
import time
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from awi.collect import collect_records, rev_at              # noqa: E402
from env.economy import BINS_PER_FIELD, EconomyConfig        # noqa: E402

PROTOCOL = "continuous-cash-residual-headroom-audit-v1"
SKIP_ACTIONS = (5, 9)       # RAISE amount hidden; KILL terminal
N_ACTIONS = 11
MIN_ROWS_PER_SPLIT = 100
MECHANISM_SENSITIVITY_RATIO = 0.5
ORACLE_GAP_MIN = 0.01
HISTORY_RELATIVE_GAIN = 0.20
HISTORY_ABSOLUTE_GAIN = 0.005


def cash_bin(value):
    return min(BINS_PER_FIELD - 1,
               max(0, int((value / 5.0) * BINS_PER_FIELD)))


def debin_raw(bin_id):
    return (int(bin_id) + 0.5) / BINS_PER_FIELD * 5.0


def identifiable(rec):
    return (rec["action"] not in SKIP_ACTIONS
            and not rec.get("gated", False)
            and np.isfinite(rec["cash_t"])
            and np.isfinite(rec["cash_next"]))


def constructor_pred(rec, lag, burn_next=False):
    burn = rec["burn_next"] if burn_next else rec["feat"][7] * 2.0
    return (rec["cash_t"] - rec.get("spend", 0.0)
            + rev_at(rec, lag) - burn)


def rows_with_predictions(records, lag):
    rows = []
    for rec in records:
        if not identifiable(rec):
            continue
        actual = rec["cash_next"]
        constr = constructor_pred(rec, lag, burn_next=False)
        oracle = constructor_pred(rec, lag, burn_next=True)
        wrong = constructor_pred(rec, 0, burn_next=False)
        qfloor = debin_raw(cash_bin(actual))
        rows.append({
            "rec": rec,
            "actual": actual,
            "residual": actual - constr,
            "constructor_mae": abs(actual - constr),
            "oracle_nextburn_mae": abs(actual - oracle),
            "wronglag_mae": abs(actual - wrong),
            "persist_mae": abs(actual - rec["cash_t"]),
            "quantization_floor_mae": abs(actual - qfloor),
        })
    return rows


def local_features(rec):
    x = list(rec["feat"])
    one = [0.0] * N_ACTIONS
    one[int(rec["action"])] = 1.0
    return x + one + list(rec["params"])


def history_features(rec):
    x = local_features(rec)
    # Billed-revenue history available at decision time, normalized like obs.
    for lag in range(1, 7):
        idx = rec["t"] - lag
        x.append(rec["rev_seq"][idx] / 5.0 if 0 <= idx < len(rec["rev_seq"]) else 0.0)
    # Realized action history only; the current candidate/action is already in
    # local features. Missing warm-up months are zero-padded.
    hist = list(rec["act_seq"][:-1])
    for lag in range(1, 7):
        one = [0.0] * N_ACTIONS
        idx = len(hist) - lag
        if idx >= 0:
            one[int(hist[idx][0])] = 1.0
        x.extend(one)
    return x


def fit_ridge(X, y, lam=1.0):
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    Xb = np.hstack([X, np.ones((len(X), 1))])
    A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
    return np.linalg.solve(A, Xb.T @ y)


def pred_ridge(W, X):
    X = np.asarray(X, dtype=float)
    Xb = np.hstack([X, np.ones((len(X), 1))])
    return Xb @ W


def mean(xs):
    return float(np.mean(xs)) if xs else None


def summarize_basic(rows):
    return {
        "rows": len(rows),
        "constructor_mae": mean([r["constructor_mae"] for r in rows]),
        "oracle_nextburn_mae": mean([r["oracle_nextburn_mae"] for r in rows]),
        "wronglag_mae": mean([r["wronglag_mae"] for r in rows]),
        "persist_mae": mean([r["persist_mae"] for r in rows]),
        "quantization_floor_mae": mean([r["quantization_floor_mae"] for r in rows]),
        "residual_mean": mean([r["residual"] for r in rows]),
        "residual_abs_p50": float(np.median([abs(r["residual"]) for r in rows])) if rows else None,
        "residual_abs_p90": float(np.quantile([abs(r["residual"]) for r in rows], 0.9)) if rows else None,
    }


def eval_delay(delay, args):
    train_rows = []
    eval_rows = []
    for seed in args.train_seeds:
        recs = collect_records(args.train_episodes, seed=seed,
                               horizon=args.horizon,
                               cfg=EconomyConfig(
                                   horizon_months=args.horizon,
                                   settle_delay_months=delay,
                                   seed=seed),
                               capture_spends=False)
        train_rows.extend(rows_with_predictions(recs, delay))
    for seed in args.eval_seeds:
        recs = collect_records(args.eval_episodes, seed=seed,
                               horizon=args.horizon,
                               cfg=EconomyConfig(
                                   horizon_months=args.horizon,
                                   settle_delay_months=delay,
                                   seed=seed),
                               capture_spends=False)
        eval_rows.extend(rows_with_predictions(recs, delay))

    ytr = [r["residual"] for r in train_rows]
    yev = np.array([r["residual"] for r in eval_rows], dtype=float)
    out = {"train": summarize_basic(train_rows),
           "eval": summarize_basic(eval_rows)}
    if len(train_rows) >= MIN_ROWS_PER_SPLIT and len(eval_rows) >= MIN_ROWS_PER_SPLIT:
        Xl_tr = [local_features(r["rec"]) for r in train_rows]
        Xh_tr = [history_features(r["rec"]) for r in train_rows]
        Xl_ev = [local_features(r["rec"]) for r in eval_rows]
        Xh_ev = [history_features(r["rec"]) for r in eval_rows]
        Wl = fit_ridge(Xl_tr, ytr)
        Wh = fit_ridge(Xh_tr, ytr)
        pl = pred_ridge(Wl, Xl_ev)
        ph = pred_ridge(Wh, Xh_ev)
        base_mae = float(np.mean(np.abs(yev)))
        local_corr = np.abs(yev - pl)
        hist_corr = np.abs(yev - ph)
        local_mae = float(np.mean(local_corr))
        hist_mae = float(np.mean(hist_corr))
        hist_gain = local_mae - hist_mae
        out["residual_regression"] = {
            "train_rows": len(train_rows), "eval_rows": len(eval_rows),
            "base_residual_mae": base_mae,
            "local_corrected_mae": local_mae,
            "history_corrected_mae": hist_mae,
            "local_gain_over_base": base_mae - local_mae,
            "history_gain_over_local": hist_gain,
            "history_relative_gain_over_local": (hist_gain / local_mae
                                                 if local_mae > 1e-12 else 0.0),
            "history_target_corr": float(np.corrcoef(ph, yev)[0, 1])
            if len(yev) > 2 and np.std(ph) > 1e-12 and np.std(yev) > 1e-12 else None,
        }
    else:
        out["residual_regression"] = {
            "train_rows": len(train_rows), "eval_rows": len(eval_rows),
            "insufficient_rows": True,
        }
    ev = out["eval"]
    rr = out["residual_regression"]
    sensitivity = (ev["wronglag_mae"] is not None and ev["constructor_mae"] is not None
                   and ev["constructor_mae"] <= MECHANISM_SENSITIVITY_RATIO * ev["wronglag_mae"])
    oracle_gap = (ev["constructor_mae"] - ev["oracle_nextburn_mae"]
                  if ev["constructor_mae"] is not None and ev["oracle_nextburn_mae"] is not None
                  else None)
    history_gain = rr.get("history_gain_over_local")
    history_rel = rr.get("history_relative_gain_over_local")
    history_signal = (history_gain is not None
                      and history_gain >= HISTORY_ABSOLUTE_GAIN
                      and history_rel is not None
                      and history_rel >= HISTORY_RELATIVE_GAIN)
    out["gates"] = {
        "mechanism_sensitive": bool(sensitivity),
        "oracle_gap": oracle_gap,
        "oracle_gap_material": oracle_gap is not None and oracle_gap >= ORACLE_GAP_MIN,
        "history_signal": bool(history_signal),
        "enough_rows": not rr.get("insufficient_rows", False),
    }
    return out


def classify(report):
    delays = report["delays"]
    sensitivity_ok = all(delays[d]["gates"]["mechanism_sensitive"] for d in ("3", "6"))
    rows_ok = all(delays[d]["gates"]["enough_rows"] for d in ("3", "6"))
    history_any = any(delays[d]["gates"]["history_signal"] for d in ("3", "6"))
    if not sensitivity_ok or not rows_ok:
        verdict = "RESIDUAL_AUDIT_INCONCLUSIVE_ENDPOINT_NOT_SENSITIVE_OR_ROWS"
    elif history_any:
        verdict = "SEQUENCE_MEMORY_HEADROOM_POSSIBLE_CHEAP_SIGNAL"
    else:
        verdict = "NO_CHEAP_ONE_STEP_SEQUENCE_MEMORY_HEADROOM_DETECTED"
    return {"mechanism_sensitivity_ok": sensitivity_ok,
            "rows_ok": rows_ok,
            "history_signal_any": history_any,
            "verdict": verdict}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/continuous_cash_residual_audit.json")
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-episodes", type=int, default=10)
    ap.add_argument("--eval-episodes", type=int, default=10)
    ap.add_argument("--train-seeds", type=int, nargs="+", default=[40, 41, 42])
    ap.add_argument("--eval-seeds", type=int, nargs="+", default=[52000, 52001, 52002, 52003])
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        args.train_episodes = args.eval_episodes = 3
        args.train_seeds = [40]
        args.eval_seeds = [52000]
        args.out = "data/continuous_cash_residual_audit_smoke.json"

    t0 = time.time()
    delays = {}
    for delay in (3, 6):
        print(f" [audit] delay {delay}", flush=True)
        delays[str(delay)] = eval_delay(delay, args)
    report = {
        "protocol": PROTOCOL,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "wall_seconds": time.time() - t0,
        "scope": "synthetic continuous-cash residual/headroom gate only; no neural training; no real evidence",
        "decision_rule": {
            "mechanism_sensitivity": "constructor MAE <= 0.5 * wrong-lag MAE in both delays",
            "history_signal": "history-corrected residual improves on local-corrected residual by >=20% relative and >=0.005 raw cash units in either delay",
            "scope_bound": "one-step settlement-accounting residuals only; multistep future-revenue prediction and non-settlement memory are separate questions",
            "interpretation": "the gate tests cheap linearly visible history headroom only; failure does not prove every nonlinear sequence model impossible",
        },
        "delays": delays,
        "args": vars(args),
        "smoke": bool(args.smoke),
    }
    report["classification"] = classify(report)
    report["verdict"] = ("SMOKE_NO_SCIENTIFIC_VERDICT" if args.smoke
                         else report["classification"]["verdict"])
    payload = json.dumps(report, indent=1)
    report["artifact_sha256_before_write"] = hashlib.sha256(payload.encode()).hexdigest()
    with open(args.out, "w") as f:
        json.dump(report, f, indent=1)
    print(json.dumps({"verdict": report["verdict"], "out": args.out,
                      "wall_seconds": report["wall_seconds"],
                      "classification": report["classification"]}, indent=1))


if __name__ == "__main__":
    main()
