"""jepa-channel-controls-v2 -- paired split-calibration falsifier.

v1 showed that the frozen aggregate JEPA channel-gate artifact did not
outperform simple controls, but it could not measure paired per-sample
JEPA behavior because the frozen artifact stored only aggregate rates.
This protocol retrains the tiny probe model under the original bounded
constants, fits simple controls on the same training rows, calibrates
all learned/distributional thresholds on separate clean rows, and then
compares detectors on identical corrupted test inputs.

This is still an internal adversarial screen, not independent
architecture qualification.

    PYTHONPATH=. python scripts/jepa_channel_paired.py \
        --out data/jepa_channel_paired.json
"""
import argparse
import hashlib
import json
import time

import numpy as np
import torch
import torch.nn.functional as Fn

from aean import AEANModel, aean_tiny, param_count
from aean.jepa import state_channel_embedding
from env.economy import BINS_PER_FIELD, N_STATE_FIELDS, with_action
from training.wm_pretrain import collect_pairs, collect_pairs_mixed, \
    pretrain_wm
from ops.research_resources import ResearchResourceLock, atomic_write_json, \
    preflight, set_process_memory_limit
from scripts.channel_gate_probe import CONFIGS, make_corruptor
from scripts.jepa_channel_controls import (
    CONDITIONS, CONTROL_NAMES, SMALL_CORRUPTIONS, control_scorer,
    obs_matrix, pack_obs)

PROTOCOL_ID = "jepa-channel-controls-v2"
F, B = N_STATE_FIELDS, BINS_PER_FIELD
_OFFS = torch.arange(F) * B
DETECTION_MARGIN = 0.10
CALIBRATION_MARGIN = 0.10
DETECTION_TIE = 0.02
CALIBRATION_TIE = 0.02
FP_TOLERANCE = 0.05


def progress(started, message):
    print(f"[{time.perf_counter() - started:8.1f}s] {message}", flush=True)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def corruption_observations(pairs, seed=7):
    """Corrupt each base row once per condition with the probe RNG."""
    out = {"clean": [c[0] for c in pairs]}
    for cond in CONDITIONS:
        if cond == "clean":
            continue
        fn = make_corruptor(cond, seed=seed)
        out[cond] = [fn(c[0]) for c in pairs]
    return out


def jepa_scores(model, predictor, pairs, obs_list, batch=32):
    """cosine(pred(decision_state), state_channel_embedding) per row."""
    out = []
    with torch.no_grad():
        for start in range(0, len(pairs), batch):
            chunk = pairs[start:start + batch]
            obs = torch.stack(obs_list[start:start + batch])
            inp = torch.cat([with_action(o, c[1], c[2])
                             for o, c in zip(obs, chunk)])
            h = model.backbone(inp)[:, -1]
            t = state_channel_embedding(model, obs, _OFFS, B)
            out.append(Fn.cosine_similarity(
                predictor(h), t, dim=-1).cpu().numpy())
    return np.concatenate(out) if out else np.array([], dtype=np.float64)


def lower_tail_threshold(calibration_goodness, quantile):
    return float(np.quantile(np.asarray(calibration_goodness), quantile))


def goodness_rates(calibration_goodness, test_goodness, quantile):
    """Threshold on separate clean calibration rows, then score test."""
    thr = lower_tail_threshold(calibration_goodness, quantile)
    row = {"threshold_goodness": round(thr, 6)}
    for cond, vals in test_goodness.items():
        vals = np.asarray(vals)
        row[cond] = {
            "flag_rate": round(float((vals < thr).mean()), 4),
            "mean_goodness": round(float(vals.mean()), 6),
            "n": int(len(vals)),
        }
    row["small_corruption_mean_flag"] = round(float(np.mean([
        row[c]["flag_rate"] for c in SMALL_CORRUPTIONS])), 4)
    return row


def badness_rates(calibration_badness, test_badness, quantile):
    return goodness_rates(-np.asarray(calibration_badness),
                          {k: -np.asarray(v)
                           for k, v in test_badness.items()}, quantile)


def fixed_binary_rates(test_flags):
    row = {}
    for cond, flags in test_flags.items():
        flags = np.asarray(flags, dtype=bool)
        row[cond] = {"flag_rate": round(float(flags.mean()), 4),
                     "n": int(len(flags))}
    row["small_corruption_mean_flag"] = round(float(np.mean([
        row[c]["flag_rate"] for c in SMALL_CORRUPTIONS])), 4)
    return row


