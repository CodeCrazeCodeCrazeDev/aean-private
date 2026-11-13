"""Citizen population -- the CitySim pattern adapted to markets.

Inspired by CitySim (Bougie & Watanabe 2025), Generative Agents (Park et
al. 2023), AgentSociety, and Agentopia: a world populated by agents that
each carry personality, memory, goals, and needs, whose aggregate
behavior produces market dynamics that no aggregate formula writes down.

Here the 'citizens' are consumers/accounts inside each market segment.
At this scale they are lightweight parameter agents (not per-citizen LLM
calls -- that is the Scale tier); the architecture is the point: demand
*emerges* from micro-decisions rather than a closed-form share function.

Each citizen has:
  personality : price_sensitivity, quality_sensitivity, novelty_seeking,
                brand_loyalty, risk_tolerance  -- drawn per-citizen,
                correlated with the segment/spec axes
  needs       : need (utility drive that accumulates until served) and
                aspiration (status/quality drive that grows with usage)
  memory      : bounded deque of events -- purchased, churned, saw_marketing,
                dissatisfied -- with decay; memory is what reputation means
  goals       : 'subscribe' | 'evaluate' | 'switch' | 'loyal' -- a goal
                state machine over satisfaction

Honesty invariant: citizen dynamics are a generative model of a market.
Their outputs are SYNTHETIC -- inspectable hypotheses about demand, never
measurements. Every trace record they feed is marked accordingly.
"""

import random
from collections import deque
from dataclasses import dataclass, field


@dataclass
class Citizen:
    cid: int
    segment: int
    # personality (0..1 each)
    price_sens: float
    quality_sens: float
    novelty: float
    loyalty: float
    risk_tol: float
    # needs (accumulate)
    need: float = 0.5          # utility drive; served -> drops, else grows
    aspiration: float = 0.2    # quality/status drive; grows with tenure
    # state
    subscribed: bool = False
    months_sub: int = 0
    goal: str = "evaluate"
    memory: deque = field(default_factory=lambda: deque(maxlen=24))
    # cohort weight: this record stands for `weight` identical citizens.
    # The scale-out path -- a 1M-agent market runs as e.g. 10k simulated
    # citizens at weight=100; per-agent fidelity for boundary cases, bulk
    # aggregation elsewhere (Light Society mixture-of-models pattern).
    weight: int = 1

    def remember(self, event: str, valence: float):
        self.memory.append((event, valence))

    def satisfaction(self) -> float:
        """Memory-weighted satisfaction: recent events weigh more."""
        if not self.memory:
            return 0.5
        tot, w = 0.0, 0.0
        for i, (_, v) in enumerate(reversed(self.memory)):
            wi = 0.9 ** i
            tot += wi * v
            w += wi
        return tot / w


