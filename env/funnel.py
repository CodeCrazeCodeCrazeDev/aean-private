"""Environment C (awi-dec-v6) — marketing nurture funnel.

A third ontology for the AWI detect->decide program: NOT
env/warehouse.py (physical units) and NOT env/economy.py (ledger
cash). Marketing units: leads, signups, demand, cash.

Dynamics per week t:
    1. demand realized (weekly signup capacity of the market)
    2. in-flight leads convert: arrivals land for leads ordered at
       t - pipeline_delay; signups = min(arrivals, demand), excess
       arrivals EXPIRE (leads don't wait for demand)
    3. each signup pays signup_value into cash
    4. agent orders leads (action, units); each costs lead_cost and
       enters the hidden nurture pipeline

Hidden mechanism: the nurture queue. Leads ordered at week t land
as signup-arrivals at week t + pipeline_delay — the queue contents
are NOT in the observable record. Same fingerprint class as
warehouse's (arrived_t = ordered_{t-D}) and economy's
(credited_t = billed_{t-D}) in a third ontology.

The decision channel is different again: reactive spending under a
lag causes a bullwhip — the blind arm keeps buying leads while the
pipeline is full, floods D weeks later, and wastes lead_cost on
arrivals that overshoot demand.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass


@dataclass
class FunnelConfig:
    weeks: int = 26
    start_cash: float = 400.0
    demand_mu: float = 12.0        # weekly signup capacity
    demand_sd: float = 3.0
    lead_cost: float = 2.0         # cash per lead ordered
    signup_value: float = 6.0      # revenue per signup
    pipeline_delay: int = 2        # hidden nurture lag
    delay_jitter: int = 0          # order at t lands at t+D+U{0..j}
    delay_step_week: int | None = None   # nonstationary D
    delay_step_to: int | None = None
    delay_fast: int | None = None        # bulk buys convert fast
    delay_fast_min: float = 20.0
    drop_prob: float = 0.0         # leaky funnel: lead never lands
    demand_threshold: float | None = None   # customers >= K flips
                                            # demand regime (reputation
                                            # cliff; permanent switch)
    demand_mu_hi: float | None = None       # post-threshold capacity
    exposure_threshold: float | None = None  # cumulative LEADS >= K
                                            # flips regime (awareness
                                            # from exposure; crossing
                                            # week is policy-controlled)
    exposure_mu_hi: float | None = None
    exposure_decay: float | None = None      # if set, exposure is a
                                            # DECAYING stock:
                                            # A_t = decay*A + leads
                                            # (ad-stock); the regime
                                            # can REVERT when spend
                                            # stops
    exposure_band: float = 0.0               # hysteresis: regime exits
                                            # when A < K - band
    regime_hi: bool = False                  # init regime state
    demand_step_week: int | None = None     # confound: capacity jumps
    demand_step_mu: float | None = None     #   at a fixed week
    demand_season_amp: float | None = None  # seasonal: mu *=
    demand_season_period: float = 8.0       #   (1 + amp*sin(2pi*
    demand_season_phase: float = 0.0        #   (t+phase)/period))
    seed: int | None = None


class FunnelEnv:
    """Weekly funnel system. Observation = (week, cash, customers,
    signups, leads, demand); the nurture pipeline is hidden."""

    def __init__(self, cfg: FunnelConfig | None = None):
        self.cfg = cfg or FunnelConfig()
        self.rng = random.Random(self.cfg.seed)

    def reset(self):
        cfg = self.cfg
        self.week = 0
        self.cash = float(cfg.start_cash)
        self.customers = 0.0
        self.exposure = 0.0          # cumulative leads (agent-known:
                                     # its own order history)
        self.adstock = 0.0           # decayed awareness stock —
                                     # HIDDEN (decay rate unknown)
        self.regime_hi = bool(cfg.regime_hi)
        self.pipeline = []           # [(arrive_week, leads)] hidden
        self.signups = self.leads = self.demand = 0.0
        self.trajectory = []
        return self.obs()

    def obs(self):
        return {"week": self.week, "cash": self.cash,
                "customers": self.customers, "signups": self.signups,
                "leads": self.leads, "demand": self.demand,
                "exposure": self.exposure}

    def step(self, lead_units: float):
        cfg = self.cfg
        # 1. demand realized; regime is set by the hidden reputation
        #    threshold on installed base, or by the calendar step,
        #    or modulated by a seasonal sinusoid
        mu = cfg.demand_mu
        if cfg.demand_season_amp is not None:
            mu = mu * (1.0 + cfg.demand_season_amp
                       * math.sin(2.0 * math.pi
                                  * (self.week + cfg.demand_season_phase)
                                  / cfg.demand_season_period))
        if (cfg.demand_threshold is not None
                and cfg.demand_mu_hi is not None
                and self.customers >= cfg.demand_threshold):
            mu = cfg.demand_mu_hi
        if (cfg.exposure_threshold is not None
                and cfg.exposure_mu_hi is not None):
            if cfg.exposure_decay is not None:
                stock = self.adstock   # hidden decayed stock
            else:
                stock = self.exposure
            if cfg.exposure_band:
                # hysteresis: enter at K, exit below K - band
                if stock >= cfg.exposure_threshold:
                    self.regime_hi = True
                elif stock < (cfg.exposure_threshold
                              - cfg.exposure_band):
                    self.regime_hi = False
                if self.regime_hi:
                    mu = cfg.exposure_mu_hi
            elif stock >= cfg.exposure_threshold:
                mu = cfg.exposure_mu_hi
        if (cfg.demand_step_week is not None
                and cfg.demand_step_mu is not None
                and self.week >= cfg.demand_step_week):
            mu = cfg.demand_step_mu
        self.demand = max(0.0, self.rng.gauss(mu, cfg.demand_sd))
        # 2. nurture pipeline lands; excess arrivals expire
        arrivals = sum(u for w, u in self.pipeline if w <= self.week)
        self.pipeline = [(w, u) for w, u in self.pipeline
                         if w > self.week]
        self.signups = float(min(arrivals, self.demand))
        self.customers += self.signups
        self.cash += self.signups * cfg.signup_value
        # 3. agent's lead order enters the hidden pipeline at t+D+jit
        self.leads = float(max(0.0, lead_units))
        self.exposure += self.leads
        if cfg.exposure_decay is not None:
            self.adstock = (cfg.exposure_decay * self.adstock
                            + self.leads)
        spend = self.leads * cfg.lead_cost
        self.cash -= spend
        jitter = (self.rng.randint(0, cfg.delay_jitter)
                  if cfg.delay_jitter else 0)
        delay = (cfg.delay_step_to
                 if (cfg.delay_step_week is not None
                     and self.week >= cfg.delay_step_week)
                 else cfg.pipeline_delay)
        if (cfg.delay_fast is not None
                and self.leads >= cfg.delay_fast_min):
            delay = cfg.delay_fast
        if not (cfg.drop_prob
                and self.rng.random() < cfg.drop_prob):
            self.pipeline.append((self.week + delay + jitter,
                                  self.leads))
        reward = self.signups * cfg.signup_value - spend
        rec = dict(self.obs(), reward=reward, arrivals=arrivals)
        self.trajectory.append(rec)
        self.week += 1
        done = self.week >= cfg.weeks or self.cash <= 0
        return self.obs(), reward, done, rec
