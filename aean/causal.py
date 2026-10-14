"""Causal layer -- interventions and counterfactuals, first-class.

Distinction this module enforces (Pearl):
  observe(X)   -- conditioning: what usually accompanies X
  do(X)        -- intervention: break X's incoming edges, force the value
  counterfactual -- same world, different past action

The graph is DECLARED at this scale (CAUSAL_EDGES, hand-specified from
domain knowledge), not discovered -- learned causal discovery over real
trajectories is a research problem and is flagged as such in the README.
What the graph buys now: interventions get routed to descendants, and
counterfactuals are structurally distinct from observations.
"""

from .worldstate import CAUSAL_EDGES, FIELD_BY_NAME, WorldState

# parent -> children adjacency
DESCENDANTS = {}
for parent, child in CAUSAL_EDGES:
    DESCENDANTS.setdefault(parent, []).append(child)


def affected_by(field_name: str) -> list:
    """Downstream fields an intervention on `field_name` propagates to
    (transitive children in the declared graph)."""
    out, frontier = [], list(DESCENDANTS.get(field_name, []))
    while frontier:
        n = frontier.pop(0)
        if n not in out:
            out.append(n)
            frontier.extend(DESCENDANTS.get(n, []))
    return out


def intervene_tokens(obs_tokens, field_name: str, bin_value: int):
    """do(field=bin) directly on the quantized obs token layout -- the
    cheap path used inside imagined rollouts. Breaks incoming edges by
    overwriting the field's token; downstream fields are NOT auto-updated
    (that's the dynamics model's job on the next step)."""
    from env.economy import BINS_PER_FIELD
    i = FIELD_BY_NAME[field_name]
    t = obs_tokens.clone()
    t[0, i] = i * BINS_PER_FIELD + min(BINS_PER_FIELD - 1,
                                       max(0, bin_value))
    return t


def counterfactual(model, state: WorldState, intervention: dict,
                   horizon: int = 4, n_futures: int = 6,
                   temperature: float = 1.0, seed: int = 0):
    """counterfactual(state, intervention) -- the explicit API from the
    design. Takes a realized (or believed) state, applies do()
    interventions, then simulates futures forward. Result is tagged
    basis='counterfactual' all the way down -- NEVER ground truth."""
    from .worldsim import simulate_futures
    from .actions import ActionType

    ws = state
    for field_name, value in intervention.items():
        ws = ws.intervene(field_name, value)
    res = simulate_futures(model, ws.to_tokens(),
                           ActionType.WAIT.value, [0.0] * 4,
                           n_futures=n_futures, horizon=horizon,
                           temperature=temperature, seed=seed)
    res["basis"] = "counterfactual"
    res["ground_truth"] = False
    res["intervention"] = intervention
    res["affected_fields"] = sorted(
        {d for f in intervention for d in affected_by(f)})
    return res


def compare_interventions(model, state: WorldState,
                          interventions: dict, horizon: int = 4,
                          n_futures: int = 6, seed: int = 0):
    """What if X vs what if Y -- compare the downstream distributions of
    several do() operations on the SAME state. Uses common seeds per
    intervention for fair comparison (common random numbers)."""
    out = {}
    for name, iv in interventions.items():
        out[name] = counterfactual(model, state, iv, horizon=horizon,
                                   n_futures=n_futures, seed=seed)
    return out
