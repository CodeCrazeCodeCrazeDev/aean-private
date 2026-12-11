"""Fixed-fee service business environment for the AECS A/B/C experiment.

Spec section 6: "a finite starting budget, uncertain demand, customer
acquisition costs, payment delays, delivery obligations and the option to
investigate before spending." This is a deliberately small,
deterministic-accounting / stochastic-demand world -- the controlled
environment in which we test whether active experimentation (Candidate C)
beats world-model MPC without it (Candidate B) and a statistical
controller (Baseline A).

Hidden per-world parameters (drawn from seed, never observed directly):
  demand_rate  : baseline qualified-lead rate per month
  conv         : lead->subscriber conversion probability
  cac_eff      : subscribers per unit of marketing spend (uncertain)
  churn        : monthly subscriber churn probability

Observable state: cash, subscribers, pending receipts (payment delay),
marketing spend this month. Actions are monthly.
"""

import math
import random
from dataclasses import dataclass, field

WAIT, INVESTIGATE, ACQUIRE, RETAIN, SHUTDOWN = 0, 1, 2, 3, 4
ACTIONS = ["WAIT", "INVESTIGATE", "ACQUIRE", "RETAIN", "SHUTDOWN"]


@dataclass
class ServiceConfig:
    months: int = 24
    start_cash: float = 10000.0
    fee: float = 200.0            # fixed monthly fee per subscriber
    fixed_cost: float = 800.0     # base delivery obligations
    per_sub_cost: float = 120.0   # marginal delivery cost per subscriber
    investigate_cost: float = 50.0
    investigate_sharpness: float = 4.0   # pseudo-observations gained
    max_marketing: float = 1500.0
    retain_cost: float = 300.0
    retain_churn_relief: float = 0.5     # fraction of churn removed
    payment_delay: int = 1               # receipts land next month
    lead_noise: float = 0.35             # demand observation noise
    organic_learning: bool = True        # leads update belief for free


@dataclass
class ServiceWorld:
    """Hidden truth for one paired world."""
    demand_rate: float
    conv: float
    cac_eff: float
    churn: float


def sample_world(rng: random.Random) -> ServiceWorld:
    return ServiceWorld(
        demand_rate=rng.uniform(4.0, 30.0),
        conv=rng.uniform(0.05, 0.30),
        cac_eff=rng.uniform(0.002, 0.02),   # subs per $1 marketing
        churn=rng.uniform(0.02, 0.12))


@dataclass
class ServiceState:
    t: int = 0
    cash: float = 0.0
    subscribers: int = 0
    pending_receipts: list = field(default_factory=list)  # (land_t, amount)
    marketing_spend: float = 0.0
    investigate_count: int = 0
    alive: bool = True
    insolvency_events: int = 0