def union_rates(schema_invalid, knn_badness, calibration_schema_invalid,
                calibration_knn_badness, quantile):
    """schema OR KNN, with only the KNN threshold calibrated."""
    cal_good = -np.asarray(calibration_knn_badness)
    thr = lower_tail_threshold(cal_good, quantile)
    row = {"threshold_goodness": round(thr, 6),
           "components": "schema_invalid OR knn_dist"}
    flags_by_cond = {}
    for cond in CONDITIONS:
        flags = (np.asarray(schema_invalid[cond], dtype=bool) |
                 (-np.asarray(knn_badness[cond]) < thr))
        flags_by_cond[cond] = flags
        row[cond] = {"flag_rate": round(float(flags.mean()), 4),
                     "n": int(len(flags))}
    row["small_corruption_mean_flag"] = round(float(np.mean([
        row[c]["flag_rate"] for c in SMALL_CORRUPTIONS])), 4)
    return row, flags_by_cond


def oracle_matched_rates(test_goodness, quantile):
    """Diagnostic-only power comparison using test-clean rows as the
    quantile reference.  This is not a deployable calibration because it
    peeks at the evaluation split."""
    thr = lower_tail_threshold(test_goodness["clean"], quantile)
    row = {"threshold_goodness": round(thr, 6)}
    for cond, vals in test_goodness.items():
        vals = np.asarray(vals)
        row[cond] = {"flag_rate": round(float((vals < thr).mean()), 4),
                     "n": int(len(vals))}
    row["small_corruption_mean_flag"] = round(float(np.mean([
        row[c]["flag_rate"] for c in SMALL_CORRUPTIONS])), 4)
    return row


def discordance(jepa_flags, control_flags):
    j = np.asarray(jepa_flags, dtype=bool)
    c = np.asarray(control_flags, dtype=bool)
    return {
        "n": int(len(j)),
        "both": int((j & c).sum()),
        "neither": int((~j & ~c).sum()),
        "jepa_only": int((j & ~c).sum()),
        "control_only": int((~j & c).sum()),
        "jepa_minus_control_rate": round(float(j.mean() - c.mean()), 4),
    }


def paired_summary(jepa_flags_by_cond, union_flags_by_cond):
    out = {}
    for cond in CONDITIONS:
        out[cond] = discordance(jepa_flags_by_cond[cond],
                                union_flags_by_cond[cond])
    out["small_corruption_mean_rate_diff"] = round(float(np.mean([
        out[c]["jepa_minus_control_rate"] for c in SMALL_CORRUPTIONS])), 4)
    return out


def config_tradeoff(jepa_row, union_row):
    return {
        "detection_diff_jepa_minus_union": round(
            jepa_row["small_corruption_mean_flag"] -
            union_row["small_corruption_mean_flag"], 4),
        "clean_fp_reduction_union_minus_jepa": round(
            union_row["clean"]["flag_rate"] -
            jepa_row["clean"]["flag_rate"], 4),
        "jepa_clean_fp": jepa_row["clean"]["flag_rate"],
        "union_clean_fp": union_row["clean"]["flag_rate"],
        "jepa_small_corruption_mean_flag":
            jepa_row["small_corruption_mean_flag"],
        "union_small_corruption_mean_flag":
            union_row["small_corruption_mean_flag"],
    }


