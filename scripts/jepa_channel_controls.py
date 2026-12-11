"""jepa-channel-controls-v1 -- simple-control falsifier for the JEPA
channel-consistency input-integrity gate.

The frozen ``channel_gate_probe`` artifact measured JEPA flag rates but
did not compare them with cheap non-neural manifold/density controls.
This script reproduces the probe's evaluation inputs exactly and scores
those same inputs with four simple controls:

* marginal_nll -- per-field empirical bin frequency;
* pairwise_nll -- smoothed pairwise field-bin co-occurrence;
* knn_dist -- mean distance to the k nearest training states;
* pca_recon -- linear PCA reconstruction error.

The primary comparison is predeclared against ``knn_dist``.  This is a
screening falsifier, not independent architecture qualification: the
frozen artifact contains aggregate JEPA rates, not per-sample scores, so
paired significance requires the optional retraining path or a future
checkpoint-preserving protocol.

    PYTHONPATH=. python scripts/jepa_channel_controls.py \
        --out data/jepa_channel_controls.json
"""
import argparse
import hashlib
import json
import os

import numpy as np

from env.economy import BINS_PER_FIELD, N_STATE_FIELDS
from training.wm_pretrain import collect_pairs, collect_pairs_mixed

PROTOCOL_ID = "jepa-channel-controls-v1"
CONDITIONS = ["clean", "bin_flip", "field_zero", "scramble3", "extreme"]
SMALL_CORRUPTIONS = ["bin_flip", "field_zero", "scramble3"]
CONTROL_NAMES = ["schema_invalid", "marginal_nll", "pairwise_nll",
                 "knn_dist", "pca_recon"]
F, B = N_STATE_FIELDS, BINS_PER_FIELD


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def obs_matrix(pairs):
    """(n, F) normalized bin values in [0,1] from token observations."""
    toks = np.stack([c[0].numpy()[0] for c in pairs]).astype(np.int64)
    if toks.shape[1] != F:
        raise ValueError(f"expected {F} state fields, got {toks.shape[1]}")
    fields = np.arange(F) * B
    bins = toks - fields
    if (bins < 0).any() or (bins >= B).any():
        raise ValueError("observation token outside its field bin range")
    return bins.astype(np.float64) / float(B - 1), bins


def fit_marginal(train_bins, alpha=0.5):
    counts = np.zeros((F, B), dtype=np.float64)
    for f in range(F):
        counts[f] += np.bincount(train_bins[:, f], minlength=B)
    probs = (counts + alpha) / (counts.sum(axis=1, keepdims=True) + alpha * B)
    return {"log_probs": np.log(probs)}


def score_marginal(model, bins):
    lp = model["log_probs"]
    return -np.mean(lp[np.arange(F)[None, :], bins], axis=1)


def fit_pairwise(train_bins, alpha=0.25):
    pairs = [(i, j) for i in range(F) for j in range(i + 1, F)]
    tables = []
    for i, j in pairs:
        idx = train_bins[:, i] * B + train_bins[:, j]
        cnt = np.bincount(idx, minlength=B * B).astype(np.float64)
        prob = (cnt + alpha) / (cnt.sum() + alpha * B * B)
        tables.append(np.log(prob))
    return {"pairs": pairs, "tables": tables}


def score_pairwise(model, bins):
    out = np.zeros(len(bins), dtype=np.float64)
    for (i, j), table in zip(model["pairs"], model["tables"]):
        out -= table[bins[:, i] * B + bins[:, j]]
    return out / max(1, len(model["pairs"]))


def fit_knn(train_x):
    return {"train": np.asarray(train_x, dtype=np.float64)}


def score_knn(model, x, k=5):
    tr = model["train"]
    k = max(1, min(int(k), len(tr)))
    out = []
    for start in range(0, len(x), 128):
        xb = x[start:start + 128]
        d2 = ((xb[:, None, :] - tr[None, :, :]) ** 2).sum(axis=2)
        part = np.partition(d2, k - 1, axis=1)[:, :k]
        out.append(np.sqrt(np.maximum(part, 0.0)).mean(axis=1))
    return np.concatenate(out)


def fit_pca(train_x, n_components=8):
    x = np.asarray(train_x, dtype=np.float64)
    mean = x.mean(axis=0)
    xc = x - mean
    _, _, vt = np.linalg.svd(xc, full_matrices=False)
    ncomp = max(1, min(int(n_components), vt.shape[0]))
    return {"mean": mean, "components": vt[:ncomp]}


