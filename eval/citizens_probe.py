"""Citizens-wall probe: does the policy IGNORE citizen fields, or
READ them and rank wrong?

Method: run the same policy on the same env twice — once with real
citizen observables (c_pop, c_income, c_demand = fields 15-17), once
with those fields masked to zero. If the action sequence is
IDENTICAL, the policy isn't reading citizens at all — a data/
masking problem, fixable. If it differs but still dies, it reads
them but ranks wrong — an objective problem, harder.
"""
import torch

CITIZEN_FIELDS = (15, 16, 17)

def mask_citizens(obs: torch.Tensor) -> torch.Tensor:
    m = obs.clone()
    m[..., list(CITIZEN_FIELDS)] = 0
    return m

def probe(policy_fn, env_fn, episodes: int = 4,
          horizon: int = 20) -> dict:
    """policy_fn(obs)->action; env_fn()->env. Runs each episode with
    and without citizen observables; reports whether the chosen
    actions differ — the discriminator between the two failure
    modes."""
    identical, differ, deaths = 0, 0, {"with": 0, "masked": 0}
    for e in range(episodes):
        env_a, env_b = env_fn(), env_fn()
        acts_a, acts_b = [], []
        for t in range(horizon):
            obs = env_a.obs_tokens()
            act = policy_fn(obs)
            acts_a.append(int(act))
            env_a.step(act)
            env_b.step(policy_fn(mask_citizens(obs)))
            # mirror: b's own obs for its policy
            ob = env_b.obs_tokens()
            acts_b.append(int(policy_fn(mask_citizens(ob))))
        if acts_a == acts_b:
            identical += 1
        else:
            differ += 1
        deaths["with"] += bool(getattr(env_a.state, "cash", 1) <= 0)
        deaths["masked"] += bool(getattr(env_b.state, "cash", 1) <= 0)
    same_rate = identical / max(episodes, 1)
    return {"episodes": episodes,
            "identical_action_seqs": identical,
            "differs": differ,
            "citizens_ignored": same_rate > 0.75,
            "deaths": deaths,
            "verdict": ("data/masking: policy ignores citizen fields"
                        if same_rate > 0.75 else
                        "objective: reads citizens, still ranks wrong")}


if __name__ == "__main__":
    import json
    print(json.dumps({"note": "requires a policy+env — call probe()"}))
