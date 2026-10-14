"""Active observation -- choose what to look at, not just what to do.

Idea 16: instead of passively receiving data, ask which observation
would most reduce uncertainty. Plan2Explore / disagreement-curiosity
style: the epistemic part of uncertainty is reducible BY DATA, so the
most informative probe is the action whose predicted next state the
ensemble disagrees on most (per unit cost).

Cost-awareness matters: an informative probe that burns runway is a
bad probe when cash is tight. Score = expected disagreement / cost.
"""

import torch

from .ensemble import wm_predict_ensemble


# rough cost estimate per action type for probe pricing -- the real-world
# cost of TAKING the action to learn from it, not the sim cost. PIVOT is
# expensive (position reset), KILL is terminal (priced near-infinite so
# info/cost can never recommend it), WAIT is the genuinely cheap probe.
ACTION_COST = [0.5, 1.0, 1.0, 0.8, 0.5, 0.5, 1.0, 0.2, 0.8, 50.0, 0.05]


def observation_candidates(model, obs_tokens, candidates,
                           device=None) -> list:
    """Rank candidate actions by information-per-cost.

    Returns list of {action_idx, info_gain, cost, score, basis}.
    info_gain proxy: epistemic disagreement of the predicted next state
    -- where the ensemble disagrees, observing reality teaches the most.
    """
    out = []
    for a, p in candidates:
        r = wm_predict_ensemble(model, obs_tokens, a, p, device=device)
        cost = ACTION_COST[a] if a < len(ACTION_COST) else 0.5
        # cash-bin disagreement is survival-relevant information;
        # weight it double
        info = r["epistemic"].mean().item() + r["epistemic"][0].item()
        out.append({"action_idx": a, "params": list(p),
                    "info_gain": info, "cost": cost,
                    "score": info / max(cost, 0.1),
                    "basis": "simulated", "ground_truth": False})
    out.sort(key=lambda d: -d["score"])
    return out
