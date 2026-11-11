"""Step-0 citizen-field gate: defer to rules when citizens are live.

The diagnosis was misuse not blindness — the fields enter obs but the
action layer reacts too late. The gate reads c_* observables at STEP 0
(they're live immediately) and routes the whole episode to the rules
policy when the citizens regime is active — the model doesn't get a
chance to misuse what it detected.

gate(obs) decides ONCE at episode start; per-step gating is what the
earlier lagging-detector failure proved doesn't work.
"""

CITIZEN_FIELDS = (15, 16, 17)


def citizens_live(obs, eps: float = 1e-9) -> bool:
    """Any nonzero citizen observable at step 0 = citizens regime."""
    try:
        vals = [float(obs[f]) for f in CITIZEN_FIELDS if f < len(obs)]
    except (TypeError, IndexError):
        vals = []
    return any(abs(v) > eps for v in vals)


def gated_policy(obs, policy_fn, rules_fn):
    """One call, one decision: citizen regime -> rules, else policy."""
    return rules_fn(obs) if citizens_live(obs) else policy_fn(obs)


def run_gated_episode(env, policy_fn, rules_fn, max_steps: int = 24) -> dict:
    """Drive one episode: at step 0 the regime is decided once; every
    action after that uses the chosen policy. Returns survival +
    which policy ran, so the mechanism is auditable."""
    env.reset()
    obs = env.obs_state().tolist()[0] if hasattr(
        env.obs_state(), 'tolist') else env.obs_state()[0]
    regime = "citizens" if citizens_live(obs) else "standard"
    fn = rules_fn if regime == "citizens" else policy_fn
    steps, done = 0, False
    while not done and steps < max_steps:
        a = fn(obs)
        s, r, done, info = env.step(int(a), [0.5] * 4)
        obs = s.tolist()[0] if hasattr(s, 'tolist') else s[0]
        steps += 1
    alive = env.state.cash > 0
    return {"regime": regime, "policy_used": fn.__name__ if hasattr(
                fn, '__name__') else str(fn),
            "steps": steps, "survived": bool(alive)}
