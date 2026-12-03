"""Baseline policy zoo and paired-seed evaluation harness.

This exists because passing tests prove plumbing, not judgment. The honest
question is whether the planning stack (world-model rollouts, PUCT tree
search) beats policies a competent person would write by hand -- inside
the simulator we authored, on shared initial conditions.

Design:

- Every policy sees the same episode worlds: sector axes are drawn once
  per episode index and reused across all policies (paired comparison).
- rules_policy uses only observable state -- it is the human-common-sense
  bar any learned system must clear before complexity is justified.
- env_oracle is the perfect-model ceiling: true-env rollouts under the
  rules policy. If even the oracle doesn't beat plain rules, search has
  no headroom in this env and deeper architecture is decoration.
- Model-based policies (wm_greedy, flat_search, puct_search) plan inside
  the learned world model -- the real question the stack claims to answer.

Honesty note: a win here establishes only that planning helps inside THIS
hand-built economy. It is a necessary condition for the design, not
evidence about real ventures -- that still requires realized outcomes.
"""

import math
import random
import time
from dataclasses import dataclass, field

import torch
torch.set_num_threads(1)  # small-GRU eval: threads cost 4x

from aean.planner import wm_step
from env.economy import EconomyEnv, EconomyConfig
from env.generation import sample_axes
from env.trace import action_grid


# ================= policy zoo =================
# Each policy is a callable env -> (action_idx, params), decided per step.

def rules_policy(env) -> tuple:
    """Hand-coded founder heuristics on observable state only.

    This is the bar: no learning, no search, no hidden information. If the
    model-based stack cannot beat these five lines in the toy env, it is
    decoration -- better to learn that here than after a 3B training run.
    """
    s = env.state
    runway = s.cash / max(s.burn, 1e-3)
    if runway < 6:
        return 5, [0.4, 0.2, 0, 0]                    # RAISE while fundable
    if s.product_quality < 0.6 and runway > 12:
        return 1, [0.15, 0, 0, 0]                     # BUILD when resourced
    if s.revenue > s.burn * 1.5 and s.team < 10:
        return 3, [0.1, 0, 0, 0]                      # HIRE on traction
    if s.product_quality > 0.7 and s.churn < 0.05 and runway > 18:
        return 6, [0.08, 0, 0, 0]                     # SPEND when healthy
    return 10, [0.0] * 4                              # WAIT


def random_policy(rng: random.Random):
    """Uniform-random actions (never KILL) with random magnitudes."""
    def pick(env):
        return rng.randint(0, 9), [rng.random() * 0.5] * 4
    return pick


def policy_argmax(model):
    """The model's policy head alone -- no search, no world model."""
    def pick(env):
        with torch.no_grad():
            out = model(env.obs_tokens())
        a = out["action_logits"].argmax(-1).item()
        return a, out["action_params"][0, a].tolist()
    return pick


def wm_greedy(model):
    """One-step lookahead inside the world model: argmax predicted value
    over the action grid (death modeled as -1). Search depth = 1.
    Candidates are scored in ONE batched forward, not K sequential ones."""
    from env.economy import with_action, N_STATE_FIELDS, BINS_PER_FIELD
    def pick(env):
        obs = env.obs_tokens()
        grid = action_grid(env)
        inp = torch.cat([with_action(obs, a, p) for a, p in grid])
        with torch.no_grad():
            out = model(inp)
        bins = out["wm_logits"].argmax(-1)
        cash_tok = bins[:, 0]                       # field 0 = cash
        best, choice = -1e9, (10, [0.0] * 4)
        for i, (a, p) in enumerate(grid):
            dead = cash_tok[i].item() == 0
            score = out["value"][i].item() - (1.0 if dead else 0.0)
            if score > best:
                best, choice = score, (a, list(p))
        return choice
    return pick


