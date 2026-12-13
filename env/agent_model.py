"""Bounded theory of mind -- models of the other agents in the world.

The world contains agents with goals, beliefs, and strategies. Rather
than treating competitor behavior as environment noise, maintain a
per-competitor Bayesian model: a posterior over the known strategy
classes, updated from observed actions, used to predict what they do
next and to flag when a competitor behaves unlike ANY known strategy
(a rival-model unknown-unknown).

Bounded deliberately: one level of recursion only (my model OF them).
Their model of me, and deeper nesting, is the research extension --
the posterior interface is the same.

Provenance: posteriors here are BELIEFS about hidden strategy classes,
never observed fact -- every output is tagged accordingly.
"""

import math
from collections import deque

from .agents import HeuristicCompetitor, C_PRICE, C_BUILD, C_SPEND, C_WAIT

STRATEGIES = HeuristicCompetitor.STRATEGIES
N_ACTIONS = 4


class CompetitorModel:
    """P(strategy | observed action history) for one competitor.

    Likelihood model: each strategy has a characteristic action
    signature conditional on the obs it saw (share vs leader price).
    Dirichlet(1) prior -> posterior via counts of likelihood-weighted
    observations.
    """

    def __init__(self, window: int = 12):
        self.posterior = {s: 1.0 / len(STRATEGIES) for s in STRATEGIES}
        self._logw = {s: 0.0 for s in STRATEGIES}   # log-evidence scores
        self.history = deque(maxlen=window)          # (obs, action_idx)

    def observe(self, obs: dict, action_idx: int):
        self.history.append((dict(obs), action_idx))
        # Recompute evidence over the bounded window only -- old
        # observations fall out of the deque, which is the forgetting
        # the docstring promises: the posterior tracks strategy
        # *changes* instead of freezing on whatever scored first.
        self._logw = {s: 0.0 for s in STRATEGIES}
        for o, a in self.history:
            for s in STRATEGIES:
                self._logw[s] += math.log(
                    max(_action_likelihood(s, o, a), 1e-6))
        self._renormalize()

    def _renormalize(self):
        # softmax over accumulated log-evidence, with forgetting so the
        # model tracks strategy *changes* rather than freezing
        mx = max(self._logw.values())
        w = {s: math.exp(v - mx) for s, v in self._logw.items()}
        z = sum(w.values())
        self.posterior = {s: w[s] / z for s in STRATEGIES}

    def predict_action(self, obs: dict) -> dict:
        """Posterior-weighted predicted action distribution."""
        dist = {a: 0.0 for a in range(N_ACTIONS)}
        for s, p in self.posterior.items():
            pred = _strategy_action(s, obs)
            dist[pred] += p
        return dist

    def entropy(self) -> float:
        ps = [p for p in self.posterior.values() if p > 0]
        return -sum(p * math.log(p) for p in ps)

    def anomalous(self, obs: dict, action_idx: int,
                  thresh: float = 1e-3) -> bool:
        """The rival did something no known strategy would plausibly do --
        the bounded-ToM unknown-unknown signal."""
        return all(_action_likelihood(s, obs, action_idx) < thresh
                   for s in STRATEGIES)


def _action_likelihood(strategy: str, obs: dict, action_idx: int) -> float:
    """How characteristic is action_idx of `strategy` given obs?
    Soft likelihoods, not rules -- strategies have noise."""
    pred = _strategy_action(strategy, obs)
    return 0.7 if action_idx == pred else 0.1


def _strategy_action(strategy: str, obs: dict) -> int:
    """Deterministic core of each strategy (mirrors HeuristicCompetitor)."""
    if strategy == "incumbent":
        return C_BUILD if obs["cash"] > 2.0 else C_WAIT
    if strategy == "fast_follower":
        return (C_PRICE if obs["leader_price"] < obs["price"] * 0.95
                else C_SPEND)
    if strategy == "aggressive_pricer":
        return C_PRICE if obs["share"] < 0.2 else C_SPEND
    return C_PRICE if (obs["share"] < 0.15
                       and obs["price"] > obs["leader_price"]) else C_WAIT


class RecursiveCompetitor:
    """Level-2 theory of mind: a competitor that models the FOUNDER.

    HeuristicCompetitor reacts to market state. This one keeps a
    FounderModel -- a posterior over founder action tendencies from
    observed founder moves -- and best-responds to what it predicts the
    founder will do, not just what it did last month. In an env populated
    with these, the founder's own world model must include a model of
    agents modeling it: the recursion the design calls for, bounded at
    depth 2.

    Strategy: predict founder's next action; preempt it.
      founder price-cut predicted  -> cut first (steal the move's value)
      founder big-spend predicted  -> defend share (marketing counter)
      founder build/raise predicted -> consolidate (build quality)
      else                          -> optimizer-style default
    """

    def __init__(self, rng, min_observations: int = 0,
                 counts_windowed: bool = False):
        self.rng = rng
        self.min_observations = min_observations
        self.counts_windowed = counts_windowed
        self.founder_actions = deque(maxlen=12)
        self._action_counts = [1.0] * 11      # Laplace-smoothed counts
        self._observations = 0

    def observe_founder(self, action_idx: int):
        if (self.counts_windowed and self.founder_actions.maxlen is not None
                and len(self.founder_actions) == self.founder_actions.maxlen):
            self._action_counts[self.founder_actions[0]] -= 1
        self.founder_actions.append(action_idx)
        self._action_counts[action_idx] += 1
        self._observations += 1

    def predict_founder(self) -> int:
        """Posterior mode of the founder's action distribution."""
        return max(range(11), key=lambda a: self._action_counts[a])

    def act(self, obs: dict) -> tuple:
        if self._observations < self.min_observations:
            return C_WAIT, [0.0]
        pred = self.predict_founder()
        if pred == 0:                                  # PRICE cut coming
            return C_PRICE, [0.85]
        if pred == 6:                                  # SPEND push coming
            return C_SPEND, [0.15]
        if pred in (1, 5):                             # BUILD/RAISE coming
            return C_BUILD, [0.1]
        # default: mild optimization
        if obs["share"] < 0.15 and obs["price"] > obs["leader_price"]:
            return C_PRICE, [0.9]
        return C_WAIT, [0.0]


class AgentModels:
    """Registry of competitor models + aggregate predictions. Feeds the
    planner a posterior-weighted forecast of rival moves per action
    branch, and flags anomalous rivals."""

    def __init__(self, n_competitors: int):
        self.models = [CompetitorModel() for _ in range(n_competitors)]

    def observe_all(self, obs_list, action_list):
        for m, o, a in zip(self.models, obs_list, action_list):
            m.observe(o, a)

    def forecast(self, obs_list) -> list:
        """Per-competitor predicted action distribution + confidence."""
        return [{"action_dist": m.predict_action(o),
                 "strategy_posterior": dict(m.posterior),
                 "confidence": 1.0 - m.entropy() / math.log(len(STRATEGIES)),
                 "basis": "believed"}
                for m, o in zip(self.models, obs_list)]
