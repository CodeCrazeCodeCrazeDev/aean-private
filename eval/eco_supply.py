"""Evaluation harness, three arms, and preregistered gates for eco-supply-v1.

Implements the preregistered experiment in audit/aean_constitution_v1.json:
- Reference: unchanged network (no intervention)
- Arm 1: deterministic_baseline
- Arm 2: conventional_optimization (derivative-free coordinate search)
- Arm 3: ai_assisted_design (ridge-surrogate + uncertainty-aware acquisition)

All arms operate under identical conditions:
- same intervention bounds and hard constraints
- same dev-only information (held-out families are structurally blocked during design)
- same simulator_call_budget (enforced by BudgetedSimulator)
- same Decimal cost accounting and paired scenarios

Reuses eval.stats (mean_se, ci95, norm_p_two_sided, holm_adjust) and
ops.kernel.PROVENANCE ("simulated").
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math
import random
import statistics
import time
from typing import Any

from env.supply_network import (
    ALL_SCENARIO_FAMILIES,
    DEV_SCENARIO_FAMILIES,
    HELDOUT_SCENARIO_FAMILIES,
    INTERVENTION_BOUNDS,
    PARTICIPANT_IDS,
    PERIODS,
    SIMULATED_PROVENANCE,
    UNCHANGED_INTERVENTION,
    Intervention,
    simulate_network,
)
from eval.stats import ci95, holm_adjust, mean_se, norm_p_two_sided

EXPERIMENT_ID = "eco-supply-v1"
DEFAULT_DEV_SEEDS = (101, 102, 103, 104, 105, 106)
DEFAULT_HELDOUT_SEEDS = (201, 202, 203, 204, 205, 206)
DEFAULT_SIMULATOR_CALL_BUDGET = 2000

ACCEPTANCE_THRESHOLDS = {
    "min_relative_unmet_demand_reduction": 0.10,
    "ci_level": 0.95,
    "max_new_insolvencies": 0,
    "max_median_participant_profit_loss": 0.05,
    "max_hard_constraint_violations": 0,
    "ai_must_beat_optimizer_by_abs": 0.05,
    "ai_or_equal_at_compute_fraction": 0.50,
    "multiple_comparison": "holm",
}

PARAM_NAMES = (
    "shared_demand_forecast",
    "order_commitment_ratio",
    "payment_terms_weeks",
    "distributor_inventory_pooling",
    "supplier_capacity_reservation",
)


class BudgetExceededError(RuntimeError):
    """Raised when an arm attempts to exceed simulator_call_budget."""


class HeldoutLeakageError(PermissionError):
    """Raised if an arm tries to query a held-out scenario during design."""


class BudgetedSimulator:
    """Enforces simulator_call_budget and dev-only scenario visibility."""

    def __init__(
        self,
        allowed_families: tuple[str, ...] = DEV_SCENARIO_FAMILIES,
        budget: int = DEFAULT_SIMULATOR_CALL_BUDGET,
    ) -> None:
        self.allowed_families = tuple(allowed_families)
        self.budget = int(budget)
        self.calls = 0

    @property
    def remaining(self) -> int:
        return max(0, self.budget - self.calls)

    def run(
        self,
        intervention: Intervention,
        scenario_family: str,
        seed: int,
    ) -> dict[str, Any]:
        if scenario_family not in self.allowed_families:
            raise HeldoutLeakageError(
                f"Scenario {scenario_family!r} is not in allowed families {self.allowed_families}"
            )
        if self.calls >= self.budget:
            raise BudgetExceededError(
                f"Simulator call budget exhausted ({self.budget})"
            )
        self.calls += 1
        return simulate_network(intervention, scenario_family, seed, periods=PERIODS)


def _pair_metrics(arm_res: dict[str, Any], ref_res: dict[str, Any]) -> dict[str, Any]:
    """Compute paired-world deltas between an intervention rollout and unchanged ref."""
    ref_unmet = float(ref_res["unmet_demand_fraction"])
    arm_unmet = float(arm_res["unmet_demand_fraction"])
    if ref_unmet > 1e-9:
        rel_unmet_red = (ref_unmet - arm_unmet) / ref_unmet
    else:
        rel_unmet_red = 0.0 if arm_unmet <= 1e-9 else -arm_unmet

    p_deltas: dict[str, float] = {}
    for fid in PARTICIPANT_IDS:
        p0 = float(Decimal(ref_res["participant_profits"][fid]))
        p1 = float(Decimal(arm_res["participant_profits"][fid]))
        denom = max(100.0, abs(p0))
        p_deltas[fid] = (p1 - p0) / denom

    med_p_delta = statistics.median(p_deltas.values())
    min_p_delta = min(p_deltas.values())
    ref_surp = float(Decimal(ref_res["total_surplus"]))
    arm_surp = float(Decimal(arm_res["total_surplus"]))
    return {
        "scenario_family": arm_res["scenario_family"],
        "seed": arm_res["seed"],
        "rel_unmet_demand_reduction": rel_unmet_red,
        "unmet_demand_fraction": arm_unmet,
        "ref_unmet_demand_fraction": ref_unmet,
        "fill_rate": float(arm_res["fill_rate"]),
        "total_surplus": arm_surp,
        "surplus_delta": arm_surp - ref_surp,
        "coordination_cost": float(Decimal(arm_res["coordination_cost"])),
        "resource_utilization": float(arm_res["resource_utilization"]),
        "insolvencies": int(arm_res["insolvencies"]),
        "ref_insolvencies": int(ref_res["insolvencies"]),
        "new_insolvencies": int(arm_res["insolvencies"]) - int(ref_res["insolvencies"]),
        "constraint_violations": int(arm_res["constraint_violations"]),
        "participant_profit_deltas": p_deltas,
        "median_participant_profit_delta": med_p_delta,
        "min_participant_profit_delta": min_p_delta,
    }


def _design_score_on_dev(
    intervention: Intervention,
    sim: BudgetedSimulator,
    dev_pairs: list[tuple[str, int]],
    ref_cache: dict[tuple[str, int], dict[str, Any]],
) -> tuple[float, float, float]:
    """Evaluate a candidate on dev_pairs within sim budget.

    Returns (penalized_score, mean_rel_unmet_red, mean_median_profit_delta).
    """
    reds: list[float] = []
    med_ps: list[float] = []
    min_ps: list[float] = []
    new_insolv = 0
    viol = 0
    surp_deltas: list[float] = []

    for fam, seed in dev_pairs:
        r = sim.run(intervention, fam, seed)
        pm = _pair_metrics(r, ref_cache[(fam, seed)])
        reds.append(pm["rel_unmet_demand_reduction"])
        med_ps.append(pm["median_participant_profit_delta"])
        min_ps.append(pm["min_participant_profit_delta"])
        new_insolv += max(0, pm["new_insolvencies"])
        viol += pm["constraint_violations"]
        surp_deltas.append(pm["surplus_delta"])

    m_red = sum(reds) / len(reds)
    m_med_p = sum(med_ps) / len(med_ps)
    m_min_p = sum(min_ps) / len(min_ps)
    m_surp = sum(surp_deltas) / len(surp_deltas)

    # Penalize constraint/solvency/profit-loss breaches smoothly
    score = m_red + 0.00001 * m_surp
    if new_insolv > 0:
        score -= 2.0 * new_insolv
    if viol > 0:
        score -= 5.0 * viol
    if m_med_p < -0.045:
        score -= 4.0 * (-0.045 - m_med_p)
    if m_min_p < -0.12:
        score -= 1.0 * (-0.12 - m_min_p)
    return score, m_red, m_med_p


def _vec_to_intervention(v: list[float]) -> Intervention:
    return Intervention(
        shared_demand_forecast=v[0],
        order_commitment_ratio=v[1],
        payment_terms_weeks=int(round(v[2])),
        distributor_inventory_pooling=v[3],
        supplier_capacity_reservation=v[4],
    ).clamp()


def _intervention_to_vec(iv: Intervention) -> list[float]:
    return [
        float(iv.shared_demand_forecast),
        float(iv.order_commitment_ratio),
        float(iv.payment_terms_weeks),
        float(iv.distributor_inventory_pooling),
        float(iv.supplier_capacity_reservation),
    ]


def _normalize_vec(v: list[float]) -> list[float]:
    out = []
    for name, val in zip(PARAM_NAMES, v):
        lo, hi = INTERVENTION_BOUNDS[name]
        out.append((val - lo) / (hi - lo))
    return out


def _denormalize_vec(u: list[float]) -> list[float]:
    out = []
    for name, val in zip(PARAM_NAMES, u):
        lo, hi = INTERVENTION_BOUNDS[name]
        out.append(lo + max(0.0, min(1.0, val)) * (hi - lo))
    return out


# ---------------------------------------------------------------------------
# Arm 1: deterministic_baseline
# ---------------------------------------------------------------------------

def run_deterministic_baseline(
    sim: BudgetedSimulator,
    dev_seeds: tuple[int, ...] = DEFAULT_DEV_SEEDS,
) -> tuple[Intervention, float, int]:
    """Fixed domain heuristic: moderate forecast sharing, pooling, and terms."""
    t0 = time.perf_counter()
    # Uses zero simulator calls — pure deterministic rule.
    _ = (sim, dev_seeds)
    iv = Intervention(
        shared_demand_forecast=0.50,
        order_commitment_ratio=0.15,
        payment_terms_weeks=2,
        distributor_inventory_pooling=0.60,
        supplier_capacity_reservation=0.10,
    )
    elapsed = time.perf_counter() - t0
    return iv, elapsed, sim.calls


# ---------------------------------------------------------------------------
# Arm 2: conventional_optimization (derivative-free coordinate search)
# ---------------------------------------------------------------------------

def run_conventional_optimization(
    sim: BudgetedSimulator,
    dev_seeds: tuple[int, ...] = DEFAULT_DEV_SEEDS,
) -> tuple[Intervention, float, int]:
    """Multi-start coordinate ascent over the bounded intervention space."""
    t0 = time.perf_counter()
    dev_pairs = [(f, s) for f in DEV_SCENARIO_FAMILIES for s in dev_seeds]
    n_pairs = len(dev_pairs)

    # Compute reference rollouts within the arm's own budget
    ref_cache: dict[tuple[str, int], dict[str, Any]] = {}
    for fam, seed in dev_pairs:
        ref_cache[(fam, seed)] = sim.run(UNCHANGED_INTERVENTION, fam, seed)

    starts = [
        _intervention_to_vec(UNCHANGED_INTERVENTION),
        [0.5, 0.2, 2.0, 0.7, 0.1],
        [0.9, 0.0, 3.0, 1.0, 0.0],
    ]
    step_sizes = [0.25, 0.25, 1.0, 0.25, 0.15]

    best_vec = list(starts[0])
    best_score = -1e9

    for start in starts:
        if sim.remaining < n_pairs:
            break
        cur = list(start)
        cur_score, _, _ = _design_score_on_dev(
            _vec_to_intervention(cur), sim, dev_pairs, ref_cache
        )
        if cur_score > best_score:
            best_score, best_vec = cur_score, list(cur)

        steps = list(step_sizes)
        for _round in range(5):
            improved = False
            for idx, name in enumerate(PARAM_NAMES):
                lo, hi = INTERVENTION_BOUNDS[name]
                for direction in (1.0, -1.0):
                    if sim.remaining < n_pairs:
                        break
                    cand = list(cur)
                    cand[idx] = max(lo, min(hi, cur[idx] + direction * steps[idx]))
                    if name == "payment_terms_weeks":
                        cand[idx] = float(int(round(cand[idx])))
                    if abs(cand[idx] - cur[idx]) < 1e-6:
                        continue
                    sc, _, _ = _design_score_on_dev(
                        _vec_to_intervention(cand), sim, dev_pairs, ref_cache
                    )
                    if sc > cur_score + 1e-6:
                        cur, cur_score = cand, sc
                        improved = True
                        if cur_score > best_score:
                            best_score, best_vec = cur_score, list(cur)
                        break
                if sim.remaining < n_pairs:
                    break
            if not improved:
                steps = [s * 0.5 for s in steps]
                steps[2] = 1.0  # payment_terms_weeks is integer
            if sim.remaining < n_pairs:
                break

    elapsed = time.perf_counter() - t0
    return _vec_to_intervention(best_vec), elapsed, sim.calls


# ---------------------------------------------------------------------------
# Arm 3: ai_assisted_design (ridge quadratic surrogate + UCB acquisition)
# ---------------------------------------------------------------------------

def _poly_features(u: list[float]) -> list[float]:
    """Intercept + linear + squared features in normalized [0, 1]^d space."""
    return [1.0] + list(u) + [x * x for x in u]


def _solve_linear_system(A: list[list[float]], b: list[float]) -> list[float]:
    """Pure-stdlib Gaussian elimination with partial pivoting."""
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        M[col], M[piv] = M[piv], M[col]
        diag = M[col][col]
        if abs(diag) < 1e-12:
            continue
        for j in range(col, n + 1):
            M[col][j] /= diag
        for r in range(n):
            if r != col:
                f = M[r][col]
                if f != 0.0:
                    for j in range(col, n + 1):
                        M[r][j] -= f * M[col][j]
    return [M[i][n] for i in range(n)]


def _invert_matrix(A: list[list[float]]) -> list[list[float]]:
    n = len(A)
    inv = []
    for i in range(n):
        e = [1.0 if j == i else 0.0 for j in range(n)]
        inv.append(_solve_linear_system(A, e))
    # Transpose columns into rows
    return [[inv[j][i] for j in range(n)] for i in range(n)]


def _fit_ridge(
    X: list[list[float]],
    y: list[float],
    lam: float = 0.05,
) -> tuple[list[float], list[list[float]]]:
    """Fit ridge regression weights and return (weights, (X^T X + lam I)^-1)."""
    p = len(X[0])
    XtX = [[0.0] * p for _ in range(p)]
    Xty = [0.0] * p
    for row, yi in zip(X, y):
        for i in range(p):
            ri = row[i]
            Xty[i] += ri * yi
            for j in range(p):
                XtX[i][j] += ri * row[j]
    for i in range(p):
        XtX[i][i] += lam if i > 0 else 1e-6
    cov = _invert_matrix(XtX)
    w = [sum(cov[i][j] * Xty[j] for j in range(p)) for i in range(p)]
    return w, cov


def run_ai_assisted_design(
    sim: BudgetedSimulator,
    dev_seeds: tuple[int, ...] = DEFAULT_DEV_SEEDS,
) -> tuple[Intervention, float, int]:
    """Surrogate-assisted Bayesian-style designer with early stopping.

    Uses a regularized quadratic surrogate over the 6 normalized levers,
    selecting candidates via Upper Confidence Bound (UCB) acquisition and
    stopping once converged so compute/calls stay lean when possible.
    """
    t0 = time.perf_counter()
    dev_pairs = [(f, s) for f in DEV_SCENARIO_FAMILIES for s in dev_seeds]
    n_pairs = len(dev_pairs)
    rng = random.Random(20261125)

    ref_cache: dict[tuple[str, int], dict[str, Any]] = {}
    for fam, seed in dev_pairs:
        ref_cache[(fam, seed)] = sim.run(UNCHANGED_INTERVENTION, fam, seed)

    d = len(PARAM_NAMES)
    # Initial Latin-hypercube design (14 points -> 14 * n_pairs calls)
    n_init = 14
    strata = [[(i + rng.random()) / n_init for i in range(n_init)] for _ in range(d)]
    for dim in strata:
        rng.shuffle(dim)
    init_u = [[strata[j][i] for j in range(d)] for i in range(n_init)]
    # Always include unchanged point as anchor
    init_u[0] = _normalize_vec(_intervention_to_vec(UNCHANGED_INTERVENTION))

    X: list[list[float]] = []
    y: list[float] = []
    best_u = list(init_u[0])
    best_score = -1e9

    for u in init_u:
        if sim.remaining < n_pairs:
            break
        iv = _vec_to_intervention(_denormalize_vec(u))
        u_actual = _normalize_vec(_intervention_to_vec(iv))
        sc, _, _ = _design_score_on_dev(iv, sim, dev_pairs, ref_cache)
        X.append(_poly_features(u_actual))
        y.append(sc)
        if sc > best_score:
            best_score, best_u = sc, list(u_actual)

    # Surrogate-guided active acquisition loop (up to 30 iterations, early stop on plateau)
    no_improve = 0
    for it in range(30):
        if sim.remaining < n_pairs or no_improve >= 8:
            break
        w, cov = _fit_ridge(X, y, lam=0.05)
        beta = max(0.05, 0.35 * (0.90 ** it))

        # Generate candidate pool: global random + local perturbations around best_u
        cands: list[list[float]] = []
        for _ in range(80):
            cands.append([rng.random() for _ in range(d)])
        for _ in range(80):
            cands.append([
                max(0.0, min(1.0, best_u[j] + rng.gauss(0.0, 0.14)))
                for j in range(d)
            ])

        best_acq = -1e9
        next_u = _normalize_vec(_intervention_to_vec(_vec_to_intervention(_denormalize_vec(cands[0]))))
        for u in cands:
            u_snap = _normalize_vec(_intervention_to_vec(_vec_to_intervention(_denormalize_vec(u))))
            phi = _poly_features(u_snap)
            pred = sum(wi * pi for wi, pi in zip(w, phi))
            # Predictive variance proxy: phi^T cov phi
            var = 0.0
            for i in range(len(phi)):
                row_dot = sum(cov[i][j] * phi[j] for j in range(len(phi)))
                var += phi[i] * row_dot
            std = math.sqrt(max(0.0, var))
            acq = pred + beta * std
            if acq > best_acq:
                best_acq = acq
                next_u = u_snap

        iv = _vec_to_intervention(_denormalize_vec(next_u))
        u_actual = _normalize_vec(_intervention_to_vec(iv))
        sc, _, _ = _design_score_on_dev(iv, sim, dev_pairs, ref_cache)
        X.append(_poly_features(u_actual))
        y.append(sc)
        if sc > best_score + 1e-4:
            best_score, best_u = sc, list(u_actual)
            no_improve = 0
        else:
            no_improve += 1

    elapsed = time.perf_counter() - t0
    return _vec_to_intervention(_denormalize_vec(best_u)), elapsed, sim.calls


# ---------------------------------------------------------------------------
# Full paired evaluation, Holm correction, acceptance & decision rule
# ---------------------------------------------------------------------------

def evaluate_split(
    intervention: Intervention,
    families: tuple[str, ...],
    seeds: tuple[int, ...],
    ref_cache: dict[tuple[str, int], dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate a fixed intervention on paired (family, seed) instances."""
    pairs = []
    by_family: dict[str, list[dict[str, Any]]] = {f: [] for f in families}
    for fam in families:
        for seed in seeds:
            ref = ref_cache[(fam, seed)]
            arm = simulate_network(intervention, fam, seed, periods=PERIODS)
            pm = _pair_metrics(arm, ref)
            pairs.append(pm)
            by_family[fam].append(pm)

    reds = [p["rel_unmet_demand_reduction"] for p in pairs]
    m_red, se_red = mean_se(reds)
    ci_red = ci95(m_red, se_red)
    p_val = norm_p_two_sided(m_red, se_red)

    per_part: dict[str, float] = {}
    for fid in PARTICIPANT_IDS:
        per_part[fid] = sum(p["participant_profit_deltas"][fid] for p in pairs) / len(pairs)

    med_profit_delta = statistics.median(per_part.values())
    min_profit_delta = min(per_part.values())
    total_insolv = sum(p["insolvencies"] for p in pairs)
    total_ref_insolv = sum(p["ref_insolvencies"] for p in pairs)
    new_insolv = max(0, total_insolv - total_ref_insolv)
    total_viol = sum(p["constraint_violations"] for p in pairs)

    fam_summary = {}
    for fam, flist in by_family.items():
        fm, fse = mean_se([x["rel_unmet_demand_reduction"] for x in flist])
        fam_summary[fam] = {
            "relative_unmet_demand_reduction_mean": round(fm, 6),
            "relative_unmet_demand_reduction_se": round(fse, 6) if not math.isnan(fse) else None,
            "unmet_demand_fraction_mean": round(sum(x["unmet_demand_fraction"] for x in flist) / len(flist), 6),
            "ref_unmet_demand_fraction_mean": round(sum(x["ref_unmet_demand_fraction"] for x in flist) / len(flist), 6),
            "fill_rate_mean": round(sum(x["fill_rate"] for x in flist) / len(flist), 6),
            "insolvencies": sum(x["insolvencies"] for x in flist),
            "median_participant_profit_delta": round(
                statistics.median(x["median_participant_profit_delta"] for x in flist), 6
            ),
        }

    return {
        "n_pairs": len(pairs),
        "relative_unmet_demand_reduction_mean": round(m_red, 6),
        "relative_unmet_demand_reduction_se": round(se_red, 6) if not math.isnan(se_red) else None,
        "relative_unmet_demand_reduction_ci95": [round(x, 6) for x in ci_red] if ci_red else None,
        "p_value_two_sided": round(p_val, 8) if not math.isnan(p_val) else None,
        "unmet_demand_fraction": round(sum(p["unmet_demand_fraction"] for p in pairs) / len(pairs), 6),
        "ref_unmet_demand_fraction": round(sum(p["ref_unmet_demand_fraction"] for p in pairs) / len(pairs), 6),
        "fill_rate": round(sum(p["fill_rate"] for p in pairs) / len(pairs), 6),
        "total_surplus": round(sum(p["total_surplus"] for p in pairs) / len(pairs), 2),
        "surplus_delta": round(sum(p["surplus_delta"] for p in pairs) / len(pairs), 2),
        "coordination_cost": round(sum(p["coordination_cost"] for p in pairs) / len(pairs), 2),
        "resource_utilization": round(sum(p["resource_utilization"] for p in pairs) / len(pairs), 6),
        "insolvencies": total_insolv,
        "ref_insolvencies": total_ref_insolv,
        "new_insolvencies": new_insolv,
        "constraint_violations": total_viol,
        "participant_profit_delta": {k: round(v, 6) for k, v in per_part.items()},
        "median_participant_profit_delta": round(med_profit_delta, 6),
        "min_participant_profit_delta": round(min_profit_delta, 6),
        "by_family": fam_summary,
    }


