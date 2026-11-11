"""Ensemble world-model queries -- the epistemic/aleatoric split.

Design idea 8: the two uncertainty kinds must NOT be collapsed.
  aleatoric -- the environment itself is stochastic
               -> mean per-head predictive entropy
  epistemic  -- the model doesn't know this region
               -> disagreement ACROSS ensemble heads
               = H(E_k[p_k]) - E_k[H[p_k]]   (mutual information)

Deep-ensemble epistemic estimates (Lakshminarayanan 2017; Chua 2018 /
PETS-style disagreement) are the standard scalable estimator; at this
scale the heads share one backbone and differ only in the final linear,
so the signal is real but shallow -- documented honestly.

Idea 15: the disagreement map itself is information -- high-epistemic
fields/regions are where (a) active observation pays most and
(b) sandbox commit gates should tighten.
"""

import torch
import torch.nn.functional as F

from env.economy import with_action


def wm_predict_ensemble(model, obs_tokens, action_idx, params,
                        device=None) -> dict:
    """One forward -> per-field predictive distributions + decomposition.

    Returns:
      probs       (F, bins) consensus predictive distribution
      bins        (F,)      argmax per field (consensus)
      aleatoric   (F,)      mean per-head entropy
      epistemic   (F,)      head disagreement (MI estimate)
      disagreement float    mean epistemic across fields
    """
    if device is not None:
        obs_tokens = obs_tokens.to(device)
    seq = with_action(obs_tokens, action_idx, params)
    with torch.no_grad():
        out = model(seq)
    canonical = F.softmax(out["wm_logits"][0].float(), dim=-1)  # (F,bins)
    ens = out["wm_ensemble"]
    if ens is None:
        p = canonical.unsqueeze(0)                              # (1,F,bins)
    else:
        p = torch.cat([canonical.unsqueeze(0),
                       F.softmax(ens[0].float(), dim=-1)], 0)   # (K,F,bins)
    mean_p = p.mean(0)                                          # (F,bins)
    ent = lambda q: -(q * q.clamp_min(1e-9).log()).sum(-1)
    total = ent(mean_p)                                         # (F,)
    aleatoric = ent(p).mean(0)                                  # (F,)
    epistemic = (total - aleatoric).clamp_min(0.0)              # (F,)
    return {
        "probs": mean_p,
        "bins": mean_p.argmax(-1),
        "aleatoric": aleatoric,
        "epistemic": epistemic,
        "disagreement": epistemic.mean().item(),
        "basis": "simulated", "ground_truth": False,
    }


def disagreement_map(model, obs_tokens, action_idx, params,
                     device=None) -> dict:
    """Per-field epistemic map -- which state fields the ensemble
    disagrees on most for this action. Feeds active observation and
    the sandbox gate."""
    r = wm_predict_ensemble(model, obs_tokens, action_idx, params,
                            device=device)
    from .worldstate import FIELD_SCHEMA
    return {
        FIELD_SCHEMA[f][1]: {
            "epistemic": r["epistemic"][f].item(),
            "aleatoric": r["aleatoric"][f].item(),
        }
        for f in range(r["epistemic"].shape[0])
    } | {"basis": "simulated", "ground_truth": False}