def score_pca(model, x):
    xc = x - model["mean"]
    proj = (xc @ model["components"].T) @ model["components"]
    return ((xc - proj) ** 2).mean(axis=1)


def control_scorer(name, train_x, train_bins):
    """Return a scoring callable without refitting per call.

    Scorers accept ``(x, bins, invalid)``.  Distributional controls use
    clipped field-local bins; schema_invalid directly exposes whether any
    token violates the positional encoding contract.
    """
    if name == "schema_invalid":
        return lambda x, b, invalid: invalid.astype(np.float64)
    if name == "marginal_nll":
        model = fit_marginal(train_bins)
        return lambda x, b, invalid: score_marginal(model, b)
    if name == "pairwise_nll":
        model = fit_pairwise(train_bins)
        return lambda x, b, invalid: score_pairwise(model, b)
    if name == "knn_dist":
        model = fit_knn(train_x)
        return lambda x, b, invalid: score_knn(model, x)
    if name == "pca_recon":
        model = fit_pca(train_x)
        return lambda x, b, invalid: score_pca(model, x)
    raise ValueError(f"unknown control {name}")


def corruption_obs(pairs, condition):
    """Observations under the exact channel_gate_probe corruption RNG."""
    if condition == "clean":
        return [c[0] for c in pairs]
    from scripts.channel_gate_probe import make_corruptor
    fn = make_corruptor(condition, seed=7)
    return [fn(c[0]) for c in pairs]


def pack_obs(obs_list):
    """Return raw tokens, clipped field-local bins, normalized values and
    per-row schema-invalid flags.

    The frozen probe's ``field_zero`` corruption can place another
    field's zero-bin token in this position.  That is invalid under the
    positional encoding contract, so schema validity is itself a required
    simple control; distributional controls receive clipped bins rather
    than hiding or crashing on the corruption.
    """
    toks = np.stack([o.numpy()[0] for o in obs_list]).astype(np.int64)
    fields = np.arange(F) * B
    raw_bins = toks - fields
    invalid = ((raw_bins < 0) | (raw_bins >= B)).any(axis=1)
    bins = np.clip(raw_bins, 0, B - 1)
    x = bins.astype(np.float64) / float(B - 1)
    return toks, bins, x, invalid


def evaluate_at_quantile(score_by_condition, quantile):
    """Legacy channel-gate scoring: higher is worse, threshold calibrated
    on the same clean distribution being summarized (matching the frozen
    probe's methodology; leakage is disclosed, not hidden)."""
    clean = score_by_condition["clean"]
    # Convert badness to goodness so the lower-tail rule matches JEPA.
    goodness = {k: -v for k, v in score_by_condition.items()}
    thr = float(np.quantile(goodness["clean"], quantile))
    out = {"flag_threshold_goodness": round(thr, 6)}
    for cond, vals in goodness.items():
        out[cond] = {
            "mean_goodness": round(float(vals.mean()), 6),
            "flag_rate": round(float((vals < thr).mean()), 4),
            "n": int(len(vals)),
        }
    out["small_corruption_mean_flag"] = round(float(np.mean([
        out[c]["flag_rate"] for c in SMALL_CORRUPTIONS])), 4)
    return out


def evaluate_union_scores(schema_by_condition, knn_by_condition, quantile):
    """Exact schema-or-KNN union gate under the legacy same-clean
    calibration methodology.  This is the predeclared simple-control
    baseline because any real input-integrity gate would validate schema
    before invoking a learned representation."""
    goodness = {k: -v for k, v in knn_by_condition.items()}
    thr = float(np.quantile(goodness["clean"], quantile))
    row = {"flag_threshold_goodness": round(thr, 6),
           "components": "schema_invalid OR knn_dist"}
    for cond in CONDITIONS:
        flags = ((schema_by_condition[cond] > 0.5) |
                 (goodness[cond] < thr))
        row[cond] = {"flag_rate": round(float(flags.mean()), 4),
                     "n": int(len(flags))}
    row["small_corruption_mean_flag"] = round(float(np.mean([
        row[c]["flag_rate"] for c in SMALL_CORRUPTIONS])), 4)
    return row


