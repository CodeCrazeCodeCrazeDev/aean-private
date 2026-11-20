"""Launch-or-abandon environment for the AECS A/B/C experiment, v2.

The service-business env (env/service_business.py) showed the VoI edge
does not replicate when information is cheap and reversible. This env is
designed for the opposite regime -- the one the spec's section 3 example
describes ("customer interviews, a landing-page experiment, a paid pilot,
a limited prototype and abandonment"):

  * PRE-LAUNCH phase: there is no product, so there are NO free monthly
    demand observations. The only information channel is PROBE, which is
    deliberately expensive (probe_cost >> service investigate_cost).
  * LAUNCH is the pivotal, semi-irreversible commitment: it burns
    launch_setup (sunk even if the venture later shuts down) and starts
    delivery obligations. A bad launch in a low-demand world is insolvent.
  * WAIT has a real opportunity cost: the launch window closes at
    launch_deadline; after that the opportunity expires (auto-abandon).
  * ABANDON exits pre-launch at roughly cash value -- the safe floor.

Post-launch monthly dynamics (leads -> conversion -> churn -> receipts
with payment delay -> delivery costs) mirror ServiceEnv so results stay
comparable. Hidden world params are the same ServiceWorld draws.

Belief: scalar log-demand (mean, var) with the same honest population
prior as ServiceEnv -- the agent does not start knowing true demand.
"""

import math
import random
from dataclasses import dataclass

from env.service_business import ServiceWorld, sample_world  # noqa: F401

WAIT, PROBE, LAUNCH, ACQUIRE, RETAIN, ABANDON, SHUTDOWN = range(7)
ACTIONS = ["WAIT", "PROBE", "LAUNCH", "ACQUIRE", "RETAIN",
           "ABANDON", "SHUTDOWN"]
PRE_ACTIONS = (WAIT, PROBE, LAUNCH, ABANDON)
OPS_ACTIONS = (WAIT, PROBE, ACQUIRE, RETAIN, SHUTDOWN)


@dataclass
class LaunchConfig:
    months: int = 18
    start_cash: float = 10000.0
    # pre-launch economics -- information is expensive, launch is pivotal
    probe_cost: float = 400.0
    probe_sharpness: float = 4.0
    launch_min_pull: float = 1.2    # greedy launch threshold on exp(bmean)
    launch_setup: float = 4000.0    # sunk on LAUNCH, never refunded
    launch_deadline: int = 6        # launch window closes after this t
    lock_in_months: int = 8         # SHUTDOWN illegal for N ops months --
                                    # the "two-year supplier contract":
                                    # irreversibility is what makes
                                    # information valuable
    wait_cost: float = 50.0         # keeping options warm each month
    # post-launch ops economics
    fee: float = 200.0
    fixed_cost: float = 800.0
    per_sub_cost: float = 120.0
    max_marketing: float = 800.0    # capped: marketing cannot bail out
                                    # a bad launch (mean eff ~ break-even)
    retain_cost: float = 300.0
    retain_churn_relief: float = 0.5
    payment_delay: int = 1
    lead_noise: float = 0.35
    organic_learning: bool = True


def sample_launch_world(rng: random.Random) -> ServiceWorld:
    """World draw for the launch env. pull = demand_rate*conv is the
    latent organic-subscriber rate; cac_eff is LOW so paid acquisition
    is roughly break-even-to-negative and cannot manufacture demand --
    only organic pull can carry the fixed costs. That makes the launch
    decision genuinely pivotal: low-pull worlds bleed through the
    lock-in window, high-pull worlds compound."""
    return ServiceWorld(
        demand_rate=rng.uniform(3.0, 30.0),
        conv=rng.uniform(0.03, 0.30),
        cac_eff=rng.uniform(0.001, 0.004),
        churn=rng.uniform(0.02, 0.12))


