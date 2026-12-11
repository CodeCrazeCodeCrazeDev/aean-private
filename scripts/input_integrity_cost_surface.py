"""input-integrity-cost-surface-v1 -- conditional cost-sensitive analysis.

This secondary analysis uses the paired raw detector scores already measured by
``jepa-channel-controls-v2``. It does not train a model, choose a deployment
threshold, or invent operator costs. Corruption prevalence and the ratio
``false_positive_cost / missed_corruption_cost`` are independent variables.

Cost model, normalized by missed-corruption cost:

    cost(pi, r) = pi * (1 - detection_rate)
                  + (1 - pi) * r * clean_false_positive_rate

The cost matrix therefore has zero cost for correct acceptance/detection and
omits detector compute/action costs. It is a conditional scientific decision
surface, not a deployment recommendation.
"""
import argparse
import hashlib
import itertools
import json
import time

import numpy as np

from ops.research_resources import atomic_write_json

PROTOCOL_ID = "input-integrity-cost-surface-v1"
SMALL_CORRUPTIONS = ["bin_flip", "field_zero", "scramble3"]
CONTINUOUS_CONTROLS = ["marginal_nll", "pairwise_nll", "knn_dist", "pca_recon"]
UNION_SOURCES = ["jepa"] + CONTINUOUS_CONTROLS
SCHEMA_UNIONS = ["schema_" + name + "_union" for name in UNION_SOURCES]
# Exhaustive within the predeclared schema-centered operating points: JEPA
# alone plus every schema+continuous/JEPA union. Enumeration avoids selecting
# the best-looking control post hoc.
COST_COMPARATORS = ["jepa"] + SCHEMA_UNIONS
PREVALENCE_GRID = [0.001, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2]
FP_COST_RATIO_GRID = [0.01, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0]
EXPECTED_INPUT_SHA256 = \
    "73ff09ed7a25ed75d162e420b8a711a316b4db5343efc73f49317391bcf94cab"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _arrays(rows):
    return {cond: np.asarray(vals, dtype=float) for cond, vals in rows.items()}


def individual_detector_flags(scores, quantile):
    """Recover deployment-calibrated binary flags for individual detectors."""
    out = {}
    cal = np.asarray(scores["jepa_goodness"]["calibration_clean"], dtype=float)
    thr = float(np.quantile(cal, quantile))
    test = _arrays(scores["jepa_goodness"]["test"])
    out["jepa"] = {
        "kind": "jepa_goodness_lower_tail",
        "threshold": thr,
        "flags": {c: test[c] < thr for c in test},
    }
    for name in CONTINUOUS_CONTROLS:
        raw = scores["control_badness"][name]
        cal = np.asarray(raw["calibration_clean"], dtype=float)
        thr = float(np.quantile(cal, 1.0 - quantile))
        test = _arrays(raw["test"])
        out[name] = {
            "kind": "control_badness_upper_tail",
            "threshold": thr,
            "flags": {c: test[c] > thr for c in test},
        }
    raw = scores["control_badness"]["schema_invalid"]
    test = _arrays(raw["test"])
    out["schema_invalid"] = {
        "kind": "fixed_binary_schema",
        "threshold": 0.5,
        "flags": {c: test[c] >= 0.5 for c in test},
    }
    return out


def schema_union_flags(individual):
    """Construct every schema+continuous/JEPA union systematically."""
    schema = individual["schema_invalid"]["flags"]
    out = {}
    for source in UNION_SOURCES:
        name = "schema_" + source + "_union"
        flags = {c: (schema[c] | individual[source]["flags"][c])
                 for c in schema}
        out[name] = {
            "kind": "schema_union",
            "components": ["schema_invalid", source],
            "flags": flags,
        }
    return out