def classify_tradeoffs(config_rows):
    """Apply the frozen v2 screen rule to per-config tradeoff rows."""
    support = suffices = 0
    n = len(config_rows)
    for row in config_rows.values():
        det = row["detection_diff_jepa_minus_union"]
        fp_red = row["clean_fp_reduction_union_minus_jepa"]
        support += int(
            (det >= DETECTION_MARGIN and fp_red >= -FP_TOLERANCE) or
            (fp_red >= CALIBRATION_MARGIN and det >= -DETECTION_TIE))
        suffices += int(det <= DETECTION_TIE and fp_red <= CALIBRATION_TIE)
    needed = max(1, (2 * n + 2) // 3) if n else 0
    if not n:
        verdict = "NO_CONFIGS"
    elif support >= needed:
        verdict = "JEPA_RESIDUAL_VALUE_SCREEN_SUPPORTED"
    elif suffices >= needed:
        verdict = "SIMPLE_CONTROL_SUFFICES_SCREEN"
    else:
        verdict = "INCONCLUSIVE_SCREEN"
    return {
        "verdict": verdict,
        "support_configs": int(support),
        "simple_control_configs": int(suffices),
        "configs": config_rows,
        "rule": ("JEPA supported iff, in >=2/3 configs, either detection "
                 "advantage >=0.10 without clean-FP loss >0.05, or clean-FP "
                 "reduction >=0.10 with detection within 0.02; simple "
                 "control suffices iff detection advantage <=0.02 and "
                 "clean-FP reduction <=0.02 in >=2/3 configs; otherwise "
                 "inconclusive. Deployment-calibrated screen; not "
                 "independent qualification."),
    }


def round_list(values):
    return [round(float(x), 6) for x in values]


def _control_scores(scorers, cal_packed, tst_packed, quantile):
    cal_control_bad, control_bad, detector_rows, raw_ctrl = {}, {}, {}, {}
    for name in CONTROL_NAMES:
        scorer = scorers[name]
        cal_bad, tst_bad = {}, {}
        for cond in CONDITIONS:
            _, cbins, cx, cinvalid = cal_packed[cond]
            _, tbins, tx, tinvalid = tst_packed[cond]
            cal_bad[cond] = scorer(cx, cbins, cinvalid)
            tst_bad[cond] = scorer(tx, tbins, tinvalid)
        if name == "schema_invalid":
            detector_rows[name] = fixed_binary_rates(tst_bad)
        else:
            detector_rows[name] = badness_rates(
                cal_bad["clean"], tst_bad, quantile)
        control_bad[name] = tst_bad
        cal_control_bad[name] = cal_bad
        raw_ctrl[name] = {
            "calibration_clean": round_list(cal_bad["clean"]),
            "test": {c: round_list(tst_bad[c]) for c in CONDITIONS},
        }
    return cal_control_bad, control_bad, detector_rows, raw_ctrl


def run(args):
    torch.set_num_threads(1)
    started = time.perf_counter()
    progress(started, "collecting mixed training rows")
    train = collect_pairs_mixed(args.episodes, seed=args.seed,
                                horizon=args.horizon)
    progress(started, f"training rows collected: {len(train)}")
    train_x, train_bins = obs_matrix(train)
    scorers = {name: control_scorer(name, train_x, train_bins)
               for name in CONTROL_NAMES}

    progress(started, "control scorers fit; initializing model")
    torch.manual_seed(args.seed)
    model = AEANModel(aean_tiny())
    hist = pretrain_wm(model, train, epochs=args.epochs,
                       jepa_weight=args.jepa_weight,
                       jepa_mode="channel",
                       sigreg_weight=args.sigreg_weight)
    model.eval()
    predictor = hist["jepa_predictor"]
    progress(started, "bounded JEPA probe training complete")
    rows, raw_scores, tradeoffs = {}, {}, {}
    for cfg_name, cfg in CONFIGS.items():
        progress(started, f"{cfg_name}: collecting calibration/test rows")
        cal = collect_pairs(args.test_episodes, seed=args.calibration_seed,
                            horizon=args.horizon, cfg=cfg)
        tst = collect_pairs(args.test_episodes, seed=args.test_seed,
                            horizon=args.horizon, cfg=cfg)
        cal_obs = corruption_observations(cal, seed=args.corruption_seed)
        tst_obs = corruption_observations(tst, seed=args.corruption_seed)
        cal_packed = {c: pack_obs(cal_obs[c]) for c in CONDITIONS}
        tst_packed = {c: pack_obs(tst_obs[c]) for c in CONDITIONS}

        progress(started, f"{cfg_name}: scoring JEPA rows")
        jepa_cal_good = jepa_scores(model, predictor, cal, cal_obs["clean"],
                                    batch=args.batch)
        jepa_test_good = {
            c: jepa_scores(model, predictor, tst, tst_obs[c],
                           batch=args.batch)
            for c in CONDITIONS}
        jepa_row = goodness_rates(jepa_cal_good, jepa_test_good,
                                  args.quantile)
        jepa_thr = jepa_row["threshold_goodness"]
        jepa_flags = {c: np.asarray(jepa_test_good[c]) < jepa_thr
                      for c in CONDITIONS}

        progress(started, f"{cfg_name}: scoring simple controls")
        cal_control_bad, control_bad, detector_rows, raw_ctrl = \
            _control_scores(scorers, cal_packed, tst_packed, args.quantile)
        detector_rows = {"jepa": jepa_row, **detector_rows}
        union_row, union_flags = union_rates(
            control_bad["schema_invalid"], control_bad["knn_dist"],
            cal_control_bad["schema_invalid"]["clean"],
            cal_control_bad["knn_dist"]["clean"], args.quantile)
        detector_rows["schema_knn_union"] = union_row

        oracle = {
            "jepa": oracle_matched_rates(jepa_test_good, args.quantile),
            "knn_dist": oracle_matched_rates(
                {c: -np.asarray(control_bad["knn_dist"][c])
                 for c in CONDITIONS}, args.quantile),
        }
        paired = paired_summary(jepa_flags, union_flags)
        tradeoff = config_tradeoff(jepa_row, union_row)
        tradeoffs[cfg_name] = tradeoff
        progress(started, f"{cfg_name}: comparison complete")
        rows[cfg_name] = {
            "n_calibration": len(cal), "n_test": len(tst),
            "detectors": detector_rows,
            "paired_jepa_vs_schema_knn_union": paired,
            "oracle_matched_diagnostic_not_deployable": oracle,
        }
        raw_scores[cfg_name] = {
            "jepa_goodness": {
                "calibration_clean": round_list(jepa_cal_good),
                "test": {c: round_list(jepa_test_good[c])
                         for c in CONDITIONS},
            },
            "control_badness": raw_ctrl,
        }

    comparison = classify_tradeoffs(tradeoffs)
    reference_meta = {"path": args.reference_artifact, "available": False}
    if args.reference_artifact:
        try:
            reference_meta = {
                "path": args.reference_artifact,
                "available": True,
                "sha256": sha256_file(args.reference_artifact),
            }
        except OSError:
            pass
    elapsed = time.perf_counter() - started
    return {
        "protocol": {
            "id": PROTOCOL_ID,
            "frozen_before_results": "2026-12-11",
            "episodes": args.episodes,
            "epochs": args.epochs,
            "test_episodes": args.test_episodes,
            "horizon": args.horizon,
            "seed": args.seed,
            "quantile": args.quantile,
            "calibration_seed": args.calibration_seed,
            "test_seed": args.test_seed,
            "corruption_seed": args.corruption_seed,
            "jepa_weight": args.jepa_weight,
            "sigreg_weight": args.sigreg_weight,
            "scope": "same-training-row paired screen with separate clean "
                     "calibration; not independent qualification",
        },
        "basis": "simulated",
        "ground_truth": False,
        "reference_frozen_artifact": reference_meta,
        "training_rows": len(train),
        "model_parameter_count": int(param_count(model)),
        "training_losses": {
            "wm_last": round(float(hist["wm_loss_history"][-1]), 6),
            "jepa_last": round(float(hist["jepa_loss_history"][-1]), 6),
            "jepa_history": [round(float(x), 6)
                             for x in hist["jepa_loss_history"]],
        },
        "runtime_seconds_measured": round(elapsed, 3),
        "configs": rows,
        "artifact_comparison": comparison,
        "per_sample_scores": raw_scores,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=24)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--test-episodes", type=int, default=4)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--quantile", type=float, default=0.05)
    ap.add_argument("--calibration-seed", type=int, default=9100)
    ap.add_argument("--test-seed", type=int, default=9200)
    ap.add_argument("--corruption-seed", type=int, default=7)
    ap.add_argument("--jepa-weight", type=float, default=0.5)
    ap.add_argument("--sigreg-weight", type=float, default=0.05)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--reference-artifact", default="data/channel_gate.json")
    ap.add_argument("--out", default="data/jepa_channel_paired.json")
    ap.add_argument("--min-ram-mb", type=float, default=512.0)
    ap.add_argument("--min-disk-mb", type=float, default=128.0)
    ap.add_argument("--max-memory-mb", type=float, default=3072.0,
                    help="process address-space cap where RLIMIT_AS is supported; 0 disables")
    ap.add_argument("--lock", default="data/research_locks/memory-heavy.lock")
    args = ap.parse_args()
    resource_report = preflight(
        min_ram_available_bytes=int(args.min_ram_mb * 1024**2),
        min_disk_free_bytes=int(args.min_disk_mb * 1024**2))
    if not resource_report["ok"]:
        print(json.dumps({"resource_preflight": resource_report}, indent=2))
        print("resource preflight failed; experiment not started")
        return 2
    memory_limit = {"supported": False, "reason": "disabled"}
    if args.max_memory_mb > 0:
        memory_limit = set_process_memory_limit(
            int(args.max_memory_mb * 1024**2))
    with ResearchResourceLock(args.lock, PROTOCOL_ID):
        report = run(args)
    report["resource_governance"] = {
        "preflight": resource_report,
        "process_memory_limit": memory_limit,
        "memory_heavy_lock": args.lock,
    }
    atomic_write_json(args.out, report)
    print(json.dumps(report["artifact_comparison"], indent=2))
    print("wrote " + args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