def evaluate_split_union(scorers, calibration_pairs, test_pairs, quantile):
    """Leakage-controlled schema-or-KNN union: KNN threshold comes only
    from separate clean calibration inputs; schema validity is fixed."""
    cal_obs = [c[0] for c in calibration_pairs]
    _, cal_bins, cal_x, cal_invalid = pack_obs(cal_obs)
    knn = scorers["knn_dist"]
    cal_good = -knn(cal_x, cal_bins, cal_invalid)
    thr = float(np.quantile(cal_good, quantile))
    schema = scorers["schema_invalid"]
    row = {"flag_threshold_goodness": round(thr, 6),
           "components": "schema_invalid OR knn_dist"}
    for cond in CONDITIONS:
        _, bins, x, invalid = pack_obs(corruption_obs(test_pairs, cond))
        flags = ((schema(x, bins, invalid) > 0.5) |
                 (-knn(x, bins, invalid) < thr))
        row[cond] = {"flag_rate": round(float(flags.mean()), 4),
                     "n": int(len(flags))}
    row["small_corruption_mean_flag"] = round(float(np.mean([
        row[c]["flag_rate"] for c in SMALL_CORRUPTIONS])), 4)
    return row


def evaluate_split(scorers, calibration_pairs, test_pairs, quantile):
    """Leakage-controlled scoring: thresholds come from a separate clean
    calibration collection, then apply to clean/corrupted test inputs."""
    rows = {}
    cal_obs = [c[0] for c in calibration_pairs]
    _, cal_bins, cal_x, cal_invalid = pack_obs(cal_obs)
    test_by_cond = {}
    for cond in CONDITIONS:
        _, test_bins, test_x, test_invalid = pack_obs(
            corruption_obs(test_pairs, cond))
        test_by_cond[cond] = (test_x, test_bins, test_invalid)
    for name, scorer in scorers.items():
        cal_score = scorer(cal_x, cal_bins, cal_invalid)
        goodness_cal = -cal_score
        thr = float(np.quantile(goodness_cal, quantile))
        row = {"flag_threshold_goodness": round(thr, 6)}
        for cond, (x, bins, invalid) in test_by_cond.items():
            vals = -scorer(x, bins, invalid)
            row[cond] = {
                "mean_goodness": round(float(vals.mean()), 6),
                "flag_rate": round(float((vals < thr).mean()), 4),
                "n": int(len(vals)),
            }
        row["small_corruption_mean_flag"] = round(float(np.mean([
            row[c]["flag_rate"] for c in SMALL_CORRUPTIONS])), 4)
        rows[name] = row
    return rows