def flat_search(model, iterations: int = 24, depth: int = 1):
    """Flat-UCB over root candidates, rollouts inside the world model."""
    from aean.planner import mcts_plan
    def pick(env):
        pr = mcts_plan(model, env=env, iterations=iterations,
                       substrate="worldmodel", depth=depth)
        return pr.action_idx, list(pr.params)
    return pick


def puct_search(model, n_sims: int = 16, depth: int = 2):
    """PUCT tree search inside the world model (priors + learned reward
    + value bootstrap)."""
    from aean.planner import puct_plan
    def pick(env):
        pr = puct_plan(model, env.obs_tokens(), action_grid(env),
                       n_sims=n_sims, depth=depth)
        return pr.action_idx, list(pr.params)
    return pick


def puct_det(model, transition, n_sims: int = 16, depth: int = 2):
    """E1 arm: PUCT whose imagined next states come from a deterministic
    non-neural transition (PersistTransition or RidgeTransition) while
    priors, reward and value heads still come from the trained model.
    Isolates what the neural world model adds beyond its heads."""
    from functools import partial
    from aean.planner import puct_plan, persist_step
    step = partial(persist_step, transition=transition)
    def pick(env):
        pr = puct_plan(model, env.obs_tokens(), action_grid(env),
                       n_sims=n_sims, depth=depth, step_fn=step)
        return pr.action_idx, list(pr.params)
    return pick


def puct_ranker(ranker, transition, n_sims: int = 16, depth: int = 2):
    """E3 arm: PUCT driven by a ~120k-param ranker's heads (prior /
    reward / value) over a deterministic transition. Held against
    puct_persist — same persist transition, big-model heads — to
    isolate head capacity. memo_edges is exact for this deterministic
    step fn and only removes repeated edge evaluations."""
    from functools import partial
    from aean.planner import puct_plan, persist_step
    step = partial(persist_step, transition=transition)
    def pick(env):
        pr = puct_plan(ranker, env.obs_tokens(), action_grid(env),
                       n_sims=n_sims, depth=depth, step_fn=step,
                       memo_edges=True)
        return pr.action_idx, list(pr.params)
    return pick


def puct_ranker_cont(ranker, transition, n_sims: int = 16, depth: int = 2):
    """Continuous-imagination arm of puct_ranker: identical search, but
    the root observation is obs_features (full precision) and the
    recursion never quantizes (persist_step dispatches to next_cont).
    Single variable vs puct_ranker: the substrate precision."""
    from functools import partial
    from aean.planner import puct_plan, persist_step
    step = partial(persist_step, transition=transition)
    def pick(env):
        pr = puct_plan(ranker, env.obs_features(), action_grid(env),
                       n_sims=n_sims, depth=depth, step_fn=step,
                       memo_edges=True)
        return pr.action_idx, list(pr.params)
    return pick


def puct_ranker_cont_unc(ranker, transition, n_sims: int = 16, depth: int = 2,
                         unc_weight: float = 1.0):
    """Uncertainty-penalized continuous PUCT: identical to
    puct_ranker_cont except edge rewards carry the model's own
    reward-error penalty (persist_step_unc). Single decision-time
    variable - training unchanged."""
    from functools import partial
    from aean.planner import puct_plan, persist_step_unc
    step = partial(persist_step_unc, transition=transition,
                   unc_weight=unc_weight)
    def pick(env):
        pr = puct_plan(ranker, env.obs_features(), action_grid(env),
                       n_sims=n_sims, depth=depth, step_fn=step,
                       memo_edges=True)
        return pr.action_idx, list(pr.params)
    return pick


def voi_probe(model, depth: int = 2):
    """E4 arm: every step, choose the action with the highest
    information-per-cost (ensemble disagreement / ACTION_COST) — the
    analytic VoI chooser. Held against `random_policy` on the same
    worlds: if it doesn't beat random on survival, the VoI machinery
    earns nothing."""
    from aean.active import observation_candidates
    def pick(env):
        cands = observation_candidates(model, env.obs_tokens(),
                                       action_grid(env))
        top = cands[0]
        return top["action_idx"], list(top["params"])
    return pick