def detector_rates(flags):
    small = np.concatenate([np.asarray(flags[c], dtype=bool)
                            for c in SMALL_CORRUPTIONS])
    clean = np.asarray(flags["clean"], dtype=bool)
    per_condition = {
        c: {"flag_rate": float(np.asarray(flags[c], dtype=bool).mean()),
            "n": int(len(flags[c]))}
        for c in flags
    }
    return {
        "small_corruption_detection": float(small.mean()),
        "small_corruption_detected_count": int(small.sum()),
        "small_corruption_rows": int(len(small)),
        "clean_false_positive": float(clean.mean()),
        "clean_false_positive_count": int(clean.sum()),
        "clean_rows": int(len(clean)),
        "per_condition": per_condition,
        "extreme_flag_rate": float(np.asarray(flags["extreme"], dtype=bool).mean()),
    }


def bootstrap_rate_intervals(flags, bootstrap=1000, seed=1337):
    """Paired row-level bootstrap intervals for detection and clean FP.

    This preserves pairing across corruption conditions for a row, but it does
    not cluster by episode because episode identifiers were not stored in the
    v2 raw-score artifact. Intervals are therefore row-level uncertainty only.
    """
    rng = np.random.default_rng(seed)
    small_stack = np.stack([np.asarray(flags[c], dtype=bool)
                            for c in SMALL_CORRUPTIONS])
    clean = np.asarray(flags["clean"], dtype=bool)
    n = len(clean)
    det, fp = [], []
    for _ in range(int(bootstrap)):
        idx = rng.integers(0, n, size=n)
        det.append(float(small_stack[:, idx].mean()))
        fp.append(float(clean[idx].mean()))
    return {
        "small_corruption_detection_row_bootstrap95": [
            round(float(x), 6) for x in np.quantile(det, [0.025, 0.975])],
        "clean_false_positive_row_bootstrap95": [
            round(float(x), 6) for x in np.quantile(fp, [0.025, 0.975])],
        "bootstrap_resamples": int(bootstrap),
        "clustered_by_episode": False,
    }


def normalized_cost(prevalence, fp_cost_ratio, detection, clean_fp):
    return (prevalence * (1.0 - detection)
            + (1.0 - prevalence) * fp_cost_ratio * clean_fp)


def rate_differences(a, b):
    return {
        "detection_a_minus_b": a["small_corruption_detection"] -
                               b["small_corruption_detection"],
        "false_positive_a_minus_b": a["clean_false_positive"] -
                                    b["clean_false_positive"],
    }


def operating_point_relation(a, b):
    d = rate_differences(a, b)
    dt, df = d["detection_a_minus_b"], d["false_positive_a_minus_b"]
    eps = 1e-12
    if dt >= -eps and df <= eps and (dt > eps or df < -eps):
        rel = "a_dominates_b"
    elif dt <= eps and df >= -eps and (dt < -eps or df > eps):
        rel = "b_dominates_a"
    elif abs(dt) <= eps and abs(df) <= eps:
        rel = "identical_measured_point"
    else:
        rel = "cost_dependent_tradeoff"
    return rel, dt, df


def break_even_boundary(dt, df):
    if dt == 0.0 or df == 0.0 or dt * df <= 0.0:
        return {
            "positive_tradeoff_boundary_exists": False,
            "coefficient_detection_delta_over_fp_delta": None,
            "boundary_fp_cost_ratio_by_prevalence": [],
        }
    coef = dt / df
    rows = []
    for pi in PREVALENCE_GRID:
        rows.append({
            "corruption_prevalence": pi,
            "fp_cost_ratio_break_even": coef * pi / (1.0 - pi),
        })
    interpretation = None
    if dt > 0 and df > 0:
        interpretation = ("a has higher detection and higher false-positive "
                          "rate; a is lower-cost when the FP/miss cost ratio "
                          "is below the boundary")
    elif dt < 0 and df < 0:
        interpretation = ("a has lower detection and lower false-positive "
                          "rate; a is lower-cost when the FP/miss cost ratio "
                          "is above the boundary")
    return {
        "positive_tradeoff_boundary_exists": coef > 0,
        "coefficient_detection_delta_over_fp_delta": coef,
        "boundary_fp_cost_ratio_by_prevalence": rows if coef > 0 else [],
        "interpretation": interpretation,
    }


