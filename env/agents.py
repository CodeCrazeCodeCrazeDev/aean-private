"""Agents populating the economy: heuristic competitors, self-play
checkpoint agents, investors, and the customer-segment demand model.

Anything callable ``agent.act(obs) -> (action_idx, params)`` can be dropped
into a competitor slot -- including earlier AEAN checkpoints, which is what
makes the curriculum self-scaling.
"""

import random
from dataclasses import dataclass


# competitor-level actions (subset of the firm vocabulary)
C_PRICE, C_BUILD, C_SPEND, C_WAIT = 0, 1, 2, 3


class HeuristicCompetitor:
    """Scripted strategy baselines. Replaced by CheckpointAgent as the
    policy improves -- but kept permanently in the mix for diversity."""

    STRATEGIES = ("incumbent", "fast_follower", "aggressive_pricer", "optimizer")

    def __init__(self, strategy: str, rng: random.Random):
        assert strategy in self.STRATEGIES
        self.strategy = strategy
        self.rng = rng

    def act(self, obs: dict) -> tuple:
        """obs: {price, quality, share, leader_price, cash, regime}."""
        if self.strategy == "incumbent":
            # premium pricing, occasional quality investment
            if obs["cash"] > 2.0 and self.rng.random() < 0.3:
                return C_BUILD, [0.1]
            return C_WAIT, [0.0]
        if self.strategy == "fast_follower":
            # undercut the price leader
            if obs["leader_price"] < obs["price"] * 0.95:
                return C_PRICE, [obs["leader_price"] / max(obs["price"], 0.1) * 0.98]
            return C_SPEND, [0.05] if self.rng.random() < 0.4 else (C_WAIT, [0.0])
        if self.strategy == "aggressive_pricer":
            # deep cuts when losing share
            if obs["share"] < 0.2:
                return C_PRICE, [0.8]
            return C_SPEND, [0.1] if self.rng.random() < 0.5 else (C_WAIT, [0.0])
        # optimizer: balanced response
        if obs["share"] < 0.15 and obs["price"] > obs["leader_price"]:
            return C_PRICE, [0.9]
        if obs["quality"] < 0.5 and obs["cash"] > 1.0:
            return C_BUILD, [0.08]
        return C_WAIT, [0.0]


class CheckpointAgent:
    """An earlier AEAN checkpoint playing a competitor. This is self-play:
    as the policy improves, its opponents improve."""

    def __init__(self, model, obs_encoder):
        self.model = model
        self.obs_encoder = obs_encoder   # dict -> LongTensor (1,T)

    def act(self, obs: dict) -> tuple:
        import torch
        with torch.no_grad():
            tokens = self.obs_encoder(obs)
            d = self.model.act(tokens)
        # map firm-level actions onto the competitor subset
        amap = {0: C_PRICE, 1: C_BUILD, 6: C_SPEND}
        return amap.get(d["action_idx"], C_WAIT), d["params"]


@dataclass
class RaiseResult:
    approved: bool
    amount: float
    dilution: float


class InvestorAgent:
    """Fundraising market. Appetite tracks traction and the macro regime;
    skepticism scales with the spec's raise_difficulty."""

    REGIME_APPETITE = {0: 0.4, 1: 1.0, 2: 1.6}   # bear / normal / bull

    def __init__(self, rng: random.Random):
        self.rng = rng

    def evaluate(self, traction: float, growth: float, regime: int,
                 raise_difficulty: float, asked: float) -> RaiseResult:
        appetite = self.REGIME_APPETITE[regime]
        score = (traction * 0.6 + growth * 8.0 + appetite
                 - raise_difficulty * 1.5)
        approved = score > 0.5 or self.rng.random() < max(0.0, score) * 0.2
        if not approved:
            return RaiseResult(False, 0.0, 0.0)
        amount = asked * appetite * min(1.5, traction + 0.5)
        dilution = min(0.5, 0.15 + raise_difficulty * 0.15
                       + (0.15 if regime == 0 else 0.0))
        return RaiseResult(True, amount, dilution)


@dataclass
class CustomerSegment:
    """A demand pool with its own sensitivity and a whale (concentration)
    component -- enterprise segments have concentrated revenue risk."""
    size: float
    price_sensitivity: float
    whale_fraction: float            # share of segment demand in few buyers
    churn_base: float = 0.03

    def demand(self, price: float, quality: float, rep: float,
               network_bonus: float, channel: float) -> float:
        import math
        pf = math.exp(-self.price_sensitivity * (price - 1.0))
        qf = 0.3 + 0.7 * quality
        return self.size * pf * qf * (0.5 + 0.5 * rep) * network_bonus * channel