def puct_gated(model, n_sims: int = 16, depth: int = 2,
               unc_ceiling: float = 0.5):
    """Uncertainty-gated PUCT: search the learned model only when the
    model's own uncertainty head says it can be trusted, else defer to
    the rules baseline. The head is trained on realized field error --
    measured separation is ~0.29 in-distribution vs ~0.85 under citizen
    demand, so this is a regime detector, not a guess. This is the
    'defer under shift' gate 3 asks for, as a policy."""
    from aean.planner import puct_plan
    def pick(env):
        obs = env.obs_tokens()
        with torch.no_grad():
            unc = model(obs)["uncertainty"].item()
        if unc > unc_ceiling:
            return rules_policy(env)
        pr = puct_plan(model, obs, action_grid(env),
                       n_sims=n_sims, depth=depth)
        return pr.action_idx, list(pr.params)
    return pick


def puct_defer(model, n_sims: int = 16, depth: int = 2,
               unc_ceiling: float = 0.5):
    """Gate on the *observable* citizen fields (obs positions 16..18):
    if any citizen aggregate bin is nonzero the regime is citizen-driven
    and we defer to rules from step 0 — measured detection lag 0 vs
    the uncertainty head's 1-4. Fallback: unc head for shifts the
    observables don't expose."""
    from aean.planner import puct_plan
    from env.economy import BINS_PER_FIELD
    def pick(env):
        obs = env.obs_tokens()
        citizen_shift = (obs[0, 16:19] % BINS_PER_FIELD != 0).any().item()
        if citizen_shift:
            return rules_policy(env)
        with torch.no_grad():
            unc = model(obs)["uncertainty"].item()
        if unc > unc_ceiling:
            return rules_policy(env)
        pr = puct_plan(model, obs, action_grid(env),
                       n_sims=n_sims, depth=depth)
        return pr.action_idx, list(pr.params)
    return pick


def ranker_defer(ranker, transition, n_sims: int = 16, depth: int = 2):
    """Candidate fix for the measured citizen-demand failure: the GRU
    ranker's PUCT gets rules_policy the moment the observable citizen
    fields (obs 16..18) show any nonzero bin — same gate as
    puct_defer, but for the small ranker the spec calls the deployable
    decision aid. The ranker has no uncertainty head, so the gate is
    purely the observable regime detector."""
    from functools import partial
    from aean.planner import puct_plan, persist_step
    from env.economy import BINS_PER_FIELD
    step = partial(persist_step, transition=transition)
    def pick(env):
        obs = env.obs_tokens()
        citizen_shift = (obs[0, 16:19] % BINS_PER_FIELD != 0) \
            .any().item()
        if citizen_shift:
            return rules_policy(env)
        pr = puct_plan(ranker, obs, action_grid(env),
                       n_sims=n_sims, depth=depth, step_fn=step)
        return pr.action_idx, list(pr.params)
    return pick


def puct_guarded(ranker, transition, n_sims: int = 16, depth: int = 2,
                 unc_ceiling: float | None = None):
    """ranker_v2 candidate: surgical guards instead of all-or-nothing
    defer.

      - runway < 6 : only RAISE/WAIT survive the mask — you cannot
        spend your way to death (rules' guardrail as a CONSTRAINT on
        the search space, not a fallback policy)
      - runway < 12: spend-type actions capped at budget_frac <= 0.1
      - unc_ceiling set: defer to rules when the ranker's OWN
        uncertainty head exceeds it — the head exists and was never
        used; learned doubt beats observable-only gating
    """
    from functools import partial
    from aean.planner import puct_plan, persist_step
    step = partial(persist_step, transition=transition)
    SPENDY = {1, 2, 3, 6}          # BUILD BUY HIRE SPEND
    def pick(env):
        obs = env.obs_tokens()
        if unc_ceiling is not None:
            with torch.no_grad():
                unc = ranker(obs)["uncertainty"].item()
            if not math.isfinite(unc) or unc > unc_ceiling:
                # non-finite doubt reads as maximum doubt — defer,
                # never search on a broken head
                return rules_policy(env)
        runway = env.state.cash / max(env.state.burn, 1e-3)
        grid = action_grid(env)
        if runway < 6:
            grid = [c for c in grid if c[0] in (5, 10)]
        elif runway < 12:
            grid = [c for c in grid
                    if c[0] not in SPENDY or c[1][0] <= 0.1]
        pr = puct_plan(ranker, obs, grid, n_sims=n_sims, depth=depth,
                       step_fn=step)
        return pr.action_idx, list(pr.params)
    return pick


