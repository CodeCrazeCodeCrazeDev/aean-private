"""Small-task intelligence battery (IBR document §8).

Four frozen, reproducible probes that measure whether AEAN's statistical
layer can solve the small tasks its decision loop actually needs —
each with a trivial baseline it must beat, frozen train/test splits, and
a learning curve (metric vs train-set fraction) to separate "not enough
data" from "representation limit".

  T1 insolvency     -- will this venture die within the remaining horizon?
                       baseline: majority class   learned: ridge prob.
  T2 demand shift   -- does regime change next step?
                       baseline: always "no shift"  learned: ridge prob.
  T3 churn direction -- churn up / flat / down next step?
                       baseline: persist ("flat") learned: 3-way ridge
  T4 intervention   -- revenue effect of PRICE-UP vs WAIT at a state,
                       scored against paired do() ground truth
                       baseline: zero / train-mean  learned: ridge

Splits are FROZEN: train seeds TRAIN_SEED_BASE+i, test seeds
TEST_SEED_BASE+i, episodes round-robin across the three env configs used
by the forecast experiments (default / tom-2 / citizens-64). Nothing
here is a real-world claim -- every number is synthetic-local.

    PYTHONPATH=. python scripts/small_task_battery.py \
        --out data/small_task_battery_v1.json
"""
import argparse
import json
import random
import statistics
import time

import numpy as np

from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes
from env.trajectories import scripted_founder

CONFIGS = [EconomyConfig(),
           EconomyConfig(tom_competitors=2),
           EconomyConfig(citizen_population=64)]
TRAIN_SEED_BASE = 8200          # frozen split
TEST_SEED_BASE = 9100           # frozen split -- disjoint from train
HORIZON = 20
EXPLORE_FRAC = 0.5
FRACTIONS = [0.25, 0.5, 1.0]    # learning-curve points
PRICE_UP = (0, [0.9, 0.0, 0.0, 0.0])
WAIT = (10, [0.0] * 4)

# raw-feature indices (env.economy obs_features ordering)
I_CASH, I_CHURN, I_REGIME, I_REV = 0, 8, 13, 6


def collect(split_seed_base: int, n_episodes: int) -> list:
    """Step-level records: raw feature vector at t, next-step scalars,
    and post-hoc insolvency label. Frozen: seed = base + episode index,
    config = round-robin."""
    recs = []
    for ep in range(n_episodes):
        rng = random.Random(split_seed_base + ep)
        cfg = CONFIGS[ep % len(CONFIGS)]
        env = EconomyEnv(EconomyConfig(
            **{**vars(cfg), "seed": split_seed_base + ep}))
        env.reset(axes=sample_axes(rng))
        steps = []
        for _ in range(HORIZON):
            f = env.obs_features()[0].tolist()
            prev = env.state
            churn_t, reg_t = prev.churn, env.regime
            if rng.random() < EXPLORE_FRAC:
                a = rng.randint(0, 9)
                p = [rng.random() * 0.8] * 4
            else:
                a, p = scripted_founder(prev, rng)
            _, _, done, info = env.step(a, p)
            steps.append({
                "feat": f, "churn_t": churn_t, "reg_t": reg_t,
                "churn_t1": prev.churn, "reg_t1": env.regime,
                "rev_t": prev.revenue,
                "dead_here": bool(info.get("death")), "done": done})
            if done:
                break
        died = any(s["dead_here"] for s in steps)
        for s in steps:
            s["dies_within_horizon"] = died          # post-hoc label
            s["episode"] = ep
        recs += steps
    return recs


def _ridge_fit(X: np.ndarray, Y: np.ndarray, lam: float = 1.0) -> np.ndarray:
    Xb = np.hstack([X, np.ones((len(X), 1))])
    A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
    return np.linalg.solve(A, Xb.T @ Y)


def _ridge_pred(X: np.ndarray, W: np.ndarray) -> np.ndarray:
    return np.hstack([X, np.ones((len(X), 1))]) @ W


def _subsample(recs: list, frac: float) -> list:
    """Deterministic stride subsample -- the SAME nested prefix at every
    fraction so curve points are comparable."""
    k = max(1, round(1.0 / frac))
    out = [r for i, r in enumerate(recs) if i % k == 0]
    return out or recs[:1]


