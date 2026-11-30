"""Known-ground-truth verification of the causal evidence gate
(IBR document §9).

Demonstrates the distinction the gate enforces, measured end-to-end in an
environment whose causal structure we control:

  1. GROUND TRUTH -- paired do() interventions: at each collected state,
     apply PRICE-UP vs WAIT with identical rng state (snapshot/restore).
     The paired revenue-delta difference is exact identification.
  2. CONFOUNDED OBSERVATIONAL ARM -- assignment depends on state:
     price-up iff revenue > median (revenue level drives both the
     'decision' and the next-step revenue delta -- measured corr ~0.5;
     the document's seasonal-demand example made literal). The naive treated-vs-control difference is
     shown to be biased against ground truth.
  3. RANDOMIZED CONTROLLED ARM -- assignment is a coin flip; the same
     estimator recovers the ground-truth effect within declared
     uncertainty.
  4. GATE VERDICTS -- the observational claim must NOT classify as
     identified; the controlled claim may; both classifications are
     emitted with the measured estimates.

    PYTHONPATH=. python scripts/causal_gate_eval.py
"""
import json
import random
import statistics
import time

from belief.causal_gate import gate
from env.economy import EconomyConfig, EconomyEnv

PRICE_UP = (0, [0.9, 0.0, 0.0, 0.0])       # price *= 1.4
WAIT = (10, [0.0] * 4)


def _collect_states(n_episodes: int, horizon: int, seed: int,
                    cfg: EconomyConfig) -> list:
    """Roll plain episodes; record (env_snapshot, regime) pairs at each
    step. The snapshot is the full counterfactual state — the same list
    feeds every arm so all comparisons are paired on states."""
    states = []
    for ep in range(n_episodes):
        env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed + ep}))
        env.reset()
        for _ in range(horizon):
            states.append((env.snapshot(), env.state.revenue))
            env.step(10, [0.0] * 4)          # plain WAIT rollout
    return states


def _revenue_delta(env_cfg, snap, action) -> float:
    env = EconomyEnv(env_cfg)
    env.restore(snap)
    before = env.state.revenue
    env.step(*action)
    return env.state.revenue - before


def _mean(xs: list) -> float:
    return sum(xs) / len(xs) if xs else float("nan")


def _se(xs: list) -> float:
    return statistics.pstdev(xs) / (len(xs) ** 0.5) if len(xs) > 1 else 0.0


def main():
    t0 = time.time()
    cfg = EconomyConfig()
    states = _collect_states(n_episodes=6, horizon=12, seed=7300, cfg=cfg)
    print(f"collected {len(states)} decision states")

    # ---- 1. exact ground truth via paired do() -------------------------
    diffs = []
    env_cfg = EconomyConfig()
    for snap, _ in states:
        d_up = _revenue_delta(env_cfg, snap, PRICE_UP)
        d_wt = _revenue_delta(env_cfg, snap, WAIT)
        diffs.append(d_up - d_wt)
    truth = _mean(diffs)
    truth_se = _se(diffs)
    print(f"ground truth price-up effect on 1-step revenue: "
          f"{truth:+.4f} +- {truth_se:.4f}")

    # ---- 2. confounded observational arm -------------------------------
    # Assignment depends on current revenue, which correlates ~0.5 with
    # the outcome delta in this env — "firms raise prices when business
    # is booming". The naive treated-vs-control difference conflates the
    # level effect with the treatment effect.
    med_rev = statistics.median(rev for _, rev in states)
    treated, control = [], []
    for snap, rev in states:
        action = PRICE_UP if rev > med_rev else WAIT
        d = _revenue_delta(env_cfg, snap, action)
        (treated if action is PRICE_UP else control).append(d)
    e_obs = _mean(treated) - _mean(control)

    # ---- 3. randomized controlled arm ----------------------------------
    rng = random.Random(20261130)
    rt, rc = [], []
    for snap, _ in states:
        action = PRICE_UP if rng.random() < 0.5 else WAIT
        d = _revenue_delta(env_cfg, snap, action)
        (rt if action is PRICE_UP else rc).append(d)
    e_ctrl = _mean(rt) - _mean(rc)
    e_ctrl_se = (_se(rt) ** 2 + _se(rc) ** 2) ** 0.5

    # ---- 4. gate verdicts ----------------------------------------------
    obs_claim = gate({
        "claim": "raising price increases revenue",
        "subject": "price_up action", "outcome": "next-month revenue",
        "evidence": [{"kind": "observational_stream",
                      "source_id": "confounded-rollout-v1",
                      "basis": "simulated"}],
        "effect_estimate": e_obs})
    mech_claim = gate({
        "claim": "raising price increases revenue",
        "subject": "price_up action", "outcome": "next-month revenue",
        "mechanism": "higher price raises per-sale revenue unless demand "
                     "elasticity dominates",
        "evidence": [{"kind": "observational_stream",
                      "source_id": "confounded-rollout-v1",
                      "basis": "simulated"}],
        "effect_estimate": e_obs})
    ctrl_claim = gate({
        "claim": "raising price increases revenue",
        "subject": "price_up action", "outcome": "next-month revenue",
        "mechanism": "randomized assignment removes confounding",
        "evidence": [{"kind": "controlled_intervention",
                      "source_id": "randomized-arm-v1",
                      "basis": "simulated"}],
        "effect_estimate": e_ctrl,
        "uncertainty": 2 * e_ctrl_se,
        "confounders": ["revenue level", "regime", "competitor prices"]})

    bias_obs = e_obs - truth
    bias_ctrl = e_ctrl - truth
    result = {
        "artifact": "causal-gate-eval-v1",
        "evidence_label": "[MEASURED synthetic-local]",
        "scope": "machinery verification in a controlled synthetic env; "
                 "not a real causal claim",
        "n_states": len(states),
        "ground_truth": {"effect": truth, "se": truth_se,
                         "method": "paired do() snapshot/restore"},
        "observational_arm": {"estimate": e_obs, "bias_vs_truth": bias_obs,
                              "n_treated": len(treated),
                              "n_control": len(control),
                              "assignment": "revenue > median -> price_up"},
        "controlled_arm": {"estimate": e_ctrl, "se": e_ctrl_se,
                           "bias_vs_truth": bias_ctrl,
                           "n_treated": len(rt), "n_control": len(rc),
                           "assignment": "coin flip"},
        "gate_verdicts": {"observational": obs_claim,
                          "mechanistic": mech_claim,
                          "controlled": ctrl_claim},
        "verification": {
            "observational_not_identified":
                obs_claim["level"] != "identified_intervention",
            "observational_no_effect_claim":
                obs_claim["permits_effect_claim"] is False,
            "controlled_identified":
                ctrl_claim["level"] == "identified_intervention",
            "controlled_estimate_covers_truth":
                abs(bias_ctrl) <= 2 * e_ctrl_se,
            "confounded_bias_exceeds_controlled":
                abs(bias_obs) > abs(bias_ctrl),
        },
        "wall_seconds": round(time.time() - t0, 1),
    }
    result["all_checks_passed"] = all(result["verification"].values())

    out = "data/causal_gate_eval_v1.json"
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, indent=1)
    print(f"observational est {e_obs:+.4f} (bias {bias_obs:+.4f}) | "
          f"controlled est {e_ctrl:+.4f} (bias {bias_ctrl:+.4f})")
    print(f"gate: obs={obs_claim['level']} mech={mech_claim['level']} "
          f"ctrl={ctrl_claim['level']}")
    print(f"all checks passed: {result['all_checks_passed']}")
    print(f"results -> {out}")
    return 0 if result["all_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