def puct_guarded_v3(ranker, transition, n_sims: int = 16, depth: int = 2,
                    unc_hi: float = 0.75, unc_lo: float = 0.45,
                    window: int = 4, obs_fn=None):
    """ranker_v3: three changes over v2, each tied to a diagnosed
    failure:

      - HISTORY: the GRU is fed the last `window` obs as one sequence
        — its recurrence was running over fields-within-a-step, blind
        to trends. Citizens demand IS a trend; this is the fix.
      - STATE-AWARE MASK: spend cap scales with runway
        (frac <= runway/120, floor 0.05) instead of the flat 0.1 that
        strangled in-dist building. runway<6 -> RAISE/WAIT only.
      - GRADED UNCERTAINTY: unc>hi -> rules; lo<unc<=hi -> safe mask
        only; else full masked grid. The head is a detector, used as
        a dimmer not a switch.
    """
    from functools import partial
    from collections import deque
    from aean.planner import puct_plan, persist_step
    step = partial(persist_step, transition=transition)
    SPENDY = {1, 2, 3, 6}          # BUILD BUY HIRE SPEND
    hist = deque(maxlen=window)
    get_obs = obs_fn or (lambda e: e.obs_tokens())

    def pick(env):
        obs = get_obs(env)
        if obs.dim() == 1:
            obs = obs.unsqueeze(0)      # obs_fn contract is (1,N)
        elif obs.dim() > 2:
            raise ValueError(
                f"obs_fn returned shape {tuple(obs.shape)} — "
                "expected (1,N)")
        hist.append(obs[0])
        seq = torch.cat(list(hist)).unsqueeze(0)     # (1, k*19) flat
        with torch.no_grad():
            unc = ranker(seq)["uncertainty"].item()
        runway = env.state.cash / max(env.state.burn, 1e-3)
        grid = action_grid(env)
        if runway < 6:
            grid = [c for c in grid if c[0] in (5, 10)]
        else:
            cap = max(0.05, runway / 120.0)
            grid = [c for c in grid
                    if c[0] not in SPENDY or c[1][0] <= cap]
        if not math.isfinite(unc) or unc > unc_hi:
            return rules_policy(env)   # NaN doubt = maximum doubt
        if unc > unc_lo:               # doubtful: safe mask only
            grid = [c for c in grid if c[0] not in SPENDY]
            if not grid:
                return rules_policy(env)
        pr = puct_plan(ranker, seq, grid, n_sims=n_sims, depth=depth,
                       step_fn=step)
        return pr.action_idx, list(pr.params)
    return pick