def _bal_acc(y_true: list, y_pred: list) -> float:
    cls = sorted(set(y_true))
    recs = []
    for c in cls:
        idx = [i for i, y in enumerate(y_true) if y == c]
        if idx:
            recs.append(sum(y_pred[i] == c for i in idx) / len(idx))
    return sum(recs) / len(recs) if recs else float("nan")


def _binary_task(train: list, test: list, y_of) -> dict:
    """Majority-class baseline vs ridge probability (clipped [0,1])."""
    rows = {}
    for name, tr in [("full", train)] + [(f"{f:.2f}", _subsample(train, f))
                                       for f in FRACTIONS[:-1]]:
        tr_y = [y_of(r) for r in tr]
        pos = sum(tr_y) / len(tr_y)
        maj = 1 if pos >= 0.5 else 0
        W = _ridge_fit(np.array([r["feat"] for r in tr]),
                       np.array(tr_y, dtype=float))
        p = np.clip(_ridge_pred(np.array([r["feat"] for r in test]), W),
                    0.0, 1.0)
        te_y = [y_of(r) for r in test]
        ridge_pred = [1 if v >= 0.5 else 0 for v in p]
        maj_pred = [maj] * len(te_y)
        rows[name] = {
            "n_train": len(tr), "train_pos_rate": round(pos, 4),
            "baseline_majority": {
                "bal_acc": round(_bal_acc(te_y, maj_pred), 4),
                "brier": round(float(np.mean(
                    [(maj - y) ** 2 for y in te_y])), 4)},
            "ridge": {
                "bal_acc": round(_bal_acc(te_y, ridge_pred), 4),
                "brier": round(float(np.mean(
                    [(v - y) ** 2 for v, y in zip(p, te_y)])), 4)}}
    return rows


def _churn_task(train: list, test: list, eps: float = 1e-6) -> dict:
    def y_of(r):
        d = r["churn_t1"] - r["churn_t"]
        return 1 if d > eps else (-1 if d < -eps else 0)
    rows = {}
    for name, tr in [("full", train)] + [(f"{f:.2f}", _subsample(train, f))
                                       for f in FRACTIONS[:-1]]:
        tr_y = np.array([y_of(r) for r in tr])
        Y = np.zeros((len(tr), 3))
        Y[np.arange(len(tr)), tr_y + 1] = 1.0
        W = _ridge_fit(np.array([r["feat"] for r in tr]), Y)
        p = _ridge_pred(np.array([r["feat"] for r in test]), W)
        ridge_pred = (p.argmax(axis=1) - 1).tolist()
        te_y = [y_of(r) for r in test]
        persist = [0] * len(te_y)                    # persist predicts flat
        rows[name] = {
            "n_train": len(tr),
            "class_rates_train": {str(c): round(float(
                np.mean(tr_y == c)), 4) for c in (-1, 0, 1)},
            "baseline_persist": {
                "acc": round(float(np.mean(
                    [a == b for a, b in zip(persist, te_y)])), 4),
                "bal_acc": round(_bal_acc(te_y, persist), 4)},
            "ridge": {
                "acc": round(float(np.mean(
                    [a == b for a, b in zip(ridge_pred, te_y)])), 4),
                "bal_acc": round(_bal_acc(te_y, ridge_pred), 4)}}
    return rows


def _rev_delta(cfg: EconomyConfig, snap, action) -> float:
    env = EconomyEnv(cfg)
    env.restore(snap)
    before = env.state.revenue
    env.step(*action)
    return env.state.revenue - before


def _intervention_task(train_states: list, test_states: list,
                       cfg: EconomyConfig) -> dict:
    """Paired do() ground truth; estimators: zero / train mean / ridge."""
    def truths(states):
        return [(_rev_delta(cfg, s, PRICE_UP) - _rev_delta(cfg, s, WAIT),
                 f) for s, f in states]

    tr_pairs = truths(train_states)
    te_pairs = truths(test_states)
    te_truth = [t for t, _ in te_pairs]
    Xte = np.array([f for _, f in te_pairs])

    mean_eff = statistics.mean(t for t, _ in tr_pairs)
    W = _ridge_fit(np.array([f for _, f in tr_pairs]),
                   np.array([t for t, _ in tr_pairs]))
    ridge_pred = _ridge_pred(Xte, W).tolist()

    def rmse(pred):
        return float(np.mean([(p - t) ** 2
                              for p, t in zip(pred, te_truth)])) ** 0.5

    return {
        "n_train": len(tr_pairs), "n_test": len(te_pairs),
        "truth_mean": round(mean_eff, 5),
        "truth_se": round(statistics.pstdev(te_truth)
                          / len(te_truth) ** 0.5, 5),
        "baseline_zero": {"rmse": round(rmse([0.0] * len(te_truth)), 5)},
        "baseline_mean": {"rmse": round(rmse([mean_eff] * len(te_truth)),
                                      5)},
        "ridge": {"rmse": round(rmse(ridge_pred), 5),
                  "bias": round(float(np.mean(
                      [p - t for p, t in zip(ridge_pred, te_truth)])), 5)},
        "note": "rmse on the truth scale; ridge < mean indicates "
                "state-conditional effect structure captured"}


