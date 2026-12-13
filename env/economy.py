"""Procedural multi-agent economy simulator (v2).

An EconomyEnv instance is one procedurally generated economy: a spec drawn
from the four sector axes, a multi-segment market, reflexive competitor
agents stepping monthly, a Markov macro regime, investor agents for
fundraising, delayed action effects (cycle time), whale-customer
concentration risk, a survival hard-gate, and full snapshot/restore for
counterfactual replay.

The founder's company is the controllable firm; everything else is
populated by agents -- heuristics at first, earlier checkpoints as the
policy improves (self-play).
"""

import copy
import math
import numbers
import random
from dataclasses import dataclass, field

import torch

from .generation import EconomySpec, SectorAxes, sample_axes, spec_from_axes
from .agents import (HeuristicCompetitor, InvestorAgent, CustomerSegment,
                     C_PRICE, C_BUILD, C_SPEND)
from .population import CitizenPopulation


DEATH_MODES = ["bankrupt", "burn_bloat", "competitor_crush", "regulated_out",
               "whale_churn", "no_demand", "stagnation", "dilution_death",
               "kill", "survived"]

N_STATE_FIELDS = 19   # 16 base + 3 citizen observables (population mode)
BINS_PER_FIELD = 16   # obs token id = field * BINS + bin


def valuation_formula(revenue: float, growth: float, quality: float,
                      equity: float, margin: float, share: float,
                      runway_years: float) -> float:
    """The ONE venture valuation. EconomyEnv._valuation applies it to
    live state; aean.planner.imagined_valuation and
    aean.worldsim._traj_value apply it to decoded model output -- all
    three must share this arithmetic or imagined futures are scored by
    different rules than realized ones."""
    return max(0.0, (revenue * 4 * growth * quality * equity
                     + margin * 2 + share)
               * min(1.0, runway_years / 1.5 + 0.3))
ACTION_TOKEN_BASE = N_STATE_FIELDS * BINS_PER_FIELD  # action tok = base + idx


PARAM_TOKEN_BASE = ACTION_TOKEN_BASE + 16   # 4 param tokens: base+slot*16+bin


def with_action(obs: torch.Tensor, action_idx: int,
                params: list | None = None) -> torch.Tensor:
    """Append the action token + quantized param tokens to an observation
    sequence so the world model's next-state prediction is conditioned on
    the *full* action -- not just its type. Two PRICE actions at different
    magnitudes must produce different world-model input, or the model
    literally cannot price them.

    Continuous-input variant (float obs, e.g. RankerCont): the action is
    appended as a normalized scalar plus the raw params -- the same
    conditioning information, in the feature dtype the model consumes."""
    if not isinstance(action_idx, int) or isinstance(action_idx, bool)             or not 0 <= action_idx < 16:
        raise ValueError(
            f"action_idx {action_idx!r} outside the reserved action-token "
            "range [0,16) -- out-of-range indices silently alias into "
            "the state-field or param-token ranges")
    if params is not None:
        if not isinstance(params, (list, tuple)) or len(params) > 4:
            raise ValueError("params must be a list of at most four values")
        for value in params:
            if (isinstance(value, bool)
                    or not isinstance(value, numbers.Real)
                    or not math.isfinite(float(value))
                    or not 0 <= float(value) <= 1):
                raise ValueError("params must be finite values in [0,1]")
    p = (list(params or []) + [0.0] * 4)[:4]
    if obs.dtype != torch.long:
        app = torch.tensor([[action_idx / 10.0] + p] * obs.shape[0],
                           dtype=obs.dtype, device=obs.device)
        return torch.cat([obs, app], dim=1)
    toks = [ACTION_TOKEN_BASE + action_idx]
    toks += [PARAM_TOKEN_BASE + slot * BINS_PER_FIELD +
             min(BINS_PER_FIELD - 1, max(0, int(v * BINS_PER_FIELD)))
             for slot, v in enumerate(p)]
    tok = torch.tensor([toks] * obs.shape[0],
                       dtype=torch.long, device=obs.device)
    return torch.cat([obs, tok], dim=1)

