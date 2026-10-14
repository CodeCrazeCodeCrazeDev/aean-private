"""Procedural economy generation along the sector axes, plus the adversarial
sampler that steers generation toward the policy's current weaknesses.

The four axes are the curriculum dimensions. Each procedural spec derives
its dynamics from them -- capital intensity raises fixed costs and round
sizes, cycle time delays all market feedback, regulatory load prices
compliance into burn and shock probability, network effects compound demand
with installed base.
"""

import random
from dataclasses import dataclass, field


@dataclass
class SectorAxes:
    """All in [0, 1]. These are the dimensions along which a 'family' of
    economies varies; generalization across them is the design goal."""
    capital_intensity: float = 0.5   # fixed costs, round sizes, build cost
    cycle_time: float = 0.5          # 0 = fast feedback, 1 = quarters of lag
    regulatory_load: float = 0.2     # compliance cost + shock probability
    network_effects: float = 0.3     # demand compounds with installed base

    def bin(self) -> tuple:
        return tuple(int(a * 4) for a in (
            self.capital_intensity, self.cycle_time,
            self.regulatory_load, self.network_effects))


@dataclass
class EconomySpec:
    """A fully instantiated economy instance."""
    axes: SectorAxes
    market_size: float
    price_sensitivity: float
    competitor_count: int
    competitor_strength: float
    base_growth: float
    fixed_cost: float            # monthly overhead, scales w/ capital intensity
    compliance_cost: float       # monthly, scales w/ regulatory load
    reg_shock_prob: float
    raise_difficulty: float      # investor skepticism, scales w/ capital need
    network_gamma: float         # installed-base exponent on demand
    feedback_delay: int          # months before actions show market effect
    segment_weights: list        # demand split across customer segments


def sample_axes(rng: random.Random) -> SectorAxes:
    return SectorAxes(*(rng.random() for _ in range(4)))


def spec_from_axes(axes: SectorAxes, rng: random.Random) -> EconomySpec:
    """Map axes -> concrete dynamics parameters."""
    n_seg = rng.choice([2, 3])
    weights = sorted((rng.random() + 0.2 for _ in range(n_seg)), reverse=True)
    total = sum(weights)
    return EconomySpec(
        axes=axes,
        market_size=rng.uniform(0.4, 3.0),
        price_sensitivity=rng.uniform(0.5, 2.5),
        competitor_count=rng.randint(1, 4),
        competitor_strength=rng.uniform(0.2, 1.5),
        base_growth=rng.uniform(-0.01, 0.05) * (1 - 0.5 * axes.cycle_time),
        fixed_cost=0.02 + 0.10 * axes.capital_intensity,
        compliance_cost=0.02 * axes.regulatory_load,
        reg_shock_prob=0.01 + 0.05 * axes.regulatory_load,
        raise_difficulty=0.4 + 0.6 * axes.capital_intensity,
        network_gamma=axes.network_effects,
        feedback_delay=1 + int(4 * axes.cycle_time),
        segment_weights=[w / total for w in weights],
    )


class AdversarialSampler:
    """Steers axis sampling toward regions where the policy currently fails.

    Maintains per-axis failure-rate histograms; proposes candidates drawn
    uniformly, then keeps the candidate with the highest predicted failure
    probability. Anti-curriculum: train hardest where the model is weakest.
    """

    def __init__(self, n_bins: int = 4, n_candidates: int = 16,
                 explore: float = 0.2):
        self.n_bins = n_bins
        self.n_candidates = n_candidates
        self.explore = explore
        # per-axis histograms: counts[axis][bin], deaths[axis][bin]
        self.counts = [[0] * n_bins for _ in range(4)]
        self.deaths = [[0] * n_bins for _ in range(4)]

    def record(self, axes: SectorAxes, died: bool):
        for i, v in enumerate((axes.capital_intensity, axes.cycle_time,
                               axes.regulatory_load, axes.network_effects)):
            b = min(self.n_bins - 1, int(v * self.n_bins))
            self.counts[i][b] += 1
            self.deaths[i][b] += int(died)

    def _failure_rate(self, axes: SectorAxes) -> float:
        rates = []
        for i, v in enumerate((axes.capital_intensity, axes.cycle_time,
                               axes.regulatory_load, axes.network_effects)):
            b = min(self.n_bins - 1, int(v * self.n_bins))
            c = self.counts[i][b]
            rates.append((self.deaths[i][b] + 0.5) / (c + 1.0))  # smoothed
        return sum(rates) / 4

    def sample(self, rng: random.Random) -> SectorAxes:
        if rng.random() < self.explore or not any(
                any(c) for c in self.counts):
            return sample_axes(rng)
        cands = [sample_axes(rng) for _ in range(self.n_candidates)]
        return max(cands, key=self._failure_rate)
