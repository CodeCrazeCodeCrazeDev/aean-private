"""Research-only adapter for pinned K3Loop simulator experiments."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Transition:
    observation: object
    proposed_action: int
    executed_action: int
    executed_params: tuple
    reward: float
    done: bool
    next_observation: object
    history: tuple

    def training_pair(self):
        return (self.observation, self.executed_action, list(self.executed_params),
                self.reward, self.done, self.next_observation)


def executed_history(trace, width):
    if width < 0:
        raise ValueError("negative history width")
    if not width:
        return ()
    return tuple((event["action"], event["params"][0]) for event in trace[-width:])


def record_step(env, action, params, width):
    observation = env.obs_features()
    history = executed_history(env.trace, width)
    _, reward, done, _ = env.step(action, list(params))
    executed = env.trace[-1]
    return Transition(observation, action, executed["action"],
                      tuple(executed["params"]), reward, done, env.obs_features(), history)


def decision_with_executed_history(core, env):
    core._ephist = list(executed_history(env.trace, core.transition.hist_k))
    return core.decide(env)


def training_features(model, records):
    """Prepare chronological state/action rows without consulting value joins."""
    import torch

    features = []
    for row in records:
        model.set_history(list(row.history))
        features.append(model._input(row.observation, row.executed_action,
                                     list(row.executed_params)))
    model.set_history([])
    return torch.stack(features)