class ServiceEnv:
    """One episode of the fixed-fee service business."""

    def __init__(self, world: ServiceWorld, cfg: ServiceConfig,
                 rng: random.Random):
        self.world = world
        self.cfg = cfg
        self.rng = rng
        self.state = ServiceState(cash=cfg.start_cash)
        # demand belief: fixed population prior -- the agent does NOT
        # start knowing the true rate; uncertainty is real
        self.belief_mean = math.log(12.0)
        self.belief_var = 0.8
        self.obs_leads = 0
        self.obs_conv = 0.0
        self.true_leads_seen = 0
        self.demand_months = 0      # months where demand was actually sampled
        self.signals = []          # INVESTIGATE observations

    # ---------- dynamics ----------
    def _leads(self) -> int:
        lam = math.exp(self.belief_mean) * math.exp(self.belief_var / 2)
        # poisson via knuth for small lambda
        l = math.exp(-lam)
        k, p = 0, 1.0
        while p > l:
            k += 1
            p *= self.rng.random()
        return k - 1

    def step(self, action: int, param: float = 0.0) -> dict:
        """Advance one month. Returns transition record for logging."""
        s, w, c = self.state, self.world, self.cfg
        rec = {"t": s.t, "action": ACTIONS[action], "cash_in": 0.0,
               "cash_out": 0.0, "leads": 0, "new_subs": 0}
        if not s.alive:
            return rec
        s.t += 1
        s.marketing_spend = 0.0

        # INVESTIGATE: cheap probe -> noisy demand signal, shrinks belief var
        if action == INVESTIGATE:
            s.cash -= c.investigate_cost
            rec["cash_out"] += c.investigate_cost
            s.investigate_count += 1
            true_log = math.log(max(w.demand_rate, 1e-3))
            noise = self.rng.gauss(0, c.lead_noise)
            self.signals.append(true_log + noise)
            # Bayesian-ish update: precision-weighted mean shift toward
            # signal, variance reduction scaled by sharpness
            prec = 1.0 / self.belief_var
            sig_prec = c.investigate_sharpness
            self.belief_mean = ((self.belief_mean * prec
                                 + (true_log + noise) * sig_prec)
                                / (prec + sig_prec))
            self.belief_var = 1.0 / (prec + sig_prec)
            month_cost = c.fixed_cost + s.subscribers * c.per_sub_cost
            rec["cash_out"] += month_cost
            s.cash -= month_cost
            s.cash = self._settle(s, rec)
            return self._close_month(rec)

        # ACQUIRE: spend param*max_marketing; uncertain conversion
        if action == ACQUIRE:
            spend = min(max(param, 0.0), 1.0) * c.max_marketing
            s.cash -= spend
            s.marketing_spend = spend
            rec["cash_out"] += spend

        # RETAIN: cut churn for the month
        churn = w.churn * (1 - c.retain_churn_relief
                           if action == RETAIN else 1.0)
        if action == RETAIN:
            s.cash -= c.retain_cost
            rec["cash_out"] += c.retain_cost

        # SHUTDOWN: terminal, liquidate pending at discount
        if action == SHUTDOWN:
            s.alive = False
            rec["shutdown"] = True
            return self._close_month(rec)

        # demand -> leads -> conversions -> new subs
        leads = self._leads()
        rec["leads"] = leads
        self.true_leads_seen += leads
        self.demand_months += 1
        # organic learning: weak update toward observed lead count so the
        # forecaster improves even without INVESTIGATE probes
        if self.cfg.organic_learning:
            obs_log = math.log(max(leads, 0.5))
            self.belief_mean += 0.15 * (obs_log - self.belief_mean)
            self.belief_var = max(0.05, self.belief_var * 0.98)
        conv_rate = min(max(w.conv * (1 + self.rng.gauss(0, 0.15)), 0.01), 0.6)
        new_subs = sum(1 for _ in range(leads)
                       if self.rng.random() < conv_rate)
        # organic marketing boost from ACQUIRE spend (uncertain efficiency)
        if s.marketing_spend > 0:
            eff = w.cac_eff * math.exp(self.rng.gauss(0, 0.4))
            extra = int(s.marketing_spend * eff
                        * self.rng.uniform(0.5, 1.5))
            new_subs += max(0, extra)
        rec["new_subs"] = new_subs
        s.subscribers = max(0, s.subscribers - int(s.subscribers * churn)
                            if s.subscribers * churn >= 1
                            else s.subscribers - (1 if self.rng.random()
                                                  < s.subscribers * churn
                                                  else 0)) + new_subs

        # revenue = subscribers * fee, lands after payment_delay months;
        # delivery obligations scale with subscribers (per_sub_cost)
        revenue = s.subscribers * c.fee
        s.pending_receipts.append((s.t + c.payment_delay, revenue))
        month_cost = c.fixed_cost + s.subscribers * c.per_sub_cost
        rec["cash_out"] += month_cost
        s.cash -= month_cost
        s.cash = self._settle(s, rec)
        return self._close_month(rec)

    def _settle(self, s: ServiceState, rec: dict) -> float:
        due = [p for p in s.pending_receipts if p[0] <= s.t]
        s.pending_receipts = [p for p in s.pending_receipts if p[0] > s.t]
        amt = sum(a for _, a in due)
        rec["cash_in"] += amt
        return s.cash + amt

    def _close_month(self, rec: dict) -> dict:
        s = self.state
        if s.cash < 0:
            s.insolvency_events += 1
            s.cash = 0.0   # no overdraft: hard stop accounting
        if s.t >= self.cfg.months:
            s.alive = False
        rec["cash"] = s.cash
        rec["subscribers"] = s.subscribers
        rec["belief_mean"] = self.belief_mean
        rec["belief_var"] = self.belief_var
        return rec

    def obs(self) -> dict:
        return {"t": self.state.t, "cash": self.state.cash,
                "subscribers": self.state.subscribers,
                "belief_mean": self.belief_mean,
                "belief_var": self.belief_var,
                "investigations": self.state.investigate_count,
                "alive": self.state.alive}
