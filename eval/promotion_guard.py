"""Read-only non-inferiority guard for model-promotion evidence.

eval-track-v1 is frozen: its historical verdict rule is preserved unchanged.
This module does not rewrite that protocol or any artifact. It answers a
separate deployment-qualification question the audit raised: absence of a
statistically significant loss is not evidence that meaningful harm is absent.
"""
from __future__ import annotations

import math


def _finite_pair(value, name: str) -> tuple[float, float]:
    if (not isinstance(value, (list, tuple)) or len(value) != 2
            or any(isinstance(x, bool) or not isinstance(x, (int, float))
                   or not math.isfinite(x) for x in value)):
        raise ValueError(f"{name} must be a finite (lower, upper) pair")
    return float(value[0]), float(value[1])


def evaluate_promotion_guard(deltas_by_arm: dict, table_names: list[str], *,
                             noninferiority_margin: float = -0.05,
                             min_paired: int = 8) -> dict:
    """Evaluate powered non-inferiority evidence for candidate arms.

    A candidate passes only when every table's lower confidence bound is at or
    above ``noninferiority_margin`` and every table has at least ``min_paired``
    paired observations. Passing this guard is still not deployment authority;
    it is one necessary statistical condition for considering a default change.
    """
    if (isinstance(noninferiority_margin, bool)
            or not isinstance(noninferiority_margin, (int, float))
            or not math.isfinite(noninferiority_margin)):
        raise ValueError("noninferiority margin must be finite")
    if isinstance(min_paired, bool) or not isinstance(min_paired, int) \
            or min_paired <= 0:
        raise ValueError("min_paired must be a positive integer")

    reasons: list[str] = []
    arms = {}
    for arm, tables in deltas_by_arm.items():
        arm_rows = {}
        arm_ok = True
        for table in table_names:
            row = tables.get(table)
            if not isinstance(row, dict):
                arm_ok = False
                reasons.append(f"{arm}/{table}: missing paired result")
                continue
            n = row.get("n_paired")
            underpowered = bool(row.get("underpowered")) or (
                not isinstance(n, int) or n < min_paired)
            if underpowered:
                arm_ok = False
                reasons.append(
                    f"{arm}/{table}: underpowered "
                    f"(n_paired={n!r}, required>={min_paired})")
            lower, _upper = _finite_pair(row.get("ci95"), "ci95")
            if lower < noninferiority_margin:
                arm_ok = False
                reasons.append(
                    f"{arm}/{table}: non-inferiority not established "
                    f"(lower CI {lower:.4f} < margin "
                    f"{noninferiority_margin:.4f})")
            arm_rows[table] = {
                "n_paired": n,
                "ci95_lower": lower,
                "noninferiority_margin": noninferiority_margin,
                "powered": not underpowered,
                "noninferior": lower >= noninferiority_margin,
            }
        arms[arm] = {"tables": arm_rows, "noninferiority_passed": arm_ok}

    return {
        "contract": "promotion-noninferiority-guard-v1",
        "promotion_guard_passed": bool(arms) and all(
            a["noninferiority_passed"] for a in arms.values()),
        "arms": arms,
        "reasons": reasons,
        "deployment_authority": False,
        "changes_default_policy": False,
    }
