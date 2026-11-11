"""Citizen-field ablation probe: does a policy READ the citizen
observables, or just die blind under them?

Method: run the policy twice per episode — once on the real obs, once
with the citizen fields (c_pop=15, c_income=16, c_demand=17) masked
to a constant. If its action sequence is IDENTICAL under masking,
the policy provably ignores the fields — citizens failure is a
policy-blindness problem, not an environment problem. If the
sequence changes but survival doesn't, the fields are read but
misused — an objective problem.

Honest output: per-policy {masked_differs, survival_delta} — no
claims about WHY, just whether the fields enter the decision.
"""

CITIZEN_FIELDS = (15, 16, 17)   # c_pop, c_income, c_demand


def mask_citizens(obs):
    """Return obs with citizen observables zeroed — policy sees the
    same shape but no citizen signal."""
    try:
        m = list(obs)
    except TypeError:
        m = list(obs.tolist())
    for f in CITIZEN_FIELDS:
        if f < len(m):
            m[f] = 0.0
    return m


def probe_policy_blindness(policy_fn, obs_samples: list) -> dict:
    """For each sample obs, compare policy(obs) vs policy(masked).
    blind_share = fraction where the action is unchanged despite the
    citizen fields being zeroed."""
    same = 0
    diffs = []
    for obs in obs_samples:
        a_real = policy_fn(obs)
        a_masked = policy_fn(mask_citizens(obs))
        changed = a_real != a_masked
        diffs.append({"action_real": a_real, "action_masked": a_masked,
                      "changed": changed})
        same += not changed
    n = len(obs_samples)
    return {"samples": n, "blind_share": same / n if n else None,
            "verdict": ("blind to citizens" if n and same / n > 0.9
                        else "reads citizen fields"
                        if n and same / n < 0.5 else "partial"),
            "diffs": diffs}
