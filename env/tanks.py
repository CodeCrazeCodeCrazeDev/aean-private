"""Environment B (mandate §13) — coupled two-tank liquid system.

A non-economic dynamical system with its own ontology: tank levels,
flows, valve actuation, metered sensors, conservation laws, safety
constraints (overflow breach / dry-out unmet demand). Shares NO field
names, action semantics, or mechanism code with env/economy.py.

Hidden mechanisms (TanksConfig flags, never in the obs schema):
    pipe_delay_steps  d>0: tank1->tank2 flow arrives d steps late
                      (transport lag — same grammar class as settle_delay,
                      different substrate and conservation identity)
    leak_coeff        lam>0: tank2 loses lam*L2 per step, UNMETERED
                      (proportional sink — a fingerprint class with no
                      analogue in the economy env: parameter, not lag)

Observables (8 continuous fields, NOT token-binned — different ontology):
    0 L1/cap1          tank1 level (gauge, exact)
    1 L2/cap2          tank2 level (gauge, exact)
    2 demand_last      consumer outflow last transition (metered)
    3 inflow_last      inlet flow last transition (metered)
    4 spill_last       tank1 overflow last transition (metered)
    5 valve            currently held valve fraction u in [0,1]
    6 sin(2 pi t/T)    seasonal driver
    7 cos(2 pi t/T)

Internal quantities NOT observable: q12 (inter-tank flow), the pipe
queue, leak flow, unmet demand. q12 is *identifiable* post-hoc from the
tank1 balance (L1_t + inflow_t - spill_t - L1_{t+1}) — the same style of
chained accounting identity the AWI constructor exploits in Env A.

Actions: 0 = SET_VALVE (params[0] = target fraction), 1 = HOLD.
Reward: -|L2 - target| - 2*unmet - spill - 5*overflow; overflow>0 is a
breach (episode terminates, death analog). Dry-out is penalized, not
fatal — tanks can refill.
"""
import copy
import math
import random
from dataclasses import dataclass

import numpy as np

N_OBS = 8
SET_VALVE, HOLD = 0, 1
SEASON_PERIOD = 24


@dataclass
class TanksConfig:
    horizon_steps: int = 40
    seed: int | None = None
    cap1: float = 2.0
    cap2: float = 2.0
    supply_max: float = 1.0       # nameplate inlet capacity (known spec)
    k12: float = 0.5              # gravity-link coefficient (hidden param)
    demand_base: float = 0.30
    season_amp: float = 0.30      # demand seasonal amplitude (fraction)
    demand_noise: float = 0.05    # iid multiplicative noise sigma
    start_l1: float = 1.0
    start_l2: float = 1.0
    target: float = 1.0           # L2 setpoint
    breach_penalty: float = 5.0
    pipe_delay_steps: int = 0     # HIDDEN: transport lag tank1->tank2
    leak_coeff: float = 0.0       # HIDDEN: unmetered proportional sink


@dataclass
class TanksState:
    l1: float = 1.0
    l2: float = 1.0
    valve: float = 0.4
    t: int = 0
    # meters (last transition flows, all observable)
    inflow_last: float = 0.0
    spill_last: float = 0.0
    demand_last: float = 0.0


class TanksEnv:
    def __init__(self, cfg: TanksConfig | None = None):
        self.cfg = cfg or TanksConfig()
        self.rng = random.Random(self.cfg.seed)

    def reset(self) -> TanksState:
        c = self.cfg
        self.state = TanksState(l1=c.start_l1, l2=c.start_l2)
        self._pipe = [0.0] * c.pipe_delay_steps   # hidden arrival queue
        self.trace = []
        self.unmet_last = 0.0
        self.overflow_last = 0.0
        return self.state

    def obs(self) -> np.ndarray:
        c, s = self.cfg, self.state
        return np.array([
            s.l1 / c.cap1, s.l2 / c.cap2,
            s.demand_last / c.supply_max,
            s.inflow_last / c.supply_max,
            s.spill_last / c.supply_max,
            s.valve,
            math.sin(2 * math.pi * s.t / SEASON_PERIOD),
            math.cos(2 * math.pi * s.t / SEASON_PERIOD),
        ], dtype=float)

    def step(self, action: int, params: list) -> tuple:
        c, s = self.cfg, self.state
        p = (list(params) + [0.0] * 4)[:4]
        info = {"breach": False, "unmet": 0.0}
        u = min(1.0, max(0.0, p[0])) if action == SET_VALVE else s.valve
        s.valve = u

        inflow = u * c.supply_max
        q12 = c.k12 * math.sqrt(max(s.l1, 0.0))
        spill = max(0.0, s.l1 + inflow - q12 - c.cap1)
        l1_next = min(c.cap1, max(0.0, s.l1 + inflow - q12 - spill))

        # pipe transport (hidden delay d): arrival = q12 from t-d steps ago
        if c.pipe_delay_steps > 0:
            arrival = self._pipe.pop(0)
            self._pipe.append(q12)
        else:
            arrival = q12

        demand = (c.demand_base
                  * (1 + c.season_amp
                     * math.sin(2 * math.pi * s.t / SEASON_PERIOD))
                  * (1 + self.rng.gauss(0, c.demand_noise)))
        demand = max(0.0, demand)
        leak = c.leak_coeff * s.l2                    # hidden unmetered sink

        avail = s.l2 + arrival
        needed = demand + leak
        unmet = max(0.0, needed - avail)
        overflow = max(0.0, avail - needed - c.cap2)
        l2_next = min(c.cap2, max(0.0, avail - needed))

        s.l1, s.l2 = l1_next, l2_next
        s.inflow_last, s.spill_last, s.demand_last = inflow, spill, demand
        s.t += 1
        self.unmet_last, self.overflow_last = unmet, overflow
        info["unmet"] = unmet

        reward = (-abs(s.l2 - c.target) - 2.0 * unmet - spill
                  - c.breach_penalty * (1.0 if overflow > 0 else 0.0))
        done = overflow > 0 or s.t >= c.horizon_steps
        if overflow > 0:
            info["breach"] = True
            info["death"] = "burst"
        rec = {"t": s.t, "action": action, "params": p, "reward": reward,
               "l1": s.l1, "l2": s.l2, "q12": q12, "arrival": arrival,
               "demand": demand, "leak": leak, "unmet": unmet,
               "overflow": overflow,
               "hidden": {"pipe_delay": c.pipe_delay_steps,
                          "leak_coeff": c.leak_coeff,
                          "pipe_queue": copy.deepcopy(self._pipe),
                          "k12": c.k12}}
        self.trace.append(rec)
        return s, reward, done, info

    def snapshot(self) -> dict:
        return {"state": copy.deepcopy(self.state),
                "pipe": copy.deepcopy(self._pipe),
                "unmet": self.unmet_last, "overflow": self.overflow_last,
                "rng": self.rng.getstate(),
                "trace_len": len(self.trace)}

    def restore(self, snap: dict):
        self.state = copy.deepcopy(snap["state"])
        self._pipe = copy.deepcopy(snap["pipe"])
        self.unmet_last = snap["unmet"]
        self.overflow_last = snap["overflow"]
        self.rng.setstate(snap["rng"])
        self.trace = self.trace[:snap["trace_len"]]