def paired_bootstrap_break_even(flags_a, flags_b, bootstrap=1000, seed=7331):
    rng = np.random.default_rng(seed)
    small_a = np.stack([np.asarray(flags_a[c], dtype=bool)
                        for c in SMALL_CORRUPTIONS])
    small_b = np.stack([np.asarray(flags_b[c], dtype=bool)
                        for c in SMALL_CORRUPTIONS])
    clean_a = np.asarray(flags_a["clean"], dtype=bool)
    clean_b = np.asarray(flags_b["clean"], dtype=bool)
    n = len(clean_a)
    coefs = []
    signs = {"a_dominates_b": 0, "b_dominates_a": 0,
             "cost_dependent_tradeoff": 0, "identical_measured_point": 0}
    for _ in range(int(bootstrap)):
        idx = rng.integers(0, n, size=n)
        ta, tb = small_a[:, idx].mean(), small_b[:, idx].mean()
        fa, fb = clean_a[idx].mean(), clean_b[idx].mean()
        dt, df = float(ta - tb), float(fa - fb)
        eps = 1e-12
        if dt >= -eps and df <= eps and (dt > eps or df < -eps):
            signs["a_dominates_b"] += 1
        elif dt <= eps and df >= -eps and (dt < -eps or df > eps):
            signs["b_dominates_a"] += 1
        elif abs(dt) <= eps and abs(df) <= eps:
            signs["identical_measured_point"] += 1
        else:
            signs["cost_dependent_tradeoff"] += 1
        if dt * df > 0:
            coefs.append(dt / df)
    out = {
        "bootstrap_resamples": int(bootstrap),
        "relation_frequency": {k: round(v / float(bootstrap), 4)
                               for k, v in signs.items()},
        "positive_tradeoff_fraction": round(len(coefs) / float(bootstrap), 4),
        "coefficient_row_bootstrap_median": None,
        "coefficient_row_bootstrap95": None,
        "clustered_by_episode": False,
    }
    if coefs:
        out["coefficient_row_bootstrap_median"] = round(
            float(np.median(coefs)), 6)
        out["coefficient_row_bootstrap95"] = [
            round(float(x), 6) for x in np.quantile(coefs, [0.025, 0.975])]
    return out


def cost_difference_grid(a, b):
    rows = []
    for pi in PREVALENCE_GRID:
        vals = []
        for ratio in FP_COST_RATIO_GRID:
            ca = normalized_cost(pi, ratio, a["small_corruption_detection"],
                                 a["clean_false_positive"])
            cb = normalized_cost(pi, ratio, b["small_corruption_detection"],
                                 b["clean_false_positive"])
            vals.append(round(ca - cb, 8))
        rows.append({"corruption_prevalence": pi,
                     "cost_a_minus_b_by_fp_cost_ratio": vals})
    return {
        "fp_cost_ratio_grid": FP_COST_RATIO_GRID,
        "rows": rows,
        "positive_means_b_lower_cost": True,
        "normalization": "units of missed-corruption cost per input",
    }


def dominance_table(rates):
    names = sorted(rates)
    dominated = {}
    for name in names:
        dominators = []
        a = rates[name]
        for other in names:
            if other == name:
                continue
            b = rates[other]
            if (b["small_corruption_detection"] >=
                    a["small_corruption_detection"]
                    and b["clean_false_positive"] <= a["clean_false_positive"]
                    and (b["small_corruption_detection"] >
                         a["small_corruption_detection"]
                         or b["clean_false_positive"] <
                         a["clean_false_positive"])):
                dominators.append(other)
        if dominators:
            dominated[name] = sorted(dominators)
    return dominated


