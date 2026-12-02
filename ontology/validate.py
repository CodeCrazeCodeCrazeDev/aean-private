"""Ontology validation -- constraints and coverage measured, not asserted.

Two measurements over real (obs_t, action, params, reward, done, obs_t1)
transition data:

1. constraint-violation rates: every hard constraint in
   economic_ontology_v1.json is checked per transition. Real env data
   should violate ~never (the env is the ground truth the ontology
   describes); violations of the ONTOLOGY by REAL data mean the ontology
   is wrong, not the data. Violations by IMAGINED data (model rollouts)
   measure how much the learned model departs from declared structure --
   a structurally grounded sanity signal the flat training loss cannot
   provide.

2. edge coverage: for each field, is its systematic movement explainable
   by its declared causal parents? Screen: split-half lagged correlation
   of parent_t with child-delta. Fields with strong unexplained movement
   are ontology gaps -- exactly what error_engine flags post-hoc; this
   measures it declaratively.

Every output number is [MEASURED] over the named dataset; the artifact
states what the ontology does NOT explain.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = json.loads(
    (ROOT / "ontology/economic_ontology_v1.json").read_text(encoding="utf-8"))
FIELDS = list(ONTOLOGY["field_definitions"])
IDX = {name: i for i, name in enumerate(FIELDS)}
BOUNDS_TOL = 0.06   # normalized-units tolerance around declared bounds


def _vec(obs):
    """obs_features sequence -> flat list of floats (first frame if nested)."""
    if hasattr(obs, "tolist"):
        obs = obs.tolist()
    if obs and isinstance(obs[0], (list, tuple)):
        obs = obs[0]
    return [float(x) for x in obs]


def check_constraints(obs_t, obs_t1, scale_aware=True):
    """Return list of (constraint_id, detail) violations for one transition.

    Values are normalized (obs/scale), so bounds checks rescale by the
    declared scale before comparing to declared bounds."""
    t, t1 = _vec(obs_t), _vec(obs_t1)
    fd = ONTOLOGY["field_definitions"]
    violations = []

    def scale_of(name):
        s = fd[name]["scale"]
        if isinstance(s, str):
            # "horizon_months": the obs normalization IS the episode
            # horizon; canonical eval horizon is 24
            return 24.0
        return float(s)

    # temporal identity: month increments exactly 1/scale per step
    mi, ms = IDX["month"], scale_of("month")
    dm = (t1[mi] - t[mi]) * ms
    if abs(dm - 1.0) > 0.01:
        violations.append(("month_increments", f"delta {dm:+.3f} months"))
    # monotonicity: equity non-increasing (small tolerance for noise)
    ei = IDX["equity"]
    if t1[ei] - t[ei] > 1e-4:
        violations.append(("equity_monotone_nonincreasing",
                           f"equity rose {t[ei]:.4f} -> {t1[ei]:.4f}"))
    # bounds on fractions and nonnegatives
    for name, spec in fd.items():
        lo, hi = spec["bounds"]
        v = t1[IDX[name]] * scale_of(name)
        if lo is not None and v < lo - BOUNDS_TOL * scale_of(name):
            violations.append(("bounds", f"{name} {v:.3f} < {lo}"))
        if hi is not None and v > hi + BOUNDS_TOL * scale_of(name):
            violations.append(("bounds", f"{name} {v:.3f} > {hi}"))
    return violations


def constraint_report(pairs):
    """Violation rates over a transition dataset."""
    total = len(pairs)
    counts = {}
    for obs_t, a, p, r, done, obs_t1 in pairs:
        for cid, detail in check_constraints(obs_t, obs_t1):
            counts[cid] = counts.get(cid, 0) + 1
    return {"transitions": total,
            "violation_counts": counts,
            "violation_rates": {k: v / max(total, 1) for k, v in counts.items()}}


def edge_coverage(pairs, min_abs_corr=0.15):
    """Split-half lagged-correlation coverage screen.

    For each child field with declared parents: does ANY parent's value
    at t correlate with the child delta t->t+1 in BOTH halves of the
    data with consistent sign? Fields with |mean delta| movement but no
    replicating parent correlation are coverage gaps."""
    import statistics
    rows = []
    for obs_t, a, p, r, done, obs_t1 in pairs:
        rows.append((_vec(obs_t), _vec(obs_t1)))
    if len(rows) < 40:
        return {"error": "insufficient data", "transitions": len(rows)}
    half = len(rows) // 2
    edges = ONTOLOGY["causal_edges"]
    children = {}
    for e in edges:
        children.setdefault(e["child"], []).append(e["parent"])

    def corr(xs, ys):
        n = len(xs)
        if n < 8:
            return 0.0
        mx, my = statistics.mean(xs), statistics.mean(ys)
        sx = sum((x - mx) ** 2 for x in xs) ** 0.5
        sy = sum((y - my) ** 2 for y in ys) ** 0.5
        if sx < 1e-9 or sy < 1e-9:
            return 0.0
        return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)

    report = {}
    for child, parents in children.items():
        ci = IDX[child]
        deltas_all = [t1[ci] - t[ci] for t, t1 in rows]
        movement = abs(statistics.mean(deltas_all)) + statistics.pstdev(deltas_all)
        covered = False
        best = None
        for parent in parents:
            pi = IDX[parent]
            signs = []
            for part in (rows[:half], rows[half:]):
                xs = [t[pi] for t, t1 in part]
                ys = [t1[ci] - t[ci] for t, t1 in part]
                signs.append(corr(xs, ys))
            if (abs(signs[0]) >= min_abs_corr and abs(signs[1]) >= min_abs_corr
                    and signs[0] * signs[1] > 0):
                covered = True
                best = {"parent": parent, "corr_halves": [round(s, 3) for s in signs]}
                break
        report[child] = {"movement": round(movement, 5), "covered": covered,
                         "best_parent": best}
    gaps = {c: r for c, r in report.items()
            if not r["covered"] and r["movement"] > 0.01}
    return {"per_child": report,
            "coverage": sum(1 for r in report.values() if r["covered"]) / max(len(report), 1),
            "unexplained_moving_fields": sorted(gaps)}


def validate_imagination(pairs_imagined):
    """Constraint-violation rates for MODEL-ROLLOUT transitions -- the
    structural-sanity measurement for learned imagination."""
    return constraint_report(pairs_imagined)