REGIME_NAMES = ["bear", "normal", "bull"]
# Markov transition matrix (rows sum to 1): bear / normal / bull
REGIME_T = [[0.85, 0.12, 0.03],
            [0.10, 0.80, 0.10],
            [0.05, 0.15, 0.80]]
REGIME_GROWTH = {0: -0.02, 1: 0.0, 2: 0.02}


@dataclass
class EconomyConfig:
    horizon_months: int = 60
    starting_cash: float = 1.0
    salary_per_head: float = 0.012
    runway_floor_months: float = 3.0   # survival hard-gate threshold
    death_penalty: float = 1.0         # terminal shaping penalty on failure
    seed: int | None = None
    adversarial_sampler: object = None # optional AdversarialSampler
    citizen_population: int = 0        # >0: demand emerges from citizens;
                                       # value is per-segment DENSITY
                                       # (citizens per unit segment weight),
                                       # not a population count
    tom_competitors: int = 0           # >0: this many rivals model the founder
                                       # (CitySim-style micro agents) instead
                                       # of the aggregate share function
    settle_delay_months: int = 0       # >0: billed revenue enters a receivables
                                       # pipeline and reaches cash D months
                                       # later. Hidden mechanism: NOT in the
                                       # 19-field obs schema (AWI probe).
    price_latency_months: int = 0      # >0: commanded price (obs field) takes
                                       # effect L months late; market responds
                                       # to effective price. Hidden — second
                                       # mechanism family, no cash identity.
    feedback_delay_months: int | None = None
                                       # not None: force spec.feedback_delay
                                       # (BUILD/BUY/HIRE/PARTNER effects land
                                       # D months after the action). None =
                                       # natural 1+int(4*cycle_time). Third
                                       # mechanism family: action->state lag.
    whale_fraction_override: float | None = None
                                       # not None: force every segment's
                                       # whale_fraction (episodic mass-churn
                                       # mechanism). None = rng-drawn
                                       # [0, 0.4] * capital_intensity scale.
                                       # Fourth mechanism family: episodic.
    demand_season_period: float | None = None  # periodic demand_shock:
    demand_season_amp: float = 0.0             #   shock *=
    demand_season_phase: float = 0.0           #   (1+amp*sin(2pi(m+phi)/P))
    regime_step_month: int | None = None       # deterministic regime
    regime_step_to: int | None = None          #   override at month
    competitor_price_param_mode: str = "offset"
                                       # offset: exact legacy competitor
                                       # semantics, multiplier 0.6+p[0].
                                       # ratio: params[0] is the price
                                       # multiplier for scripted/recursive
                                       # competitors; checkpoint competitors
                                       # convert founder p to 0.5+p first.
    churn_price_sensitivity: float = 0.0       # aggregate-substrate extra churn
                                       # per unit effective price above 1.0;
                                       # 0 preserves exact legacy dynamics.
    tom_min_observations: int = 0              # recursive competitors wait for
                                       # this many realized founder actions
                                       # before acting on a prediction; 0 is
                                       # the Laplace-tie legacy cold start.
    tom_counts_windowed: bool = False          # True: recursive founder-action
                                       # counts forget observations leaving
                                       # the bounded 12-action window.
    action_grid_extra_cells: tuple = ()        # optional protocol-declared
                                       # planner cells appended by
                                       # trace.action_grid(env); empty tuple
                                       # preserves the frozen canonical grid.


@dataclass
class CompanyState:
    # stocks
    cash: float = 1.0
    product_quality: float = 0.3
    team: float = 3.0
    team_quality: float = 0.5
    reputation: float = 0.1
    tech_debt: float = 0.0
    # flows (last month)
    revenue: float = 0.0
    burn: float = 0.05
    churn: float = 0.05
    # context
    month: int = 0
    price: float = 1.0
    equity: float = 1.0
    eff_price: float = 1.0     # market-visible price (lags commanded when
                               # price_latency_months>0); NOT in obs schema


@dataclass
class CompetitorFirm:
    price: float = 1.0
    quality: float = 0.5
    cash: float = 2.0
    share: float = 0.3
    spend: float = 0.0