def compare_artifact(artifact, control_rows):
    """Compare frozen aggregate JEPA rows with control rows per config."""
    comparison = {}
    support, suffices = 0, 0
    configs = sorted(control_rows)
    for cfg in configs:
        try:
            jepa = artifact["configs"][cfg]
        except Exception:
            comparison[cfg] = {"status": "jepa_config_missing"}
            continue
        jepa_small = float(np.mean([
            jepa[c]["flag_rate"] for c in SMALL_CORRUPTIONS]))
        simple_small = control_rows[cfg]["schema_knn_union"][
            "small_corruption_mean_flag"]
        diff = jepa_small - float(simple_small)
        row = {
            "jepa_small_corruption_mean_flag": round(jepa_small, 4),
            "schema_knn_union_small_corruption_mean_flag": round(
                float(simple_small), 4),
            "jepa_minus_schema_knn_union": round(diff, 4),
            "jepa_clean_flag": jepa["clean"]["flag_rate"],
            "schema_knn_union_clean_flag": control_rows[cfg][
                "schema_knn_union"]["clean"]["flag_rate"],
            "jepa_extreme_flag": jepa["extreme"]["flag_rate"],
            "schema_knn_union_extreme_flag": control_rows[cfg][
                "schema_knn_union"]["extreme"]["flag_rate"],
        }
        comparison[cfg] = row
        support += int(diff >= 0.10)
        suffices += int(diff <= 0.02)
    if not configs:
        verdict = "NO_CONFIGS"
    elif support >= max(1, (2 * len(configs) + 2) // 3):
        verdict = "JEPA_RESIDUAL_VALUE_SCREEN_SUPPORTED"
    elif suffices >= max(1, (2 * len(configs) + 2) // 3):
        verdict = "SIMPLE_CONTROL_SUFFICES_SCREEN"
    else:
        verdict = "INCONCLUSIVE_SCREEN"
    return {"verdict": verdict, "configs": comparison,
            "rule": "JEPA supported iff mean small-corruption detection "
                    "exceeds schema_knn_union by >=0.10 in >=2/3 configs; "
                    "simple control suffices iff deficit is <=0.02 in "
                    ">=2/3; aggregate-only screen, not paired significance"}


def run(args):
    from scripts.channel_gate_probe import CONFIGS

    train = collect_pairs_mixed(args.episodes, seed=args.seed,
                                horizon=args.horizon)
    train_x, train_bins = obs_matrix(train)
    scorers = {name: control_scorer(name, train_x, train_bins)
               for name in CONTROL_NAMES}

    legacy_rows = {}
    split_rows = {}
    for name, cfg in CONFIGS.items():
        # Legacy reproduction of channel_gate_probe's exact inputs.
        te = collect_pairs(args.test_episodes, seed=9000,
                           horizon=args.horizon, cfg=cfg)
        per_control = {}
        score_store = {}
        for cname, scorer in scorers.items():
            score_by_cond = {}
            for cond in CONDITIONS:
                _, bins, x, invalid = pack_obs(corruption_obs(te, cond))
                score_by_cond[cond] = scorer(x, bins, invalid)
            score_store[cname] = score_by_cond
            per_control[cname] = evaluate_at_quantile(
                score_by_cond, args.quantile)
        per_control["schema_knn_union"] = evaluate_union_scores(
            score_store["schema_invalid"], score_store["knn_dist"],
            args.quantile)
        legacy_rows[name] = per_control

        # Leakage-controlled variant for the simple controls.
        cal = collect_pairs(args.test_episodes, seed=args.calibration_seed,
                            horizon=args.horizon, cfg=cfg)
        tst = collect_pairs(args.test_episodes, seed=args.test_seed,
                            horizon=args.horizon, cfg=cfg)
        split = evaluate_split(scorers, cal, tst, args.quantile)
        split["schema_knn_union"] = evaluate_split_union(
            scorers, cal, tst, args.quantile)
        split_rows[name] = split

    artifact = None
    artifact_meta = {"path": args.artifact, "available": False}
    if os.path.exists(args.artifact):
        with open(args.artifact, encoding="utf-8") as fh:
            artifact = json.load(fh)
        artifact_meta = {
            "path": args.artifact, "available": True,
            "sha256": sha256_file(args.artifact),
            "basis": artifact.get("basis"),
            "ground_truth": artifact.get("ground_truth"),
        }
    comparison = (compare_artifact(artifact, legacy_rows)
                  if artifact else {"verdict": "ARTIFACT_MISSING",
                                    "configs": {}})

    return {
        "protocol": {
            "id": PROTOCOL_ID,
            "frozen_before_results": "2026-12-11",
            "episodes": args.episodes,
            "test_episodes": args.test_episodes,
            "horizon": args.horizon,
            "seed": args.seed,
            "quantile": args.quantile,
            "legacy_eval_seed": 9000,
            "calibration_seed": args.calibration_seed,
            "test_seed": args.test_seed,
            "primary_control": "schema_knn_union",
            "small_corruptions": SMALL_CORRUPTIONS,
            "scope": "aggregate frozen-artifact screen plus "
                     "leakage-controlled simple-control measurements; "
                     "not independent architecture qualification",
        },
        "basis": "simulated; controls evaluated on reproduced exact "
                 "channel-gate inputs; JEPA comparison uses frozen "
                 "aggregate artifact rows because per-sample JEPA scores "
                 "were not stored",
        "artifact": artifact_meta,
        "training_rows": len(train),
        "controls": CONTROL_NAMES + ["schema_knn_union"],
        "legacy_matched_methodology": legacy_rows,
        "split_calibration_controls_only": split_rows,
        "artifact_comparison": comparison,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=24)
    ap.add_argument("--test-episodes", type=int, default=4)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--quantile", type=float, default=0.05)
    ap.add_argument("--calibration-seed", type=int, default=9100)
    ap.add_argument("--test-seed", type=int, default=9200)
    ap.add_argument("--artifact", default="data/channel_gate.json")
    ap.add_argument("--out", default="data/jepa_channel_controls.json")
    args = ap.parse_args()
    report = run(args)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report["artifact_comparison"], indent=2))
    print("wrote " + args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