@dataclass
class LaunchState:
    t: int = 0
    cash: float = 0.0
    subscribers: int = 0
    pending_receipts: list = None    # type: ignore[assignment]
    phase: str = "pre"               # "pre" | "ops" | "dead"
    launched: bool = False
    probe_count: int = 0
    ops_months: int = 0             # months since LAUNCH (for lock-in)
    alive: bool = True
    insolvency_events: int = 0

    def __post_init__(self):
        if self.pending_receipts is None:
            self.pending_receipts = []


class LaunchEnv:
    """One episode: probe -> launch-or-abandon -> operate."""

    def __init__(self, world: ServiceWorld, cfg: LaunchConfig,
                 rng: random.Random):
        self.world = world
        self.cfg = cfg
        self.rng = rng
        self.state = LaunchState(cash=cfg.start_cash)
        # latent "market pull": expected organic subscribers per month =
        # demand_rate * conv. This is what PROBE measures and what the
        # launch decision hinges on.
        self.pull = world.demand_rate * world.conv
        self.belief_mean = math.log(1.5)
        self.belief_var = 0.8
        self.obs_leads = 0
        self.obs_conv = 0.0
        self.true_leads_seen = 0
        self.demand_months = 0
        self.signals = []

    # ---------- helpers ----------
    def _legal(self, action: int) -> bool:
        s = self.state
        if s.phase == "pre":
            return action in PRE_ACTIONS
        if action == SHUTDOWN and s.ops_months < self.cfg.lock_in_months:
            return False  # locked in: cannot exit early
        return action in OPS_ACTIONS

    def _poisson(self, lam: float) -> int:
        l = math.exp(-lam)
        k, p = 0, 1.0
        while p > l:
            k += 1
            p *= self.rng.random()
        return k - 1

    def _probe_update(self, cost_attr: str = "probe_cost") -> None:
        """Pay for a probe and apply the belief update (shared by the
        real env; rollouts mirror it in eval/aecs_launch_bench.py)."""
        c = self.cfg
        self.state.cash -= getattr(c, cost_attr)
        self.state.probe_count += 1
        true_log = math.log(max(self.pull, 1e-3))
        noise = self.rng.gauss(0, c.lead_noise)
        self.signals.append(true_log + noise)
        prec = 1.0 / self.belief_var
        sprec = c.probe_sharpness
        self.belief_mean = ((self.belief_mean * prec
                             + (true_log + noise) * sprec)
                            / (prec + sprec))
        self.belief_var = 1.0 / (prec + sprec)

    def _ops_month(self, action: int, param: float, rec: dict) -> dict:
        """One post-launch month -- same accounting as ServiceEnv."""
        s, w, c = self.state, self.world, self.cfg
        s.ops_months += 1
        s.marketing_spend = 0.0  # type: ignore[attr-defined]
        rec["cash_out"] = rec.get("cash_out", 0.0)
        rec["cash_in"] = rec.get("cash_in", 0.0)

        if action == PROBE:
            self._probe_update()
            rec["cash_out"] += c.probe_cost
            month_cost = c.fixed_cost + s.subscribers * c.per_sub_cost
            rec["cash_out"] += month_cost
            s.cash -= month_cost
            s.cash = self._settle(s, rec)
            return self._close_month(rec)

        if action == ACQUIRE:
            spend = min(max(param, 0.0), 1.0) * c.max_marketing
            s.cash -= spend
            rec["cash_out"] += spend
            s.marketing_spend = spend  # type: ignore[attr-defined]

        churn = w.churn * (1 - c.retain_churn_relief
                           if action == RETAIN else 1.0)
        if action == RETAIN:
            s.cash -= c.retain_cost
            rec["cash_out"] += c.retain_cost

        if action == SHUTDOWN:
            s.phase = "dead"
            s.alive = False
            rec["shutdown"] = True
            return self._close_month(rec)

        lam = math.exp(self.belief_mean) * math.exp(self.belief_var / 2)
        organic = self._poisson(lam)
        rec["leads"] = organic
        self.true_leads_seen += organic
        self.demand_months += 1
        if c.organic_learning:
            obs_log = math.log(max(organic, 0.5))
            self.belief_mean += 0.15 * (obs_log - self.belief_mean)
            self.belief_var = max(0.05, self.belief_var * 0.98)
        new_subs = organic
        if s.marketing_spend > 0:  # type: ignore[attr-defined]
            eff = w.cac_eff * math.exp(self.rng.gauss(0, 0.4))
            extra = int(s.marketing_spend * eff
                        * self.rng.uniform(0.5, 1.5))
            new_subs += max(0, extra)
        rec["new_subs"] = new_subs
        churn_n = (int(s.subscribers * churn)
                   if s.subscribers * churn >= 1
                   else (1 if self.rng.random() < s.subscribers * churn
                         else 0))
        s.subscribers = max(0, s.subscribers - churn_n) + new_subs

        revenue = s.subscribers * c.fee
        s.pending_receipts.append((s.t + c.payment_delay, revenue))
        month_cost = c.fixed_cost + s.subscribers * c.per_sub_cost
        rec["cash_out"] += month_cost
        s.cash -= month_cost
        s.cash = self._settle(s, rec)
        return self._close_month(rec)

    def _settle(self, s: LaunchState, rec: dict) -> float:
        due = [p for p in s.pending_receipts if p[0] <= s.t]
        s.pending_receipts = [p for p in s.pending_receipts if p[0] > s.t]
        amt = sum(a for _, a in due)
        rec["cash_in"] += amt
        return s.cash + amt

    def _close_month(self, rec: dict) -> dict:
        s = self.state
        if s.cash < 0:
            s.insolvency_events += 1
            s.cash = 0.0
        if s.t >= self.cfg.months:
            s.alive = False
            s.phase = "dead"
        rec["cash"] = s.cash
        rec["subscribers"] = s.subscribers
        rec["phase"] = s.phase
        rec["belief_mean"] = self.belief_mean
        rec["belief_var"] = self.belief_var
        return rec

    # ---------- main step ----------
    def step(self, action: int, param: float = 0.0) -> dict:
        s, c = self.state, self.cfg
        rec = {"t": s.t, "action": ACTIONS[action], "phase": s.phase,
               "cash_in": 0.0, "cash_out": 0.0, "leads": 0,
               "new_subs": 0}
        if not s.alive:
            return rec
        # launch window expiry: opportunity cost of WAIT
        if s.phase == "pre" and s.t >= c.launch_deadline:
            s.phase = "dead"
            s.alive = False
            rec["expired"] = True
            return self._close_month(rec)
        s.t += 1
        if not self._legal(action):
            rec["illegal"] = True
            return self._close_month(rec)  # month passes, nothing happens

        if s.phase == "pre":
            if action == WAIT:
                s.cash -= c.wait_cost
                rec["cash_out"] += c.wait_cost
            elif action == PROBE:
                self._probe_update()
                rec["cash_out"] += c.probe_cost
            elif action == LAUNCH:
                s.cash -= c.launch_setup
                rec["cash_out"] += c.launch_setup
                s.phase = "ops"
                s.launched = True
                rec["launched"] = True
            elif action == ABANDON:
                s.phase = "dead"
                s.alive = False
                rec["abandoned"] = True
                return self._close_month(rec)
            # pre-launch month also carries a small keep-alive cost? no:
            # wait_cost only on WAIT keeps PROBE/LAUNCH decisions clean.
            s.cash = self._settle(s, rec)
            return self._close_month(rec)

        # ops phase
        return self._ops_month(action, param, rec)

    def obs(self) -> dict:
        return {"t": self.state.t, "cash": self.state.cash,
                "subscribers": self.state.subscribers,
                "phase": self.state.phase,
                "belief_mean": self.belief_mean,
                "belief_var": self.belief_var,
                "probes": self.state.probe_count,
                "alive": self.state.alive}