class EconomyEnv:
    def __init__(self, cfg: EconomyConfig | None = None):
        self.cfg = cfg or EconomyConfig()
        if self.cfg.competitor_price_param_mode not in ("offset", "ratio"):
            raise ValueError("competitor_price_param_mode must be 'offset' or 'ratio'")
        if self.cfg.churn_price_sensitivity < 0:
            raise ValueError("churn_price_sensitivity must be nonnegative")
        if self.cfg.tom_min_observations < 0:
            raise ValueError("tom_min_observations must be nonnegative")
        self.rng = random.Random(self.cfg.seed)
        self.investor = InvestorAgent(self.rng)

    # ================= episode generation =================
    def reset(self, axes: SectorAxes | None = None) -> CompanyState:
        if axes is None:
            sampler = self.cfg.adversarial_sampler
            axes = (sampler.sample(self.rng) if sampler else sample_axes(self.rng))
        self.spec = spec_from_axes(axes, self.rng)
        if self.cfg.feedback_delay_months is not None:
            self.spec.feedback_delay = self.cfg.feedback_delay_months
        self.state = CompanyState(cash=self.cfg.starting_cash *
                                  (1 + self.spec.axes.capital_intensity))
        self.regime = self.rng.choice([0, 1, 1, 2])
        self.segments = self._build_segments()
        self.competitors = self._build_competitors()
        self.customers = [0.0] * len(self.segments)
        self.pending = []           # delayed effects: [(apply_month, key, mag)]
        self._recv = []             # receivables pipeline (settle_delay>0):
                                    # [(cash_month, amount)] hidden from obs
        self.state.eff_price = self.state.price  # market-visible price
        self._price_pending = []    # commanded->effective queue (latency>0)
        self.marketing = 0.0
        self.population = (CitizenPopulation(self.spec, self.rng,
                                             self.cfg.citizen_population)
                           if self.cfg.citizen_population else None)
        self._citizen_events = []
        self.competitor_price_moves = {"up": 0, "down": 0, "flat": 0}
        self.trajectory = []
        self.trace = []
        return self.state

    def _build_segments(self) -> list:
        segs = []
        for w in self.spec.segment_weights:
            segs.append(CustomerSegment(
                size=self.spec.market_size * w,
                price_sensitivity=self.spec.price_sensitivity *
                self.rng.uniform(0.7, 1.4),
                whale_fraction=(self.cfg.whale_fraction_override
                              if self.cfg.whale_fraction_override is not None
                              else self.rng.uniform(0.0, 0.4) *
                              (0.5 + self.spec.axes.capital_intensity * 0.5)),
                churn_base=0.02 + 0.04 * self.rng.random()))
        return segs

    def _build_competitors(self) -> list:
        from .agent_model import RecursiveCompetitor
        comps = []
        for i in range(self.spec.competitor_count):
            strat = self.rng.choice(HeuristicCompetitor.STRATEGIES)
            agent = (RecursiveCompetitor(
                         self.rng,
                         min_observations=self.cfg.tom_min_observations,
                         counts_windowed=self.cfg.tom_counts_windowed)
                     if i < self.cfg.tom_competitors
                     else HeuristicCompetitor(strat, self.rng))
            comps.append({
                "firm": CompetitorFirm(
                    price=self.rng.uniform(0.8, 1.5),
                    quality=self.rng.uniform(0.3, 0.8),
                    share=self.spec.competitor_strength /
                    max(1, self.spec.competitor_count)),
                "agent": agent,
            })
        return comps

    def swap_in_checkpoint(self, model, obs_encoder):
        """Replace all competitor agents with an earlier policy checkpoint
        (self-play population)."""
        from .agents import CheckpointAgent
        for c in self.competitors:
            c["agent"] = CheckpointAgent(model, obs_encoder)

    # ================= founder interface =================
    def _gated(self, action: int, params: list) -> bool:
        """Survival hard-gate: spending actions that would take cash below
        the runway floor are rejected, not penalized. Death-by-suicide is a
        constraint violation, not a bad strategy."""
        s = self.state
        p = (list(params) + [0.0] * 4)[:4]
        if (isinstance(action, bool)
                or not isinstance(action, numbers.Real)
                or not float(action).is_integer()
                or not 0 <= action <= 10
                or any(isinstance(v, bool)
                       or not isinstance(v, numbers.Real)
                       or not math.isfinite(v) or v < 0 for v in p)):
            # A corrupted action is a constraint violation too: a NaN
            # param poisons cash permanently (post_cash comparison
            # fails open), a negative spend fraction mints money
            # (cash -= cash * -x), an out-of-range action silently
            # advances the world as a no-op. Same semantics as the
            # survival gate — forced WAIT, never applied.
            return True
        if action in (1, 2, 3, 6):                        # BUILD/BUY/HIRE/SPEND
            post_cash = s.cash - (s.cash * p[0] if action in (1, 2, 6)
                                  else s.team * p[0] * self.cfg.salary_per_head * 6)
            burn = self._burn()
            return post_cash < burn * self.cfg.runway_floor_months
        return False

    def step(self, action: int, params: list) -> tuple:
        s = self.state
        p = (params + [0.0] * 4)[:4]
        info = {"death": None, "gated": False, "regime": self.regime}

        if self._gated(action, p):
            action, p, info["gated"] = 10, [0.0] * 4, True   # forced WAIT

        self._apply_action(action, p, info)
        self._flush_pending()
        self._step_macro()
        # ToM-2 rivals observe the founder's realized action before moving
        for c in self.competitors:
            if hasattr(c["agent"], "observe_founder"):
                c["agent"].observe_founder(action)
        self._step_competitors()
        self._clear_market()

        s.month += 1
        val = self._valuation()
        reward = val - (self.trajectory[-1]["val"] if self.trajectory else 0.0)

        done = s.cash <= 0 or s.month >= self.cfg.horizon_months
        if s.cash <= 0:
            info["death"] = info["death"] or self._classify_death()
            reward -= self.cfg.death_penalty
        elif done:
            if val < 0.3:
                info["death"] = ("no_demand" if sum(self.customers) < 0.5
                                 else "stagnation")
                reward -= self.cfg.death_penalty * 0.5
            else:
                reward += val                              # terminal value
        info["valuation"] = val
        rec = self._trace_record(action, p, reward, info)
        self.trajectory.append(rec)
        self.trace.append(rec)
        return s, reward, done, info

    # ================= dynamics =================
    def _apply_action(self, a: int, p: list, info: dict):
        s = self.state
        delay = self.spec.feedback_delay
        if a == 0:                                        # PRICE
            s.price = min(50.0, max(0.1, s.price * (0.5 + p[0])))
            if self.cfg.price_latency_months > 0:
                self._price_pending.append(
                    (s.month + self.cfg.price_latency_months, s.price))
            else:
                s.eff_price = s.price
        elif a == 1:                                      # BUILD (delayed)
            spend = s.cash * p[0]
            s.cash -= spend
            self.pending.append((s.month + delay, "quality", spend * 0.4))
            s.tech_debt += spend * 0.05
        elif a == 2:                                      # BUY capability
            spend = s.cash * p[0]
            s.cash -= spend
            self.pending.append((s.month + delay, "quality", spend * 0.6))
            self.pending.append((s.month + delay, "reputation", spend * 0.1))
        elif a == 3:                                      # HIRE
            n = s.team * p[0]
            s.team += n
            # hires drawn from a quality distribution; ramp is delayed
            q = self.rng.gauss(0.5, 0.15)
            self.pending.append((s.month + delay, "teamq_mix", (n, q)))
        elif a == 4:                                      # FIRE
            s.team *= max(0.3, 1 - p[0])
            s.reputation *= 0.95
        elif a == 5:                                      # RAISE via investor
            res = self.investor.evaluate(
                traction=sum(self.customers),
                growth=s.revenue - self._prev_revenue(),
                regime=self.regime,
                raise_difficulty=self.spec.raise_difficulty,
                asked=p[0] * 3.0)
            if res.approved:
                s.cash += res.amount
                s.equity *= (1 - res.dilution)
            info["raise"] = res.approved
        elif a == 6:                                      # SPEND (marketing)
            spend = s.cash * p[0]
            s.cash -= spend
            self.marketing += spend
        elif a == 7:                                      # PARTNER (delayed)
            self.pending.append((s.month + delay, "reputation", 0.15 * p[0]))
        elif a == 8:                                      # PIVOT
            self.spec = spec_from_axes(self.spec.axes, self.rng)
            if self.cfg.feedback_delay_months is not None:
                self.spec.feedback_delay = self.cfg.feedback_delay_months
            old = [c * 0.2 for c in self.customers]
            self.segments = self._build_segments()
            self.customers = (old + [0.0] * len(self.segments))[:len(self.segments)]
            s.product_quality *= 0.5
            s.reputation *= 0.7
        elif a == 9:                                      # KILL
            info["death"] = "kill"
            s.cash = -1.0                                 # terminal

    def _flush_pending(self):
        s = self.state
        ready = [x for x in self.pending if x[0] <= s.month]
        self.pending = [x for x in self.pending if x[0] > s.month]
        for _, key, mag in ready:
            if key == "quality":
                s.product_quality = min(1.0, s.product_quality + mag)
            elif key == "reputation":
                s.reputation = min(1.0, s.reputation + mag)
            elif key == "teamq_mix":
                n, q = mag
                total = s.team
                s.team_quality = (s.team_quality * (total - n) + q * n) / max(total, 1e-6)

    def _step_macro(self):
        row = REGIME_T[self.regime]
        self.regime = self.rng.choices([0, 1, 2], weights=row)[0]
        if (self.cfg.regime_step_month is not None
                and self.state.month >= self.cfg.regime_step_month
                and self.cfg.regime_step_to is not None):
            self.regime = self.cfg.regime_step_to
        if self.rng.random() < self.spec.reg_shock_prob:
            # regulatory shock: compliance fine + reputation hit; fatal if weak
            self.state.cash *= (1 - 0.4 * self.spec.axes.regulatory_load)
            self.state.reputation *= 0.8
            self._shocked = True

    def _step_competitors(self):
        leader_price = self.state.eff_price
        for c in self.competitors:
            f, agent = c["firm"], c["agent"]
            obs = {"price": f.price, "quality": f.quality, "share": f.share,
                   "leader_price": leader_price, "cash": f.cash,
                   "regime": self.regime}
            act, params = agent.act(obs)
            c["last_obs"] = obs          # conditioning obs at decision time
            c["last_action"] = act       # realized rival action (for ToM)
            if act == C_PRICE:
                old_price = f.price
                if self.cfg.competitor_price_param_mode == "ratio":
                    from .agents import CheckpointAgent
                    ratio = (0.5 + params[0]
                             if isinstance(agent, CheckpointAgent)
                             else params[0])
                    mult = min(1.6, max(0.2, ratio))
                else:
                    mult = 0.6 + params[0]
                f.price = min(50.0, max(0.2, f.price * mult))
                key = ("down" if f.price < old_price - 1e-12
                       else "up" if f.price > old_price + 1e-12
                       else "flat")
                self.competitor_price_moves[key] += 1
            elif act == C_BUILD and f.cash > 0.5:
                f.quality = min(1.0, f.quality + 0.05)
                f.cash -= 0.2
            elif act == C_SPEND:
                f.spend += 0.05

    def _apply_price_queue(self):
        """Settle due commanded prices into the market-visible price."""
        s = self.state
        for m, pr in self._price_pending:
            if m <= s.month:
                s.eff_price = pr
        self._price_pending = [(m, pr) for m, pr in self._price_pending
                               if m > s.month]

    def _clear_market(self):
        """Allocate segment demand. Two substrates:

        - aggregate (population=None): closed-form share of price/quality/
          reputation/channel with network effects on installed base.
        - citizen (population set): demand emerges from per-citizen
          personality/needs/memory/goals decisions -- inspectable micro
          events feed the trace. Synthetic demand, not measurement."""
        s = self.state
        self._apply_price_queue()
        growth = self.spec.base_growth + REGIME_GROWTH[self.regime]
        season = 1.0
        if self.cfg.demand_season_period:
            season = (1.0 + self.cfg.demand_season_amp
                      * math.sin(2.0 * math.pi
                                 * (s.month
                                    + self.cfg.demand_season_phase)
                                 / self.cfg.demand_season_period))
        shock = (1.0 + growth) * season
        installed = sum(self.customers)
        net_bonus = (1 + installed) ** self.spec.network_gamma
        channel = 1.0 + self.marketing
        self.marketing *= 0.5

        if self.population is not None:
            for seg in self.segments:
                seg.demand_shock = shock
            offers = [{"price": c["firm"].price, "quality": c["firm"].quality,
                       "spend": c["firm"].spend} for c in self.competitors]
            res = self.population.step(s, self.segments, offers,
                                       self.marketing, spec=self.spec)
            self._citizen_events = res["events"]
            # customers = subscribed citizens scaled by cohort size: if
            # every citizen in a segment subscribed, customers would equal
            # seg.size -- the same scale as the aggregate path's pool.
            self._competitor_pull = any(
                e["event"] == "churn" and e.get("reason") ==
                "competitor offer" for e in res["events"])
            for i, cc in enumerate(res["counts"]):
                cap = max(res["seg_weight"][i], 1e-6)
                self.customers[i] = (cc["subscribed"] / cap
                                     * self.segments[i].size)
            s.revenue = sum(self.customers) * s.eff_price
            s.churn = min(1.0, sum(cc["churned"] for cc in res["counts"])
                          / max(res["active"], 1))
            s.burn = self._burn()
            self._credit_cash()
            s.product_quality = max(0.0, s.product_quality
                                    - s.tech_debt * 0.01)
            self._whale_loss = any(e["event"] == "churn" and
                                   e.get("reason") == "dissatisfied"
                                   for e in res["events"])
            return

        new_customers = 0.0
        total_rev = 0.0
        whale_loss = False
        for i, seg in enumerate(self.segments):
            seg.demand_shock = shock
            # founder's attractiveness
            f_score = (math.exp(-seg.price_sensitivity * (s.eff_price - 1))
                       * (0.3 + 0.7 * s.product_quality * s.team_quality)
                       * (0.5 + 0.5 * s.reputation) * net_bonus * channel)
            # competitors compete for the same pool
            c_scores = [
                math.exp(-seg.price_sensitivity * (c["firm"].price - 1))
                * (0.3 + 0.7 * c["firm"].quality)
                * (1 + c["firm"].spend)
                for c in self.competitors]
            total_score = f_score + sum(c_scores)
            pool = seg.size * seg.demand_shock * 0.05
            share = f_score / max(total_score, 1e-9)
            acquired = pool * share
            for c, cs in zip(self.competitors, c_scores):
                c["firm"].share = (c["firm"].share * 0.9
                                   + (cs / max(total_score, 1e-9)) * 0.1)
            # churn (whales churn catastrophically and rarely)
            churn_rate = seg.churn_base
            if self.cfg.churn_price_sensitivity > 0:
                churn_rate += (self.cfg.churn_price_sensitivity *
                               max(0.0, s.eff_price - 1.0))
            churned = self.customers[i] * churn_rate
            if seg.whale_fraction > 0 and self.customers[i] > 0:
                if self.rng.random() < seg.whale_fraction * 0.02:
                    churned += self.customers[i] * seg.whale_fraction
                    whale_loss = True
            self.customers[i] = max(0.0, self.customers[i] - churned + acquired)
            new_customers += acquired
            total_rev += self.customers[i] * s.eff_price
            seg.churn_obs = churned / max(self.customers[i] + churned, 1e-6)

        self._whale_loss = whale_loss
        s.revenue = total_rev
        s.churn = sum(seg.churn_obs for seg in self.segments) / len(self.segments)
        s.burn = self._burn()
        self._credit_cash()
        s.product_quality = max(0.0, s.product_quality - s.tech_debt * 0.01)

    def _credit_cash(self):
        """Post this month's revenue to cash.

        settle_delay_months == 0: instant settlement (legacy path).
        >0: revenue is billed now but settles D months later through the
        receivables pipeline. The firm observes billed revenue and ledger
        cash; the pipeline itself is the hidden mechanism."""
        s = self.state
        if self.cfg.settle_delay_months <= 0:
            s.cash += s.revenue - s.burn
            return
        self._recv.append((s.month + self.cfg.settle_delay_months,
                           s.revenue))
        due = sum(a for m, a in self._recv if m <= s.month)
        self._recv = [(m, a) for m, a in self._recv if m > s.month]
        s.cash += due - s.burn

    def _burn(self) -> float:
        s = self.state
        return (s.team * self.cfg.salary_per_head
                * (1 + 0.5 * self.spec.axes.capital_intensity)
                + self.spec.fixed_cost + self.spec.compliance_cost
                + s.tech_debt * 0.02)

    # ================= valuation / death =================
    def _valuation(self) -> float:
        s = self.state
        return valuation_formula(
            s.revenue, min(2.0, sum(self.customers)),
            s.product_quality, s.equity,
            max(0.0, s.revenue - s.burn), self._share(),
            s.cash / max(s.burn, 1e-3) / 12)

    def _share(self) -> float:
        my = sum(self.customers)
        comp = sum(c["firm"].share for c in self.competitors) + 0.1
        return my / (my + comp + 1e-6)

    def _classify_death(self) -> str:
        s = self.state
        if getattr(self, "_shocked", False) and s.cash < 0:
            return "regulated_out"
        if getattr(self, "_whale_loss", False):
            return "whale_churn"
        if s.equity < 0.15:
            return "dilution_death"
        if self._share() < 0.05:
            # under citizen demand, competitor firm shares are not updated;
            # only call it a crush if citizens actually defected to a
            # competitor offer this month -- otherwise it's starvation.
            if self.population is not None:
                return ("competitor_crush"
                        if getattr(self, "_competitor_pull", False)
                        else "no_demand")
            return "competitor_crush"
        if s.team > 15:
            return "burn_bloat"
        return "bankrupt"

    def _prev_revenue(self) -> float:
        return self.trajectory[-1]["obs"]["revenue"] if self.trajectory else 0.0

    # ================= observation =================
    def _citizen_summary(self) -> list:
        """Founder-observable citizen aggregates -- what real analytics
        would show: adoption rate, subscriber satisfaction (NPS analog),
        at-risk share. Zero-filled when no population is running; the
        latent is aggregate health, never per-citizen internals."""
        if self.population is None:
            return [0.0, 0.0, 0.0]
        cits = self.population.citizens
        subs = [c for c in cits if c.subscribed]
        n = max(len(cits), 1)
        sub_rate = sum(c.weight for c in subs) / max(
            sum(c.weight for c in cits), 1)
        sat = (sum(c.satisfaction() for c in subs) / len(subs)
               if subs else 0.5)
        at_risk = (sum(1 for c in subs if c.satisfaction() < 0.5)
                   / len(subs)) if subs else 0.0
        return [sub_rate, sat, at_risk]

    def obs_state(self) -> torch.Tensor:
        """Normalized float feature vector for the typed state encoder --
        same fields as obs_tokens, pre-quantization."""
        s = self.state
        comp_price = (sum(c["firm"].price for c in self.competitors)
                      / max(1, len(self.competitors)))
        feats = [
            s.cash / 5, s.product_quality, s.team / 20, s.team_quality,
            s.reputation, s.tech_debt, s.revenue / 5, s.burn / 2, s.churn,
            s.month / self.cfg.horizon_months, s.price / 3, s.equity,
            sum(self.customers) / 5, self.regime / 2, comp_price / 3,
            self._share(),
        ] + self._citizen_summary()
        return torch.tensor([[feats]], dtype=torch.float32)

    def obs_features(self) -> torch.Tensor:
        """Raw continuous features — the same 19 fields BEFORE
        quantization. Learned policies should not be handicapped to
        16 bins while rules_policy reads raw floats."""
        s = self.state
        comp_price = (sum(c["firm"].price for c in self.competitors)
                      / max(1, len(self.competitors)))
        feats = [
            s.cash / 5, s.product_quality, s.team / 20, s.team_quality,
            s.reputation, s.tech_debt, s.revenue / 5, s.burn / 2, s.churn,
            s.month / self.cfg.horizon_months, s.price / 3, s.equity,
            sum(self.customers) / 5, self.regime / 2, comp_price / 3,
            self._share(),
        ] + self._citizen_summary()
        return torch.tensor([feats], dtype=torch.float32)

    def obs_tokens(self) -> torch.Tensor:
        """Quantized stocks/flows/context. Hidden truths are never observed;
        inferring them is the belief head's job."""
        feats = self.obs_features()[0].tolist()
        ids = [f * BINS_PER_FIELD +
               min(BINS_PER_FIELD - 1, max(0, int(v * BINS_PER_FIELD)))
               for f, v in enumerate(feats)]
        return torch.tensor([ids], dtype=torch.long)

    # ================= snapshot / restore =================
    def snapshot(self) -> dict:
        """Deep state for counterfactual replay and (later) MCTS."""
        return {
            "state": copy.deepcopy(self.state),
            "spec": self.spec,
            "regime": self.regime,
            "segments": copy.deepcopy(self.segments),
            "competitors": copy.deepcopy(self.competitors),
            "customers": list(self.customers),
            "pending": copy.deepcopy(self.pending),
            "receivables": copy.deepcopy(self._recv),
            "price_pending": copy.deepcopy(self._price_pending),
            "marketing": self.marketing,
            "rng": self.rng.getstate(),
            "trajectory": copy.deepcopy(self.trajectory),
            "trace": copy.deepcopy(self.trace),
            "population": copy.deepcopy(self.population),
            "citizen_events": copy.deepcopy(self._citizen_events),
        }

    def restore(self, snap: dict):
        self.state = copy.deepcopy(snap["state"])
        self.spec = snap["spec"]
        self.regime = snap["regime"]
        self.segments = copy.deepcopy(snap["segments"])
        self.competitors = copy.deepcopy(snap["competitors"])
        self.customers = list(snap["customers"])
        self.pending = copy.deepcopy(snap["pending"])
        self._recv = copy.deepcopy(snap.get("receivables", []))
        self._price_pending = copy.deepcopy(snap.get("price_pending", []))
        self.marketing = snap["marketing"]
        self.rng.setstate(snap["rng"])
        self.trajectory = copy.deepcopy(snap["trajectory"])
        self.trace = copy.deepcopy(snap.get("trace", []))
        self.population = copy.deepcopy(snap.get("population"))
        self._citizen_events = copy.deepcopy(snap.get("citizen_events", []))
        self._shocked = False
        self._whale_loss = False
        self._competitor_pull = False
        # deepcopy gave every agent/population its own frozen copy of the
        # shared rng stream. Before the snapshot they all referenced THIS
        # rng object; rebind so counterfactual branches replay the same
        # coupled randomness the uninterrupted timeline would have used.
        for c in self.competitors:
            agent = c.get("agent")
            if agent is not None and hasattr(agent, "rng"):
                agent.rng = self.rng
        if self.population is not None and hasattr(self.population, "rng"):
            self.population.rng = self.rng

    def _trace_record(self, action, params, reward, info) -> dict:
        s = self.state
        return {
            "month": s.month,
            "obs": {"cash": s.cash, "revenue": s.revenue, "burn": s.burn,
                    "customers": list(self.customers), "share": self._share()},
            "action": action, "params": params, "gated": info["gated"],
            "reward": reward, "val": info["valuation"],
            "regime": self.regime,
            "death": info["death"],
            # provenance: this record is REALIZED env dynamics. Anything
            # produced by imagined/rollout substrates must say so instead --
            # synthetic reasoning is never logged as ground truth.
            "basis": "realized",
            "citizen_events": list(getattr(self, "_citizen_events", [])),
            "axes": vars(self.spec.axes),
            "hidden": {"market_size": self.spec.market_size,
                       "price_sensitivity": self.spec.price_sensitivity,
                       "competitor_strength": self.spec.competitor_strength,
                       "base_growth": self.spec.base_growth,
                       "settle_delay": self.cfg.settle_delay_months,
                       "receivables": sum(a for _, a in self._recv),
                       "price_latency": self.cfg.price_latency_months,
                       "competitor_price_param_mode": self.cfg.competitor_price_param_mode,
                       "churn_price_sensitivity": self.cfg.churn_price_sensitivity,
                       "tom_min_observations": self.cfg.tom_min_observations,
                       "tom_counts_windowed": self.cfg.tom_counts_windowed},
        }