def env_oracle(model=None, horizon: int = 8, rollout_policy=rules_policy):
    """Perfect-model ceiling: each candidate is scored by rolling the TRUE
    env forward under `rollout_policy` (default: rules) for `horizon`
    steps. Uses snapshot/restore; costs no real time.

    This is what planning *could* achieve with a perfect world model -- if
    oracle doesn't beat rules, the search machinery has nothing to gain
    in this env regardless of model quality.
    """
    def pick(env):
        snap = env.snapshot()
        best, choice = -1e9, (10, [0.0] * 4)
        for a, p in action_grid(env):
            env.restore(snap)          # restore() deepcopies internally
            total, disc = 0.0, 1.0
            _, r, done, _ = env.step(a, list(p))
            total += disc * r
            for _ in range(horizon - 1):
                if done:
                    break
                disc *= 0.95
                na, np_ = rollout_policy(env)
                _, r, done, _ = env.step(na, list(np_))
                total += disc * r
            if total > best:
                best, choice = total, (a, list(p))
        env.restore(snap)
        return choice
    return pick


# ================= paired evaluation =================

@dataclass
class EpisodeOutcome:
    months: int
    died: bool
    death: str | None
    final_valuation: float
    total_reward: float
    decision_seconds: float
    pre_death: list = field(default_factory=list)   # last trace records


@dataclass
class PolicyResult:
    name: str
    episodes: int
    survival_rate: float
    mean_months: float
    mean_valuation: float
    mean_return: float
    se_survival: float
    se_return: float
    deaths: dict = field(default_factory=dict)
    mean_decision_ms: float = 0.0
    pre_death_examples: dict = field(default_factory=dict)


def run_episode(env: EconomyEnv, axes, policy, horizon: int) -> EpisodeOutcome:
    """Play one episode under `policy` on a fresh env reset with `axes`.
    On death, captures the last 3 trace records -- the states that
    immediately preceded the failure mode."""
    env.reset(axes=axes)
    total, decide_t, steps = 0.0, 0.0, 0
    died, death = False, None
    for _ in range(horizon):
        t0 = time.perf_counter()
        a, p = policy(env)
        decide_t += time.perf_counter() - t0
        steps += 1
        _, r, done, info = env.step(a, list(p))
        total += r
        if done:
            died = env.state.cash <= 0 or info["death"] is not None
            death = info["death"]
            break
    s = env.state
    pre = []
    if died:
        pre = [{"month": t["month"], "obs": t["obs"], "action": t["action"],
                "regime": t["regime"], "val": t["val"]}
               for t in env.trace[-3:]]
    return EpisodeOutcome(
        months=s.month, died=died, death=death,
        final_valuation=env.trajectory[-1]["val"] if env.trajectory else 0.0,
        total_reward=total,
        decision_seconds=decide_t / max(steps, 1),
        pre_death=pre)


def evaluate_policy(name: str, policy, axes_list: list,
                    cfg: EconomyConfig | None = None,
                    horizon: int = 36, seed_base: int = 0) -> PolicyResult:
    """Run `policy` over the pre-drawn axes_list; each episode gets a
    fresh env seeded by seed_base + episode index so initial conditions
    are identical across policies (paired worlds)."""
    cfg = cfg or EconomyConfig()
    outcomes = []
    for i, axes in enumerate(axes_list):
        ep_cfg = EconomyConfig(**{**vars(cfg), "seed": seed_base + i})
        env = EconomyEnv(ep_cfg)
        outcomes.append(run_episode(env, axes, policy, horizon))
    n = len(outcomes)
    surv = sum(not o.died for o in outcomes) / n
    rets = [o.total_reward for o in outcomes]
    mean_r = sum(rets) / n
    var_r = sum((r - mean_r) ** 2 for r in rets) / max(n - 1, 1)
    deaths, pre_ex = {}, {}
    for o in outcomes:
        if o.death:
            deaths[o.death] = deaths.get(o.death, 0) + 1
            pre_ex.setdefault(o.death, []).append(o.pre_death)
    return PolicyResult(
        name=name, episodes=n,
        survival_rate=surv,
        mean_months=sum(o.months for o in outcomes) / n,
        mean_valuation=sum(o.final_valuation for o in outcomes) / n,
        mean_return=mean_r,
        se_survival=math.sqrt(surv * (1 - surv) / n),
        se_return=math.sqrt(var_r / n),
        deaths=deaths,
        mean_decision_ms=sum(o.decision_seconds for o in outcomes)
        / n * 1000,
        pre_death_examples={k: v[0] for k, v in pre_ex.items()})