def analyze_config(scores, quantile=0.05, bootstrap=1000, seed=1337):
    individual = individual_detector_flags(scores, quantile)
    detectors = dict(individual)
    detectors.update(schema_union_flags(individual))
    rates = {}
    uncertainty = {}
    for i, (name, det) in enumerate(detectors.items()):
        rates[name] = detector_rates(det["flags"])
        uncertainty[name] = bootstrap_rate_intervals(
            det["flags"], bootstrap=bootstrap, seed=seed + i)
    comparisons = {}
    comp_names = [x for x in COST_COMPARATORS if x in detectors]
    for j, (a_name, b_name) in enumerate(itertools.combinations(comp_names, 2)):
        a, b = rates[a_name], rates[b_name]
        rel, dt, df = operating_point_relation(a, b)
        key = a_name + "__vs__" + b_name
        comparisons[key] = {
            "a": a_name,
            "b": b_name,
            "measured_relation": rel,
            "detection_a_minus_b": dt,
            "false_positive_a_minus_b": df,
            "break_even": break_even_boundary(dt, df),
            "paired_bootstrap": paired_bootstrap_break_even(
                detectors[a_name]["flags"], detectors[b_name]["flags"],
                bootstrap=bootstrap, seed=seed + 100 + j),
            "cost_difference_grid": cost_difference_grid(a, b),
        }
    return {
        "detectors": {
            name: {**rates[name], **uncertainty[name],
                   "kind": detectors[name].get("kind"),
                   "components": detectors[name].get("components")}
            for name in sorted(rates)
        },
        "dominated_operating_points": dominance_table(rates),
        "schema_centered_pairwise_cost_surfaces": comparisons,
    }


def analyze(input_path, quantile=0.05, bootstrap=1000):
    started = time.perf_counter()
    with open(input_path, encoding="utf-8") as fh:
        source = json.load(fh)
    configs = {}
    for i, (cfg, scores) in enumerate(source["per_sample_scores"].items()):
        configs[cfg] = analyze_config(scores, quantile=quantile,
                                      bootstrap=bootstrap,
                                      seed=1337 + i * 1000)
    input_hash = sha256_file(input_path)
    return {
        "protocol": {
            "id": PROTOCOL_ID,
            "frozen_before_run": "2026-12-11",
            "source_protocol": source["protocol"]["id"],
            "quantile": quantile,
            "small_corruptions": SMALL_CORRUPTIONS,
            "corruption_prevalence_grid": PREVALENCE_GRID,
            "fp_cost_ratio_grid": FP_COST_RATIO_GRID,
            "detector_construction": "individual detectors plus every schema+continuous/JEPA union enumerated systematically",
            "cost_model": "pi*(1-detection)+(1-pi)*fp_cost_ratio*clean_fp; normalized by missed-corruption cost",
            "deployment_threshold_selected": False,
            "real_world_costs_assumed": False,
            "scope": "conditional secondary analysis of existing paired synthetic screen scores; not independent qualification",
        },
        "basis": "simulated",
        "ground_truth": False,
        "source_artifact": {
            "path": input_path,
            "sha256": input_hash,
            "expected_sha256": EXPECTED_INPUT_SHA256,
            "sha256_matches_expected": input_hash == EXPECTED_INPUT_SHA256,
        },
        "runtime_seconds_measured": round(time.perf_counter() - started, 3),
        "configs": configs,
        "verdict": "CONDITIONAL_COST_SURFACE_COMPLETE",
        "deployment_decision": "not_selected_missing_real_cost_prevalence_evidence",
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/jepa_channel_paired.json")
    ap.add_argument("--out", default="data/input_integrity_cost_surface.json")
    ap.add_argument("--quantile", type=float, default=0.05)
    ap.add_argument("--bootstrap", type=int, default=1000)
    args = ap.parse_args(argv)
    report = analyze(args.input, quantile=args.quantile,
                     bootstrap=args.bootstrap)
    atomic_write_json(args.out, report)
    print(json.dumps({
        "verdict": report["verdict"],
        "input_sha256_matches": report["source_artifact"]["sha256_matches_expected"],
        "configs": sorted(report["configs"]),
        "runtime_seconds": report["runtime_seconds_measured"],
    }, indent=2))
    print("wrote " + args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