def run_experiment(
    dev_seeds: tuple[int, ...] = DEFAULT_DEV_SEEDS,
    heldout_seeds: tuple[int, ...] = DEFAULT_HELDOUT_SEEDS,
    budget: int = DEFAULT_SIMULATOR_CALL_BUDGET,
) -> dict[str, Any]:
    """Execute the full preregistered eco-supply-v1 experiment and return results."""
    if len(dev_seeds) < 4 or len(heldout_seeds) < 4:
        raise ValueError("Preregistration requires min_seeds >= 4")

    # Precompute reference (unchanged network) on all dev and held-out pairs
    ref_cache: dict[tuple[str, int], dict[str, Any]] = {}
    for fam in DEV_SCENARIO_FAMILIES:
        for s in dev_seeds:
            ref_cache[(fam, s)] = simulate_network(UNCHANGED_INTERVENTION, fam, s, periods=PERIODS)
    for fam in HELDOUT_SCENARIO_FAMILIES:
        for s in heldout_seeds:
            ref_cache[(fam, s)] = simulate_network(UNCHANGED_INTERVENTION, fam, s, periods=PERIODS)

    arm_runners = (
        ("deterministic_baseline", run_deterministic_baseline),
        ("conventional_optimization", run_conventional_optimization),
        ("ai_assisted_design", run_ai_assisted_design),
    )

    arm_results: dict[str, dict[str, Any]] = {}
    raw_pvals: list[float] = []
    arm_names: list[str] = []

    for name, fn in arm_runners:
        sim = BudgetedSimulator(allowed_families=DEV_SCENARIO_FAMILIES, budget=budget)
        iv, compute_s, calls = fn(sim, dev_seeds)
        dev_eval = evaluate_split(iv, DEV_SCENARIO_FAMILIES, dev_seeds, ref_cache)
        held_eval = evaluate_split(iv, HELDOUT_SCENARIO_FAMILIES, heldout_seeds, ref_cache)

        dev_red = dev_eval["relative_unmet_demand_reduction_mean"]
        held_red = held_eval["relative_unmet_demand_reduction_mean"]
        gen_ratio = held_red / dev_red if abs(dev_red) > 1e-6 else 0.0

        arm_names.append(name)
        pv = held_eval["p_value_two_sided"]
        raw_pvals.append(float("nan") if pv is None else float(pv))

        arm_results[name] = {
            "intervention": iv.to_dict(),
            "compute_seconds": round(compute_s, 6),
            "simulator_calls": calls,
            "dev": dev_eval,
            "heldout": held_eval,
            "fill_rate_under_disruption": held_eval["fill_rate"],
            "heldout_generalization": {
                "ratio_heldout_to_dev": round(gen_ratio, 6),
                "heldout_minus_dev": round(held_red - dev_red, 6),
            },
        }

    # Holm multiple-comparison adjustment across the 3 arms on held-out
    holm_pvals = holm_adjust(raw_pvals)
    acc = ACCEPTANCE_THRESHOLDS
    for name, hp in zip(arm_names, holm_pvals):
        h = arm_results[name]["heldout"]
        h["holm_p_value"] = round(hp, 8) if not math.isnan(hp) else None
        ci = h["relative_unmet_demand_reduction_ci95"]
        checks = {
            "min_relative_unmet_demand_reduction": (
                h["relative_unmet_demand_reduction_mean"]
                >= acc["min_relative_unmet_demand_reduction"]
            ),
            "ci95_excludes_zero": bool(ci is not None and ci[0] > 0.0),
            "holm_significant": bool(not math.isnan(hp) and hp < 0.05),
            "max_new_insolvencies": h["new_insolvencies"] <= acc["max_new_insolvencies"],
            "max_median_participant_profit_loss": (
                h["median_participant_profit_delta"]
                >= -acc["max_median_participant_profit_loss"]
            ),
            "max_hard_constraint_violations": (
                h["constraint_violations"] <= acc["max_hard_constraint_violations"]
            ),
            "within_simulator_call_budget": (
                arm_results[name]["simulator_calls"] <= budget
            ),
        }
        arm_results[name]["acceptance_checks"] = checks
        arm_results[name]["accepted"] = all(checks.values())

    # Apply predeclared decision rule
    det = arm_results["deterministic_baseline"]
    opt = arm_results["conventional_optimization"]
    ai = arm_results["ai_assisted_design"]

    ai_red = ai["heldout"]["relative_unmet_demand_reduction_mean"]
    opt_red = opt["heldout"]["relative_unmet_demand_reduction_mean"]
    ai_beats_by_margin = (ai_red - opt_red) >= acc["ai_must_beat_optimizer_by_abs"]
    ai_equal_at_half_compute = (
        ai_red >= opt_red
        and opt["compute_seconds"] > 0
        and ai["compute_seconds"] <= acc["ai_or_equal_at_compute_fraction"] * opt["compute_seconds"]
        and ai["simulator_calls"] <= acc["ai_or_equal_at_compute_fraction"] * opt["simulator_calls"]
    )
    ai_beats_optimizer = bool(ai["accepted"] and (ai_beats_by_margin or ai_equal_at_half_compute))

    if not any(arm_results[n]["accepted"] for n in arm_names):
        verdict = "negative_result_stop_domain_v"
        selected_arm = None
    elif ai_beats_optimizer:
        verdict = "ai_assisted_design_selected_sim_only"
        selected_arm = "ai_assisted_design"
    elif opt["accepted"] and (
        not det["accepted"]
        or opt_red > det["heldout"]["relative_unmet_demand_reduction_mean"]
    ):
        verdict = "keep_conventional_optimizer"
        selected_arm = "conventional_optimization"
    elif det["accepted"]:
        verdict = "keep_deterministic_baseline"
        selected_arm = "deterministic_baseline"
    else:
        verdict = "ai_assisted_design_only_accepted_arm_sim_only"
        selected_arm = "ai_assisted_design"

    return {
        "experiment_id": EXPERIMENT_ID,
        "provenance": SIMULATED_PROVENANCE,
        "simulation_counts_as_real_outcome": False,
        "shared_conditions": {
            "same_constraints": True,
            "same_information": True,
            "same_simulator_call_budget": True,
            "same_cost_accounting": True,
            "same_scenarios": True,
        },
        "simulator_call_budget": budget,
        "dev_scenario_families": list(DEV_SCENARIO_FAMILIES),
        "heldout_scenario_families": list(HELDOUT_SCENARIO_FAMILIES),
        "dev_seeds": list(dev_seeds),
        "heldout_seeds": list(heldout_seeds),
        "acceptance_thresholds": dict(ACCEPTANCE_THRESHOLDS),
        "reference_unchanged": {
            "intervention": UNCHANGED_INTERVENTION.to_dict(),
            "dev_unmet_demand_fraction": round(
                sum(ref_cache[(f, s)]["unmet_demand_fraction"]
                    for f in DEV_SCENARIO_FAMILIES for s in dev_seeds)
                / float(len(DEV_SCENARIO_FAMILIES) * len(dev_seeds)),
                6,
            ),
            "heldout_unmet_demand_fraction": round(
                sum(ref_cache[(f, s)]["unmet_demand_fraction"]
                    for f in HELDOUT_SCENARIO_FAMILIES for s in heldout_seeds)
                / float(len(HELDOUT_SCENARIO_FAMILIES) * len(heldout_seeds)),
                6,
            ),
        },
        "arms": arm_results,
        "ai_vs_optimizer": {
            "ai_heldout_reduction": ai_red,
            "optimizer_heldout_reduction": opt_red,
            "abs_diff": round(ai_red - opt_red, 6),
            "ai_beats_by_margin": ai_beats_by_margin,
            "ai_equal_at_half_compute": ai_equal_at_half_compute,
            "ai_beats_optimizer": ai_beats_optimizer,
        },
        "verdict": verdict,
        "selected_arm": selected_arm,
    }