def draw_axes(n_episodes: int, seed: int) -> list:
    """The shared episode worlds: one axes draw per episode index, reused
    by every policy so comparisons are paired."""
    rng = random.Random(seed)
    return [sample_axes(rng) for _ in range(n_episodes)]


def bakeoff(policies: dict, n_episodes: int = 12, horizon: int = 36,
            cfg: EconomyConfig | None = None, seed: int = 100) -> dict:
    """Evaluate every policy on the same episode worlds.

    Returns {policy_name: PolicyResult}. Print via bakeoff_table()."""
    axes = draw_axes(n_episodes, seed)
    return {name: evaluate_policy(name, fn, axes, cfg, horizon,
                                  seed_base=seed * 1000)
            for name, fn in policies.items()}


def paired_delta(a: PolicyResult, b: PolicyResult, metric: str) -> float:
    """b's advantage over a on `metric` (positive = b better)."""
    return getattr(b, metric) - getattr(a, metric)


def bakeoff_table(results: dict, reference: str = "rules") -> str:
    """Markdown table; deltas are vs `reference` (default: the rules bar)."""
    ref = results.get(reference)
    rows = ["| policy | survival | +/- vs rules | mean return | mean val "
            "| months | ms/decision |",
            "|---|---|---|---|---|---|---|"]
    for name, r in results.items():
        delta = (f"{r.survival_rate - ref.survival_rate:+.2f}"
                 if ref and name != reference else "--")
        rows.append(
            f"| {name} | {r.survival_rate:.2f} +/- {r.se_survival:.2f} "
            f"| {delta} | {r.mean_return:+.2f} +/- {r.se_return:.2f} "
            f"| {r.mean_valuation:.2f} | {r.mean_months:.1f} "
            f"| {r.mean_decision_ms:.0f} |")
    return "\n".join(rows)


def decide_eligible(ranker, transition, env, fallback_pol=None,
                    n_sims=8, depth=2, substrate="tokens",
                    edge_semantics="deterministic", config=None):
    """DCA-01 typed decision contract (Task 4). Never silently converts a
    deferred or invalid plan into an actionable tuple.

    Returns a dict:
      status: "qualified" | "deferred" | "invalid" | "fallback"
      action: (action_idx, params) ONLY when status is qualified/fallback
      reason: original escalation/invalidation reason
      plan:   the underlying PlanResult (coverage/edge stats attached)

    The fallback provider must be decision-independent of the neural
    planner (rules/ridge satisfy this by construction); it is the
    caller's responsibility to supply one meeting its own eligibility
    requirements. Without a fallback, deferred/invalid plans yield
    action=None - explicit abstention, which callers must handle.
    """
    from functools import partial
    from aean.planner import puct_plan, persist_step
    from env.trace import action_grid
    step = partial(persist_step, transition=transition)
    obs = env.obs_features() if substrate == "continuous" else env.obs_tokens()
    if config is not None:
        pr = puct_plan(ranker, obs, action_grid(env), step_fn=step,
                       config=config)
    else:
        pr = puct_plan(ranker, obs, action_grid(env), n_sims=n_sims,
                       depth=depth, step_fn=step, memo_edges=True,
                       selection="eligibility_v1",
                       edge_semantics=edge_semantics)
    base = {"reason": pr.escalate_reason, "plan": pr}
    if pr.status == "qualified":
        return {"status": "qualified",
                "action": (pr.action_idx, list(pr.params)), **base}
    if fallback_pol is not None:
        fb = fallback_pol(env)
        a, p = fb if isinstance(fb, tuple) else (fb, [])
        return {"status": "fallback", "action": (int(a), list(p)),
                "fallback_of": pr.status, **base}
    return {"status": pr.status, "action": None, **base}