class CitizenPopulation:
    """All citizens of one economy. Monthly decisions produce demand."""

    def __init__(self, spec, rng: random.Random, per_segment: int = 60,
                 replicate: int = 1):
        """replicate>1: each Citizen record stands for `replicate` real
        citizens (cohort compression). Represented population =
        len(citizens) * replicate -- the path toward city-scale sims."""
        self.rng = rng
        self.replicate = max(1, replicate)
        self._last_spec = spec       # content-tracked for PIVOT detect
        self.citizens = []
        cid = 0
        for si, w in enumerate(spec.segment_weights):
            n = max(4, int(per_segment * w * max(1.0, spec.market_size))
                    // self.replicate)
            for _ in range(n):
                self.citizens.append(Citizen(
                    cid=cid, segment=si,
                    price_sens=rng.betavariate(1.2, 2.2) *
                    spec.price_sensitivity,
                    quality_sens=rng.betavariate(1.5, 1.5),
                    novelty=rng.betavariate(1.0, 1.6),
                    loyalty=rng.betavariate(1.2, 1.4),
                    risk_tol=rng.betavariate(1.4, 1.4),
                    weight=self.replicate,
                ))
                cid += 1

    def step(self, state, segments, competitor_offers: list,
             marketing: float, spec=None) -> dict:
        """One month of citizen micro-decisions.

        state: founder CompanyState; competitor_offers: list of dicts with
        {price, quality, spend}; marketing: founder channel spend;
        spec: current EconomySpec so a PIVOT (which rebuilds it) is
        detected by content, not object identity.

        Returns per-segment {subscribed, churned, new} counts plus an
        inspectable event sample (a few citizens' decisions + reasons).
        """
        s = state
        n_seg = len(segments)
        if spec is not None:
            last = getattr(self, "_last_spec", None)
            if last is None:
                self._last_spec = spec
            elif spec != last:
                self._respec(spec, n_seg)
        counts = [{"subscribed": 0, "churned": 0, "new": 0}
                  for _ in range(n_seg)]
        seg_weight = [0.0] * n_seg
        events = []
        # founder's offer attractiveness components
        f_price = getattr(s, "eff_price", s.price)
        f_qual = s.product_quality * s.team_quality

        for c in self.citizens:
            if c.segment >= n_seg:
                # the market was rebuilt (PIVOT) since this citizen was
                # assigned -- re-sort them into the new segment space
                c.segment = self.rng.randrange(n_seg)
                c.subscribed = False
                c.goal = "evaluate"
            seg = segments[c.segment]
            seg_weight[c.segment] += c.weight
            # -- needs dynamics --
            if c.subscribed:
                c.need = max(0.0, c.need - 0.6)            # being served
                c.aspiration = min(1.0, c.aspiration + 0.03)
            else:
                c.need = min(1.0, c.need + 0.05 + seg.demand_shock * 0.02)
                c.aspiration = max(0.0, c.aspiration - 0.02)

            # -- evaluate the founder's offer --
            price_gap = f_price - 1.0
            attract = (
                -c.price_sens * 2.0 * price_gap
                + c.quality_sens * 1.5 * (f_qual - 0.4)
                + c.novelty * 0.3 * (1 if not c.subscribed else 0)
                + marketing * c.novelty * 0.5)
            drive = c.need * (1 + c.aspiration * c.quality_sens)

            if c.subscribed:
                c.months_sub += 1
                sat = c.satisfaction()
                # churn decision: dissatisfaction vs loyalty, or a better
                # competitor offer for novelty-seekers
                best_comp = max(
                    ((-c.price_sens * 2.0 * (co["price"] - 1.0)
                      + c.quality_sens * 1.5 * (co["quality"] - 0.4))
                     for co in competitor_offers), default=-9.0)
                switch_pressure = best_comp - attract
                churn_p = (max(0.0, 0.5 - sat) * (1 - c.loyalty)
                           + max(0.0, switch_pressure) * c.novelty * 0.5)
                if self.rng.random() < min(
                        1.0, churn_p * seg.churn_base * 12):
                    c.subscribed = False
                    c.goal = "switch" if switch_pressure > 0 else "evaluate"
                    c.remember("churned", -0.5)
                    counts[c.segment]["churned"] += c.weight
                    if len(events) < 8 and self.rng.random() < 0.3:
                        events.append({"cid": c.cid, "seg": c.segment,
                                       "event": "churn",
                                       "reason": ("competitor offer"
                                                  if switch_pressure > 0 else
                                                  "dissatisfied"),
                                       "sat": round(sat, 2)})
                else:
                    valence = (f_qual - 0.5) * c.quality_sens - \
                        c.price_sens * price_gap
                    c.remember("served", valence * 0.2)
                    counts[c.segment]["subscribed"] += c.weight
            else:
                # acquisition: drive * attractiveness vs threshold +
                # competitor pull. Per-citizen propensity must NOT scale
                # with seg.size -- the citizen COUNT already grows with
                # segment weight*market_size, so a size factor here made
                # demand quadratic in market size (big segments hit
                # instant mass adoption). Segment demand heat is the
                # physical coupling.
                buy_p = min(1.0, max(0.0, drive * (0.5 + attract))
                            * getattr(seg, "demand_shock", 1.0) * 0.05)
                if c.goal == "evaluate" and self.rng.random() < buy_p:
                    c.subscribed = True
                    c.months_sub = 0
                    c.goal = "subscribe"
                    c.remember("purchased", 0.3 + attract * 0.1)
                    counts[c.segment]["new"] += c.weight
                    if len(events) < 8 and self.rng.random() < 0.3:
                        events.append({"cid": c.cid, "seg": c.segment,
                                       "event": "acquired",
                                       "reason": ("need" if c.need > 0.7 else
                                                  "novelty" if c.novelty > 0.6
                                                  else "value fit")})
        return {"counts": counts, "events": events,
                "seg_weight": seg_weight,
                "population": len(self.citizens) * self.replicate,
                "represented": len(self.citizens),
                "active": sum(cc["subscribed"] for cc in counts)}

    def _respec(self, spec, n_seg: int):
        """The market itself changed (PIVOT rebuilds segments and
        replaces the spec): every citizen's segment index now points at
        a DIFFERENT market, and spec-correlated traits are stale
        (price_sens was drawn against the old price_sensitivity).
        Re-deal citizens across the new segments by weight and re-draw
        the spec-correlated trait. Memory and subscription state are
        kept -- a pivot does not erase what people remember, it changes
        what they compare it to."""
        self._last_spec = spec
        weights = (list(spec.segment_weights) + [0.0] * n_seg)[:n_seg]
        for c in self.citizens:
            c.segment = (self.rng.choices(range(n_seg), weights=weights)[0]
                         if any(weights) else self.rng.randrange(n_seg))
            c.price_sens = (self.rng.betavariate(1.2, 2.2)
                            * spec.price_sensitivity)
