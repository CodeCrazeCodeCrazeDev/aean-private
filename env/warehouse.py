"""Environment B (awi-mech-v6) — warehouse inventory dynamical system.

A second ontology for the AWI detect->validate->compose lifecycle:
NOT env/economy.py. Physical units, weekly periods, no cash.

Dynamics per week t:
    1. inbound pipeline lands units ordered at t - pipeline_delay
    2. demand realized (visible order book); sales = min(on_hand, demand)
    3. agent places an order (action); enters the hidden pipeline

Hidden mechanism: the in-transit queue. An order placed at week t
arrives at week t + pipeline_delay — the queue contents are NOT in
the observable record. Fingerprint is a conservation identity on the
FLOW pair (ordered, arrived):

    arrived_t = ordered_{t-D}
    on_hand_{t+1} = on_hand_t + arrived_{t+1} - sales_{t+1}

— the same fingerprint CLASS as economy.py's settle_delay (a delayed
pipeline) in a completely different ontology. The cross-domain claim
under test: the scan+compose methodology, not the economy fields.
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass
class WarehouseConfig:
    weeks: int = 26
    start_stock: int = 60
    demand_mu: float = 14.0        # units per week
    demand_sd: float = 4.0
    pipeline_delay: int = 1        # hidden mechanism: order -> +D arrival
    delay_jitter: int = 0          # order at t lands at t+D+U{0..j}
    delay_step_week: int | None = None   # nonstationary D: bookings at
    delay_step_to: int | None = None     # week >= delay_step_week use
                                         # delay_step_to (in-flight
                                         # orders keep booked week)
    delay_fast: int | None = None        # conditional D: orders >=
    delay_fast_min: float = 18.0         # delay_fast_min units book the
                                         # fast lane instead
    delay_lane_options: tuple | None = None  # latent lane: each reset
                                           # draws one delay from the
                                           # tuple (hidden covariate)
    delay_ramp_weeks: int | None = None  # linear ramp: bookings at week
                                         # m >= delay_step_week get
                                         # D0 + (m-S)//ramp capped at
                                         # delay_step_to
    drop_prob: float = 0.0           # broken conservation: each booked
                                     # order never lands w.p. drop_prob
    demand_season_period: float | None = None  # periodic demand:
    demand_season_amp: float = 0.0             #   mu_t = mu *
    demand_season_phase: float = 0.0           #   (1+amp*sin(2pi(t+phi)/P))
    demand_threshold: float | None = None  # demand regime: mu -> hi
    demand_mu_hi: float | None = None      # when cumulative SALES
                                         # reach the threshold
    order_threshold: float | None = None   # exposure-axis variant:
                                         # regime on cum ORDERED
    demand_step_week: int | None = None    # calendar-axis confound:
    demand_step_mu: float | None = None    #   mu -> step_mu at week
    unit_price: float = 1.0
    hold_cost: float = 0.02        # per unit on_hand per week
    lost_cost: float = 0.5         # per unit of unfulfilled demand
    order_cost: float = 0.05       # per unit ordered
    seed: int | None = None


class WarehouseEnv:
    """Discrete weekly inventory system. Observation = (on_hand,
    sales, demand, ordered, arrived); the pipeline queue is hidden."""

    def __init__(self, cfg: WarehouseConfig | None = None):
        self.cfg = cfg or WarehouseConfig()
        self.rng = random.Random(self.cfg.seed)

    def reset(self, demand_mu: float | None = None):
        cfg = self.cfg
        self.week = 0
        self.on_hand = float(cfg.start_stock)
        self.demand_mu = (demand_mu if demand_mu is not None
                          else self.rng.uniform(8.0, 22.0))
        self.pipeline = []           # [(arrive_week, units)] hidden
        self.sales = self.demand = self.ordered = self.arrived = 0.0
        self.cum_sales = 0.0
        self.cum_ordered = 0.0
        self.regime_hi = False
        self.trajectory = []
        self._lane_delay = (self.rng.choice(cfg.delay_lane_options)
                            if cfg.delay_lane_options else None)
        return self.obs()

    def obs(self):
        return {"week": self.week, "on_hand": self.on_hand,
                "sales": self.sales, "demand": self.demand,
                "ordered": self.ordered, "arrived": self.arrived,
                "cum_sales": self.cum_sales,
                "cum_ordered": self.cum_ordered}

    def step(self, order_units: float):
        cfg = self.cfg
        # 1. arrivals (hidden queue lands)
        arrived = sum(u for w, u in self.pipeline if w <= self.week)
        self.pipeline = [(w, u) for w, u in self.pipeline
                         if w > self.week]
        self.on_hand += arrived
        self.arrived = float(arrived)
        # 2. demand + sales. demand_mu mods (season, regime) apply
        #    to THIS week's draw; the sales-threshold regime flips
        #    the week AFTER cumulative sales reach it — same
        #    pre-action semantics as funnel's threshold.
        mu = self.demand_mu
        if cfg.demand_season_period:
            import math as _m
            mu *= (1.0 + cfg.demand_season_amp
                   * _m.sin(2.0 * _m.pi
                            * (self.week + cfg.demand_season_phase)
                            / cfg.demand_season_period))
        if cfg.demand_threshold is not None \
                and self.cum_sales >= cfg.demand_threshold:
            self.regime_hi = True
        if cfg.order_threshold is not None \
                and self.cum_ordered >= cfg.order_threshold:
            self.regime_hi = True
        if self.regime_hi and cfg.demand_mu_hi is not None:
            mu = cfg.demand_mu_hi
        if (cfg.demand_step_week is not None
                and self.week >= cfg.demand_step_week
                and cfg.demand_step_mu is not None):
            mu = cfg.demand_step_mu
        self.demand = max(0.0, self.rng.gauss(mu, cfg.demand_sd))
        self.sales = min(self.on_hand, self.demand)
        lost = self.demand - self.sales
        self.on_hand -= self.sales
        self.cum_sales += self.sales
        # 3. agent's order enters the hidden pipeline at t + D + jitter
        #    (jitter >= 0: deliveries are never early — causal; draw
        #    skipped at jitter=0 so deterministic cells reproduce the
        #    pre-jitter RNG stream)
        self.ordered = float(max(0.0, order_units))
        self.cum_ordered += self.ordered
        jitter = (self.rng.randint(0, cfg.delay_jitter)
                  if cfg.delay_jitter else 0)
        delay = (self._lane_delay if self._lane_delay is not None
                 else cfg.delay_step_to
                 if (cfg.delay_step_week is not None
                     and self.week >= cfg.delay_step_week)
                 else cfg.pipeline_delay)
        if cfg.delay_ramp_weeks and cfg.delay_step_week is not None:
            ramp = cfg.delay_ramp_weeks
            delay = int(min(cfg.delay_step_to or cfg.pipeline_delay,
                            cfg.pipeline_delay
                            + max(0, self.week - cfg.delay_step_week)
                            // ramp))
        if (cfg.delay_fast is not None
                and self.ordered >= cfg.delay_fast_min):
            delay = cfg.delay_fast
        if not (cfg.drop_prob
                and self.rng.random() < cfg.drop_prob):
            self.pipeline.append((self.week + delay + jitter,
                                  self.ordered))
        reward = (cfg.unit_price * self.sales - cfg.hold_cost
                  * self.on_hand - cfg.lost_cost * lost
                  - cfg.order_cost * self.ordered)
        rec = dict(self.obs(), reward=reward, lost=lost)
        self.trajectory.append(rec)
        self.week += 1
        done = self.week >= cfg.weeks
        return self.obs(), reward, done, rec


def collect_warehouse_records(n_episodes: int, seed: int = 0,
                              cfg: WarehouseConfig | None = None,
                              policy_fn=None,
                              explore_frac: float = 0.5) -> list:
    """Per-week records: (obs fields, order action, next on_hand).
    policy_fn(env) -> order units; explore fraction orders U(0,30)."""
    rng = random.Random(seed)
    env = WarehouseEnv(cfg or WarehouseConfig())
    if env.cfg.seed is None:
        # cfg.seed=None -> random.Random(None) reseeds per process,
        # making jitter/demand draws irreproducible. Seed the env
        # stream from the collection seed so every recorded cell is
        # bit-reproducible; an explicit cfg.seed still wins.
        env.rng.seed(seed)
    records = []
    for ep in range(n_episodes):
        env.reset()
        ord_seq, arr_seq, ep_recs = [], [], []
        for t in range(env.cfg.weeks):
            o = env.obs()
            if rng.random() < explore_frac:
                order = rng.random() * 30.0
            else:
                order = (policy_fn(env) if policy_fn else 0.0)
            _, r, done, srec = env.step(order)
            ord_seq.append(order)
            arr_seq.append(srec["arrived"])
            ep_recs.append({
                "week": t, "on_hand": o["on_hand"],
                "sales": srec["sales"], "demand": srec["demand"],
                "ordered": srec["ordered"], "arrived": srec["arrived"],
                "cum_sales": srec["cum_sales"],
                "cum_ordered": srec["cum_ordered"],
                "lane_delay": env._lane_delay,
                "next_on_hand": env.on_hand,
                "ord_seq": list(ord_seq), "arr_seq": list(arr_seq),
                "done": done,
            })
            if done:
                break
        # next_arrived = arrival during the FOLLOWING week (the field
        # a 1-step transition model cannot observe at decision time)
        for i, rc in enumerate(ep_recs):
            rc["next_arrived"] = (ep_recs[i + 1]["arrived"]
                                  if i + 1 < len(ep_recs) else None)
            records.append(rc)
    return records


def order_probe_policy(rng: random.Random, every: int = 3):
    """Order-probe: a variable-size order every `every` weeks —
    the pipeline mechanism is only identifiable under order
    variation (coverage, not cleverness)."""
    def pick(env):
        if env.week % every == 1:
            return 5.0 + rng.random() * 25.0
        return 0.0
    return pick