def _collect_states(n_episodes: int, seed_base: int) -> list:
    """(snapshot, raw-feature) pairs under a WAIT rollout for the
    paired-do() intervention task."""
    out = []
    for ep in range(n_episodes):
        cfg = CONFIGS[ep % len(CONFIGS)]
        env = EconomyEnv(EconomyConfig(
            **{**vars(cfg), "seed": seed_base + ep}))
        env.reset(axes=sample_axes(random.Random(seed_base + ep)))
        for _ in range(HORIZON):
            out.append((env.snapshot(), env.obs_features()[0].tolist()))
            env.step(*WAIT)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/small_task_battery_v1.json")
    ap.add_argument("--train-episodes", type=int, default=30)
    ap.add_argument("--test-episodes", type=int, default=15)
    ap.add_argument("--intv-episodes", type=int, default=8)
    args = ap.parse_args()
    t0 = time.time()

    print("collecting train/test trajectories (frozen seeds)...")
    train = collect(TRAIN_SEED_BASE, args.train_episodes)
    test = collect(TEST_SEED_BASE, args.test_episodes)
    print(f"  train {len(train)} steps | test {len(test)} steps")

    t1 = _binary_task(train, test, lambda r: int(r["dies_within_horizon"]))
    t2 = _binary_task(train, test, lambda r: int(r["reg_t1"] != r["reg_t"]))
    t3 = _churn_task(train, test)

    print("computing paired do() ground truth for intervention task...")
    tr_states = _collect_states(args.intv_episodes, TRAIN_SEED_BASE + 400)
    te_states = _collect_states(args.intv_episodes, TEST_SEED_BASE + 400)
    t4 = _intervention_task(tr_states, te_states, EconomyConfig())

    result = {
        "artifact": "small-task-battery-v1",
        "evidence_label": "[MEASURED synthetic-local]",
        "scope": "task probes in a synthetic env; learnable structure "
                 "here does not imply real-world skill",
        "frozen_split": {"train_seed_base": TRAIN_SEED_BASE,
                         "test_seed_base": TEST_SEED_BASE,
                         "horizon": HORIZON,
                         "configs": ["default", "tom-2", "citizens-64"],
                         "explore_frac": EXPLORE_FRAC},
        "tasks": {
            "T1_insolvency": {"label": "dies within remaining horizon",
                              "rows": t1},
            "T2_demand_shift": {"label": "regime changes next step",
                                "rows": t2},
            "T3_churn_direction": {"label": "churn -1/0/+1",
                                   "rows": t3},
            "T4_intervention_effect": t4},
        "neural_arm": "[NOT RUN] task-specific neural probes deferred -- "
                      "field-level neural-vs-ridge comparison already "
                      "measured in data/forecast_calibration_v1.json "
                      "and data/ibr_x6_scaling.json",
        "wall_seconds": round(time.time() - t0, 1)}
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, indent=1)
    print(f"results -> {args.out}  ({result['wall_seconds']}s)")
    for name, task in (("T1", t1), ("T2", t2), ("T3", t3)):
        r = task["full"]
        base = r.get("baseline_majority") or r.get("baseline_persist")
        print(f"  {name}: baseline bal_acc {base['bal_acc']:.3f} -> "
              f"ridge {r['ridge']['bal_acc']:.3f}")
    print(f"  T4: zero rmse {t4['baseline_zero']['rmse']:.4f} | "
          f"mean {t4['baseline_mean']['rmse']:.4f} | "
          f"ridge {t4['ridge']['rmse']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
