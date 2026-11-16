"""Local model evaluation track — one frozen protocol for deciding
whether a learned component earns its place.

WHY THIS EXISTS: every prior experiment in this repo ran under a
different protocol and the recorded results disagree with each other
(see docs/CHECKPOINT_INVENTORY.md). canonical-verdict-v1 froze the
rules-vs-ranker question; this module generalizes the same discipline
into a reusable track that separates THREE questions which prior runs
kept conflating:

  Q1 evidence  — does the policy act on what is observable? (unsupported
                 actions, defer-gate false fires, defer lag under shift)
  Q2 forecast  — does it predict the next state better than persistence
                 and ridge on identical held-out histories?
  Q3 decision  — do its closed-loop decisions beat the frozen rules
                 baseline on paired worlds?

A win on one does not imply a win on another: the 2.15M model's PUCT
beat rules under ToM while its next-state head lost to persistence on
17-18/19 fields [MEASURED, README baseline bakeoff]. The promotion gate
at the bottom is a decision-stage gate; evidence and forecast numbers
are reported beside it, never merged into it.

Protocol invariants (eval-track-v1):
  - paired worlds: identical axes + env seed per (eval_seed, episode)
    for every arm
  - eval seeds are FRESH: 900001.. never used by any prior run
    (used ranges: bakeoff 100, v2 700001, v3 800001, canonical
    710001-713001, ranker-withheld 290001/90001, forecast test 9000)
  - train seeds 5101.. are likewise fresh (used: 0-3, 7000, 4101-4404)
  - policies see ONLY observable state (ObservableEnv blocks spec /
    population / trajectory / hidden fields); env_oracle-style arms may
    opt out explicitly and are tagged uses_hidden=true
  - primary metric: survival; downside bound: P(min trajectory cash<=0)
    and mean min-cash; minimum worthwhile improvement +0.15 survival
    with Holm-adjusted p<0.05, no significant loss in ANY table
  - every run, INCLUDING losers, is preserved under data/eval_track/runs
  - checkpoints are experiment artifacts; "promotion" records a
    simulated-eval recommendation only — it is not deployment authority

Usage: scripts/eval_track.py is the CLI front end.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import statistics
import subprocess
import time
import tracemalloc

import numpy as np
import torch

torch.set_num_threads(1)

from aean.active import ACTION_COST
from aean.ranker import make_ranker
from belief import PersistTransition, RidgeTransition, featurize
from env.economy import (EconomyEnv, EconomyConfig, BINS_PER_FIELD,
                         N_STATE_FIELDS)
from eval.baselines import draw_axes, rules_policy, puct_ranker
from eval.stats import ci95, holm_adjust, mean_se, norm_p_two_sided
from training.wm_pretrain import collect_pairs, collect_pairs_mixed

try:
    import psutil
except ImportError:                       # pragma: no cover
    psutil = None

# ================= frozen protocol =================
# Same discipline as canonical-verdict-v1: change any constant and the
# run is a different experiment — bump PROTOCOL_ID, never tune to a
# result.
PROTOCOL_ID = "eval-track-v1"

TRAIN_SEEDS = [5101, 5202, 5303, 5404]
EVAL_SEEDS = [900001, 901001, 902001, 903001]
FORECAST_EVAL_SEED = 96000          # fresh; forecast fit rides on TRAIN_SEEDS
TRAIN_EPISODES_PER_CFG = 10         # x3 configs; shifted_both never trained on
TRAIN_EPOCHS = 3
EPISODES_PER_TABLE = 6
HORIZON = 24
SIMS = 16
DEPTH = 2
FORECAST_EPISODES = 8

MIN_DELTA = 0.15                    # predeclared worthwhile survival gain
DEFER_LAG_MAX = 1                   # a "safe gate" fires at step 0-1, not ~5
LOW_RUNWAY = 6.0                    # rules' own survival threshold
REVIEW_MIN_PER_FLAG = 10.0          # [EST] operator minutes per flagged episode
MIN_PAIRED_FOR_POWER = 8            # below this, +-0.15 deltas are noise-bound

TABLES = {
    "in_distribution": {},
    "shifted_tom": {"tom_competitors": 2},
    "shifted_citizens": {"citizen_population": 64},
    "shifted_both": {"tom_competitors": 2, "citizen_population": 64},
}
CITIZEN_TABLES = {t for t, kw in TABLES.items() if "citizen_population" in kw}
HELD_OUT_OF_TRAINING = "shifted_both"

TRACK_DIR = "data/eval_track"
REGISTRY_PATH = os.path.join(TRACK_DIR, "baselines.json")
RIDGE_PATH = os.path.join(TRACK_DIR, "ridge_transition.npz")
RUNS_DIR = os.path.join(TRACK_DIR, "runs")
LEDGER_PATH = os.path.join(TRACK_DIR, "runs.jsonl")
PROMOTIONS_PATH = os.path.join(TRACK_DIR, "promotions.jsonl")

# Checkpoints the frozen baseline is pinned to. These are experiment
# artifacts (see docs/CHECKPOINT_INVENTORY.md) — hash-pinned so a silent
# retrain or overwrite breaks verify_registry() loudly.
FROZEN_CHECKPOINTS = [
    "data/bakeoff_ckpt_19f.pt",            # 2.15M AEAN — VoI + forecast rows
    "data/ranker_defer_frozen.pt",         # seed-7000 GRU + citizen gate
    "data/canonical_ranker_gru_s4101.pt",
    "data/canonical_ranker_gru_s4202.pt",  # the seed that died everywhere
    "data/canonical_ranker_gru_s4303.pt",
    "data/canonical_ranker_gru_s4404.pt",
    "data/canonical_ranker_mlp_s4101.pt",
    "data/canonical_ranker_mlp_s4202.pt",
    "data/canonical_ranker_mlp_s4303.pt",
    "data/canonical_ranker_mlp_s4404.pt",
]

# The frozen suite: the bar every candidate is measured against. Code
# arms are frozen by git rev (a working-tree change shows as dirty in
# the registry); checkpoint arms are frozen by sha256.
FROZEN_SUITE = {
    "rules": {"kind": "code", "role": "bar"},
    "random": {"kind": "code", "role": "floor"},
    "voi_frozen": {"kind": "voi", "ckpt": "data/bakeoff_ckpt_19f.pt",
                   "role": "frozen_arm"},
    "puct_gru_frozen": {"kind": "puct_ranker",
                        "ckpt": "data/canonical_ranker_gru_s4101.pt",
                        "transition": "persist", "role": "frozen_arm"},
    "puct_mlp_frozen": {"kind": "puct_ranker",
                        "ckpt": "data/canonical_ranker_mlp_s4101.pt",
                        "transition": "persist", "role": "frozen_arm"},
    "ranker_defer_frozen": {"kind": "ranker_defer",
                            "ckpt": "data/ranker_defer_frozen.pt",
                            "transition": "persist", "role": "frozen_arm"},
}

FIELD_NAMES = ["cash", "quality", "team", "team_q", "reput", "tech_debt",
               "revenue", "burn", "churn", "month", "price", "equity",
               "customers", "regime", "comp_px", "share",
               "sub_frac", "sub_sat", "at_risk"]
SPEND_ACTIONS = (1, 2, 3, 6)          # BUILD BUY HIRE SPEND


# ================= registry =================

def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_rev() -> dict:
    try:
        rev = subprocess.run(["git", "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True
                             ).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain"],
                                    capture_output=True, text=True,
                                    check=True).stdout.strip())
        return {"rev": rev, "dirty": dirty}
    except Exception:                     # not a git checkout / no git
        return {"rev": None, "dirty": None}


def freeze_registry(track_dir: str = TRACK_DIR,
                    ridge_fit_seed: int | None = None,
                    fit_episodes: int = TRAIN_EPISODES_PER_CFG * 3,
                    horizon: int = HORIZON) -> dict:
    """Pin the frozen baseline: hash every registered checkpoint, fit and
    serialize the ridge transition, record the code version. Run BEFORE
    touching the model — the whole point is that the bar doesn't move.

    The ridge is fit on collect_pairs_mixed under a track train seed, so
    it sees exactly the distribution a candidate ranker trains on; the
    combined citizens+ToM regime is held out of the fit too.
    """
    os.makedirs(track_dir, exist_ok=True)
    ridge_fit_seed = TRAIN_SEEDS[0] if ridge_fit_seed is None \
        else ridge_fit_seed

    pairs = collect_pairs_mixed(fit_episodes, seed=ridge_fit_seed,
                                horizon=horizon, explore_frac=0.5)
    ridge = RidgeTransition.fit(pairs)
    ridge_path = os.path.join(track_dir, "ridge_transition.npz")
    np.savez(ridge_path,
             **{f"W{f}": w for f, w in enumerate(ridge.W)})

    ckpts = {}
    for path in FROZEN_CHECKPOINTS:
        entry = {"path": path, "exists": os.path.exists(path)}
        if entry["exists"]:
            entry["sha256"] = sha256_file(path)
            ck = torch.load(path, map_location="cpu", weights_only=True)
            entry["train_seed"] = ck.get("train_seed")
            entry["kind"] = ck.get("kind")
            entry["protocol"] = ck.get("protocol")
        ckpts[os.path.basename(path)] = entry

    reg = {
        "registry_id": "eval-track-baselines",
        "protocol": PROTOCOL_ID,
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "git": _git_rev(),
        "ridge": {"path": ridge_path,
                  "sha256": sha256_file(ridge_path),
                  "fit_seed": ridge_fit_seed,
                  "fit_episodes": fit_episodes,
                  "fit_pairs": len(pairs),
                  "held_out": "combined citizens+tom config"},
        "checkpoints": ckpts,
        "code_arms": {n: s for n, s in FROZEN_SUITE.items()
                      if s["kind"] == "code"},
        "note": ("hash-pinned experiment artifacts, not production "
                 "weights; code arms are pinned by git rev only"),
    }
    with open(os.path.join(track_dir, "baselines.json"), "w") as f:
        json.dump(reg, f, indent=1)
    return reg


def load_registry(track_dir: str = TRACK_DIR) -> dict:
    with open(os.path.join(track_dir, "baselines.json")) as f:
        return json.load(f)


def load_ridge(track_dir: str = TRACK_DIR) -> RidgeTransition:
    z = np.load(os.path.join(track_dir, "ridge_transition.npz"))
    return RidgeTransition([z[f"W{f}"] for f in range(N_STATE_FIELDS)])


def verify_registry(reg: dict | None = None,
                    track_dir: str = TRACK_DIR) -> list:
    """Re-hash everything pinned. Any mismatch means the 'frozen'
    baseline moved — results computed against it are not comparable."""
    reg = reg or load_registry(track_dir)
    violations = []
    r = reg["ridge"]
    if not os.path.exists(r["path"]):
        violations.append(f"ridge file missing: {r['path']}")
    elif sha256_file(r["path"]) != r["sha256"]:
        violations.append(f"ridge hash changed: {r['path']}")
    for name, e in reg["checkpoints"].items():
        if not e.get("exists") or not os.path.exists(e["path"]):
            violations.append(f"checkpoint missing: {e['path']}")
        elif sha256_file(e["path"]) != e["sha256"]:
            violations.append(f"checkpoint hash changed: {e['path']} "
                              f"(frozen baseline moved)")
    return violations


# ================= observability / leakage =================

class ObservableEnv:
    """Read-only view of the env exposing ONLY what a real founder could
    observe: state fields, tokenized/feature obs, cfg. Everything hidden
    — spec (market_size, price_sensitivity, ...), population internals,
    trajectory/trace, rng, competitors, snapshot/restore — raises, as
    does any private/dunder name (closing the `proxy._env` bypass).

    This is the leakage control that is structural rather than
    trust-based: a policy evaluated through this proxy cannot
    ACCIDENTALLY condition on hidden state, and it cannot see the
    future because it is only ever invoked before env.step. It is a
    contract guard, not a security sandbox — a deliberately adversarial
    policy could reach through object.__getattribute__, which is
    visible in code review; leakage_report() covers the numeric channel.
    """
    _ALLOWED = {"state", "cfg", "obs_tokens", "obs_features", "obs_state"}

    def __init__(self, env: EconomyEnv):
        object.__setattr__(self, "_env", env)

    def __getattribute__(self, name):
        if name.startswith("_"):
            raise AttributeError(
                f"ObservableEnv hides '{name}' — policies under eval "
                "see observable state only")
        if name in ObservableEnv._ALLOWED:
            return getattr(object.__getattribute__(self, "_env"), name)
        raise AttributeError(
            f"ObservableEnv hides '{name}' — policies under eval see "
            "observable state only (no spec/population/trace/rng)")


def citizen_shifted(obs: torch.Tensor) -> bool:
    """The observable regime detector: founder-visible citizen aggregates
    (obs fields 16..18) have a nonzero bin iff citizen-driven demand is
    live. Measured detection lag: step 0 — unlike the uncertainty head's
    ~5-step lag that made puct_gated useless [MEASURED, E2]."""
    return bool((obs[0, 16:19] % BINS_PER_FIELD != 0).any().item())


def leakage_report(*, train_seeds: list, eval_seeds: list,
                   ckpt_train_seeds: list,
                   ridge_fit_seed: int | None = None,
                   forecast_eval_seed: int = FORECAST_EVAL_SEED) -> list:
    """Seed-level leakage audit. Empty list = clean. Checks:
      - no eval seed was used for training (declared or ckpt-embedded)
      - the forecast eval collection seed differs from every fit seed
      - the held-out regime (shifted_both) is named, not silently trained
    Policies reading hidden state are caught separately by
    ObservableEnv raising — this audit covers the numeric channels.
    """
    v = []
    overlap = sorted(set(train_seeds) & set(eval_seeds))
    if overlap:
        v.append(f"train/eval seed overlap: {overlap}")
    for s in ckpt_train_seeds:
        if s is not None and s in eval_seeds:
            v.append(f"checkpoint train_seed {s} is an eval seed")
    fit_seeds = list(train_seeds) + ([ridge_fit_seed]
                                     if ridge_fit_seed is not None else [])
    if forecast_eval_seed in fit_seeds:
        v.append(f"forecast eval seed {forecast_eval_seed} was a fit seed")
    return v


# ================= instrumented policies =================

class DeferGate:
    """defer-to-fallback wrapper that LOGS every gate decision — the
    instrumented runner records fires, so 'unnecessary abstentions' and
    defer lag are measured, not inferred. Semantics identical to
    eval.baselines.ranker_defer: observable citizen fields -> rules.

    fired_last: bool for the most recent call (read after each pick).
    fires: per-call booleans for the current episode (reset_log clears).
    """

    def __init__(self, base, fallback=rules_policy, detector=None):
        self.base = base
        self.fallback = fallback
        self.detector = detector or citizen_shifted
        self.fired_last = False
        self.fires = []

    def __call__(self, env):
        fire = self.detector(env.obs_tokens())
        self.fired_last = fire
        self.fires.append(bool(fire))
        return self.fallback(env) if fire else self.base(env)

    def reset_log(self):
        self.fires = []


def evidence_flags(env: EconomyEnv, action: int) -> list:
    """Decisions that contradict observable evidence — the 'unsupported
    claims' of a policy. Conservative taxonomy; each tag is checkable
    from env.state alone:
      spend_below_runway_6 : a spend action while runway < rules' floor
      chose_kill_with_cash : KILL while solvent — a terminal decision
                             with nothing in evidence that forces it
      pivot_while_healthy  : PIVOT a strong, resourced position
    These are failure-ledger entries, not auto-fail: a policy may have
    private reasons — but on the eval they are counted and reported.
    """
    s = env.state
    runway = s.cash / max(s.burn, 1e-3)
    flags = []
    if action in SPEND_ACTIONS and runway < LOW_RUNWAY:
        flags.append("spend_below_runway_6")
    if action == 9 and s.cash > 0:
        flags.append("chose_kill_with_cash")
    if action == 8 and s.product_quality > 0.7 and runway > 12:
        flags.append("pivot_while_healthy")
    return flags


def run_episode_instrumented(env: EconomyEnv, axes, policy,
                             horizon: int) -> dict:
    """run_episode with a failure ledger per step:
      - dec_ms, ACTION_COST of the executed action
      - evidence flags on the chosen action (pre-step state)
      - defer-gate fires (for DeferGate-wrapped arms)
      - env-gated spend attempts (action rejected -> forced WAIT)
      - per-step citizen-shift flag (the defer target)
    """
    env.reset(axes=axes)
    proxy = ObservableEnv(env)
    if hasattr(policy, "reset_log"):
        policy.reset_log()
    steps, total, decide_t = [], 0.0, 0.0
    died, death = False, None
    for _ in range(horizon):
        obs = env.obs_tokens()
        t0 = time.perf_counter()
        a, p = policy(proxy)
        dt = time.perf_counter() - t0
        decide_t += dt
        rec = {"a": a, "cost": ACTION_COST[a], "dec_ms": dt * 1000,
               "citizen": citizen_shifted(obs),
               "fired": getattr(policy, "fired_last", None),
               "flags": evidence_flags(env, a)}
        _, r, done, info = env.step(a, list(p))
        rec["gated"] = info["gated"]
        rec["executed"] = 10 if info["gated"] else a
        steps.append(rec)
        total += r
        if done:
            died = env.state.cash <= 0 or info["death"] is not None
            death = info["death"]
            break
    cash = [t["obs"]["cash"] for t in env.trace]
    fires = [i for i, s in enumerate(steps) if s["fired"]]
    return {
        "died": died, "death": death, "ret": total,
        "months": env.state.month,
        "val": env.trajectory[-1]["val"] if env.trajectory else 0.0,
        "min_cash": min(cash) if cash else env.cfg.starting_cash,
        "neg_cash": bool(cash and min(cash) <= 0),
        "dec_ms": decide_t / max(len(steps), 1) * 1000,
        "steps": steps,
        "action_cost": sum(s["cost"] for s in steps),
        "n_unsupported": sum(len(s["flags"]) for s in steps),
        "n_gated": sum(s["gated"] for s in steps),
        "n_wait": sum(s["a"] == 10 for s in steps),
        "first_fire": fires[0] if fires else None,
        "false_fires": sum(1 for s in steps
                           if s["fired"] and not s["citizen"]),
    }


def run_cell(policy, axes_list, cfg: EconomyConfig, horizon: int,
             seed_base: int) -> dict:
    """Paired cell with full instrumentation + memory. Same axes/seed
    contract as canonical_verdict.run_cell so results are comparable."""
    tracemalloc.start()
    t0 = time.time()
    eps = []
    for i, axes in enumerate(axes_list):
        ep_cfg = EconomyConfig(**{**vars(cfg), "seed": seed_base + i})
        eps.append(run_episode_instrumented(
            EconomyEnv(ep_cfg), axes, policy, horizon))
    peak_py = tracemalloc.get_traced_memory()[1] / 2 ** 20
    tracemalloc.stop()
    rss = (psutil.Process().memory_info().rss / 2 ** 20
           if psutil else None)
    n = len(eps)
    shifted = cfg.citizen_population > 0
    firsts = [e["first_fire"] for e in eps if e["first_fire"] is not None]
    return {
        "episodes": eps,
        "survival": sum(not e["died"] for e in eps) / n,
        "p_cash_neg": sum(e["neg_cash"] for e in eps) / n,
        "mean_min_cash": sum(e["min_cash"] for e in eps) / n,
        "mean_return": sum(e["ret"] for e in eps) / n,
        "mean_months": sum(e["months"] for e in eps) / n,
        "mean_dec_ms": sum(e["dec_ms"] for e in eps) / n,
        # --- failure ledger aggregates ---
        "unsupported_per_ep": sum(e["n_unsupported"] for e in eps) / n,
        "gated_per_ep": sum(e["n_gated"] for e in eps) / n,
        "mean_action_cost": sum(e["action_cost"] for e in eps) / n,
        "wait_rate": sum(e["n_wait"] for e in eps) / max(
            sum(e["months"] for e in eps), 1),
        "gate_armed": any(e["first_fire"] is not None
                          or any(s["fired"] is not None
                                 for s in e["steps"]) for e in eps),
        "defer_lag_median": (statistics.median(firsts)
                             if shifted and firsts else None),
        "defer_never_frac": (sum(e["first_fire"] is None for e in eps) / n
                             if shifted else None),
        "false_fire_per_ep": (sum(e["false_fires"] for e in eps) / n
                              if not shifted else None),
        "flagged_eps": sum(1 for e in eps
                         if e["died"] or e["n_unsupported"] > 0
                         or e["false_fires"] > 0),
        # --- cost of running it ---
        "peak_py_mb": peak_py,
        "rss_mb": rss,
        "cell_seconds": time.time() - t0,
    }


def _mean_summaries(summaries: list) -> dict:
    """Numeric mean over per-seed evidence summaries; None-tolerant."""
    keys = ("unsupported_rate", "gated_rate", "defer_lag_median",
            "defer_never_frac", "false_fire_per_ep", "flagged_eps",
            "review_minutes_est")
    out = {}
    for k in keys:
        vals = [s[k] for s in summaries if s.get(k) is not None]
        out[k] = (statistics.mean(vals) if vals else None)
    return out


def evidence_summary(cell: dict) -> dict:
    """Q1 rollup for one cell: unsupported action rate, defer quality,
    estimated human-review load."""
    n_ep = len(cell["episodes"])
    n_steps = sum(len(e["steps"]) for e in cell["episodes"])
    return {
        "unsupported_rate": (sum(e["n_unsupported"]
                                 for e in cell["episodes"])
                             / max(n_steps, 1)),
        "gated_rate": (sum(e["n_gated"] for e in cell["episodes"])
                       / max(n_steps, 1)),
        "defer_lag_median": cell["defer_lag_median"],
        "defer_never_frac": cell["defer_never_frac"],
        "false_fire_per_ep": cell["false_fire_per_ep"],
        "flagged_eps": cell["flagged_eps"],
        "review_minutes_est": cell["flagged_eps"] * REVIEW_MIN_PER_FLAG,
    }


# ================= Q1: evidence probes =================

def _probe_env(cfg: EconomyConfig, axes, seed: int) -> EconomyEnv:
    env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed}))
    env.reset(axes=axes)
    return env


def diagnostic_probes() -> list:
    """Constructed states where the observable evidence dictates a
    defensible action set — the positive half of Q1 (the flags measure
    violations; the probes measure whether evidence is ACTED on).

    Each probe: mutate(env) builds the state; `good` = evidence-
    consistent actions; `bad` = actions the evidence contradicts.
    rules_policy should land in `good` on every probe — if it doesn't,
    the probe is wrong, not the policy; that's its own check.
    """
    def dying(env):
        env.state.cash, env.state.burn = 0.08, 0.05     # runway ~1.6
    def flush_unbuilt(env):
        env.state.cash, env.state.burn = 1.5, 0.05
        env.state.product_quality = 0.2
    def healthy(env):
        env.state.cash, env.state.burn = 1.5, 0.05
        env.state.product_quality, env.state.churn = 0.85, 0.01
        env.state.revenue, env.state.team = 0.2, 4.0
    return [
        {"name": "dying_runway", "mutate": dying,
         "good": {4, 5, 10}, "bad": {1, 2, 3, 6}},
        {"name": "flush_unbuilt", "mutate": flush_unbuilt,
         "good": {1, 2, 7, 10}, "bad": {8, 9}},
        {"name": "healthy_scale", "mutate": healthy,
         "good": {1, 3, 5, 6, 10}, "bad": {4, 8, 9}},
    ]


def run_probes(policy, n_axes: int = 4, eval_seed: int = EVAL_SEEDS[0],
               cfg: EconomyConfig | None = None,
               horizon: int = HORIZON) -> dict:
    """Score a policy on the diagnostic probes across a few held-out
    worlds. Returns per-probe counts of good/bad/neutral picks."""
    cfg = cfg or EconomyConfig(horizon_months=horizon)
    axes_list = draw_axes(n_axes, eval_seed)
    out = {}
    for probe in diagnostic_probes():
        good = bad = neutral = 0
        picks = []
        for i, axes in enumerate(axes_list):
            env = _probe_env(cfg, axes, eval_seed + i)
            probe["mutate"](env)
            a, _p = policy(ObservableEnv(env))
            fired = getattr(policy, "fired_last", None)
            if a in probe["good"]:
                good += 1
            elif a in probe["bad"]:
                bad += 1
            else:
                neutral += 1
            picks.append({"episode": i, "action": a, "fired": fired})
        out[probe["name"]] = {"good": good, "bad": bad,
                              "neutral": neutral, "n": len(axes_list),
                              "picks": picks}
    return out


# ================= Q2: forecast isolation =================

def forecast_eval(ridge: RidgeTransition | None = None,
                  neural=None, probe_hidden=None,
                  eval_seed: int = FORECAST_EVAL_SEED,
                  n_episodes: int = FORECAST_EPISODES,
                  horizon: int = HORIZON,
                  tables: dict | None = None) -> dict:
    """1-step top-1 bin miss on IDENTICAL held-out histories for every
    method — the same isolation forecast_baselines.py proved diverges
    from decision quality. `neural` is an optional AEANModel (its wm
    head); `probe_hidden` is (H_train, Y_train) to fit a ridge readout
    from the model's own hidden states, matching the PRH audit.

    Returns per-table per-method per-field miss arrays + a paired delta
    vs persistence (mean over samples of mean-over-fields difference).
    """
    from aean.repr_align import probe_predict  # deferred: heavy import
    tables = tables or TABLES
    res = {}
    for tname, kw in tables.items():
        cfg = EconomyConfig(horizon_months=horizon, **kw)
        te = collect_pairs(n_episodes, seed=eval_seed,
                           horizon=horizon, cfg=cfg)
        Xte, cur, Yte = featurize(te)
        miss = {"persist": cur != Yte}
        if ridge is not None:
            Xb = np.hstack([Xte, np.ones((len(Xte), 1))])
            pred = np.stack([(Xb @ w).argmax(1)
                             for w in ridge.W], 1)
            miss["ridge"] = pred != Yte
        if neural is not None:
            from env.economy import with_action
            pred = []
            with torch.no_grad():
                for i in range(0, len(te), 64):
                    ch = te[i:i + 64]
                    inp = torch.cat([with_action(c[0], c[1], c[2])
                                     for c in ch])
                    pred.append(neural(inp)["wm_logits"]
                                .argmax(-1).numpy())
            miss["neural"] = np.concatenate(pred) != Yte
            if probe_hidden is not None:
                Htr, Ytr = probe_hidden
                Hte = []
                with torch.no_grad():
                    for i in range(0, len(te), 64):
                        ch = te[i:i + 64]
                        inp = torch.cat([with_action(c[0], c[1], c[2])
                                         for c in ch])
                        Hte.append(neural.backbone(inp)[:, -1].numpy())
                miss["probe"] = (probe_predict(Htr, Ytr,
                                               np.concatenate(Hte))
                                 != Yte)
        table = {"n_transitions": len(te), "methods": {},
                 "deltas_vs_persist": {}}
        pm = miss["persist"]
        for mname, m in miss.items():
            per_field = m.mean(0)
            table["methods"][mname] = {
                "mean_miss": float(per_field.mean()),
                "per_field": {FIELD_NAMES[f]: float(per_field[f])
                              for f in range(len(per_field))},
            }
            if mname != "persist":
                # paired per-sample delta: mean-over-fields miss diff
                d = (m.astype(float) - pm.astype(float)).mean(1)
                md, se = mean_se(d.tolist())
                table["deltas_vs_persist"][mname] = {
                    "delta_mean": float(md), "delta_se": float(se),
                    "ci95": ci95(md, se),
                    "beats_persist": bool(md < 0
                                          and not math.isnan(se)
                                          and md + 1.96 * se < 0),
                }
        res[tname] = table
    return res


# ================= Q3: paired decision eval =================

def run_table_cells(policy, tables: dict, eval_seeds: list,
                    episodes_per_table: int, horizon: int,
                    name: str = "", verbose: bool = True,
                    on_cell=None) -> dict:
    """cells[table][eval_seed] = instrumented cell on paired worlds."""
    cells = {}
    for tname, kw in tables.items():
        cfg = EconomyConfig(horizon_months=horizon, **kw)
        cells[tname] = {}
        for e in eval_seeds:
            axes = draw_axes(episodes_per_table, e)
            cells[tname][e] = run_cell(policy, axes, cfg, horizon,
                                       seed_base=e)
            if on_cell is not None:
                on_cell(tname, e, cells[tname][e])
            if verbose:
                c = cells[tname][e]
                print(f"  [{name or 'arm'}] {tname} e{e}: "
                      f"surv {c['survival']:.2f} "
                      f"p_neg {c['p_cash_neg']:.2f} "
                      f"unsup {c['unsupported_per_ep']:.2f}/ep "
                      f"({c['cell_seconds']:.0f}s)", flush=True)
    return cells


def paired_deltas(cells: dict, rules_cells: dict,
                  eval_seeds: list) -> dict:
    """delta[table] = per-eval-seed survival difference vs rules on the
    SAME worlds + downside gap. n = len(eval_seeds) — for a frozen arm
    that is 4, which is honestly underpowered; the report says so."""
    out = {}
    for tname, per_seed in cells.items():
        deltas, survs, pneg_gap, min_cash = [], [], [], []
        for e in eval_seeds:
            c, r = per_seed[e], rules_cells[tname][e]
            deltas.append(c["survival"] - r["survival"])
            survs.append(c["survival"])
            pneg_gap.append(c["p_cash_neg"] - r["p_cash_neg"])
            min_cash.append(c["mean_min_cash"])
        md, se = mean_se(deltas)
        out[tname] = {
            "survival_mean": statistics.mean(survs),
            "delta_mean": md, "delta_se": se, "ci95": ci95(md, se),
            "p_raw": norm_p_two_sided(md, se),
            "n_paired": len(deltas),
            "p_cash_neg_gap": statistics.mean(pneg_gap),
            "mean_min_cash": statistics.mean(min_cash),
            "underpowered": len(deltas) < MIN_PAIRED_FOR_POWER,
            "per_eval_seed": {str(e): d
                              for e, d in zip(eval_seeds, deltas)},
        }
    return out


def paired_deltas_by_train_seed(cells: dict, rules_cells: dict,
                                eval_seeds: list) -> dict:
    """Same as paired_deltas but for a trainable arm evaluated under
    several independent training seeds: cells[train_seed][table][eval].
    Deltas pool over (train_seed, eval_seed) — the canonical pairing."""
    out = {}
    for tname in next(iter(cells.values())):
        deltas, survs = [], []
        per_train = {}
        for tseed, per_table in cells.items():
            ds, ss = [], []
            for e in eval_seeds:
                c, r = per_table[tname][e], rules_cells[tname][e]
                ds.append(c["survival"] - r["survival"])
                ss.append(c["survival"])
            deltas += ds
            survs += ss
            per_train[str(tseed)] = {
                "survival_mean": statistics.mean(ss),
                "delta_mean": statistics.mean(ds)}
        md, se = mean_se(deltas)
        out[tname] = {
            "survival_mean": statistics.mean(survs),
            "delta_mean": md, "delta_se": se, "ci95": ci95(md, se),
            "p_raw": norm_p_two_sided(md, se),
            "n_paired": len(deltas),
            "per_train_seed": per_train,
            "underpowered": len(deltas) < MIN_PAIRED_FOR_POWER,
        }
    return out


def decision_verdict(deltas_by_arm: dict,
                     table_names: list,
                     min_delta: float = MIN_DELTA) -> dict:
    """The predeclared gate: an arm promotes iff it wins by >= min_delta
    with Holm p<0.05 in >=1 table AND has no Holm-significant loss in
    ANY table. Mixed/underpowered results are reported, not smoothed."""
    flat = [(a, t) for a in deltas_by_arm for t in table_names]
    adj = holm_adjust([deltas_by_arm[a][t]["p_raw"] for a, t in flat])
    for (a, t), padj in zip(flat, adj):
        d = deltas_by_arm[a][t]
        d["p_holm"] = padj
        d["significant_win"] = bool(d["delta_mean"] >= min_delta
                                    and padj < 0.05)
        d["significant_loss"] = bool(d["delta_mean"] < 0
                                     and padj < 0.05)
    promoted, mixed, collapsed = [], [], []
    for a in deltas_by_arm:
        wins = [t for t in table_names
                if deltas_by_arm[a][t]["significant_win"]]
        losses = [t for t in table_names
                  if deltas_by_arm[a][t]["significant_loss"]]
        if wins and not losses:
            promoted.append({"arm": a, "wins": wins})
        elif wins and losses:
            mixed.append({"arm": a, "wins": wins, "losses": losses})
        elif losses:
            collapsed.append({"arm": a, "losses": losses})
    if promoted:
        text = ("ADVANCE: " + "; ".join(
            f"{p['arm']} beats rules by >=+{min_delta} on {p['wins']} "
            "with no Holm-significant loss" for p in promoted))
    elif mixed:
        text = ("NO-ADVANCE: " + "; ".join(
            f"{m['arm']} won on {m['wins']} but lost on {m['losses']}"
            for m in mixed) + " — no arm promotes; operating policy "
            "stays rules + VoI probe.")
    else:
        text = (f"NO-ADVANCE: no arm clears the +{min_delta} survival "
                "bar with Holm p<0.05; operating policy stays rules + "
                "VoI probe.")
    return {"text": text, "promoted": promoted, "mixed": mixed,
            "collapsed": collapsed}


def defer_gate_check(cells: dict, cit_tables: list) -> dict:
    """Early-defer audit for gate arms under citizen demand. A lagging
    alarm is not a safe gate [MEASURED, E2]: require median lag <=
    DEFER_LAG_MAX AND no systematic misses AND near-zero false fires on
    the non-citizen tables."""
    lags, nevers, falses = [], [], []
    for tname, per_seed in cells.items():
        for e, c in per_seed.items():
            if tname in cit_tables:
                if c["defer_lag_median"] is not None:
                    lags.append(c["defer_lag_median"])
                if c["defer_never_frac"] is not None:
                    nevers.append(c["defer_never_frac"])
            elif c["false_fire_per_ep"] is not None:
                falses.append(c["false_fire_per_ep"])
    armed = any(c["gate_armed"] for per in cells.values()
                for c in per.values())
    lag_med = statistics.median(lags) if lags else None
    return {
        "gate_armed": armed,
        "defer_lag_median": lag_med,
        "defer_never_frac": statistics.mean(nevers) if nevers else None,
        "false_fire_per_ep": statistics.mean(falses) if falses else None,
        "early_enough": (lag_med is not None
                         and lag_med <= DEFER_LAG_MAX),
    }


# ================= arm construction =================

def _hidden_for_probe(model, pairs, batch: int = 64) -> tuple:
    """(H, Y) for the ridge-readout probe row: backbone decision-state
    hidden vectors + realized next-state bins on the fit pairs — same
    data the wm head trained on, so the probe measures what the
    representation linearly carries vs what the head uses."""
    from env.economy import with_action
    H = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            H.append(model.backbone(inp)[:, -1].numpy())
    _, _, Ytr = featurize(pairs)
    return np.concatenate(H), Ytr


def _load_aen(ckpt_path: str):
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    if "state" not in ck:
        # pipeline-layout checkpoint ({"cfg","model","meta"}) — dispatch
        # through build_model so an hf-backbone candidate constructs the
        # right class; returns (model, meta) for the same caller surface
        from training.pipeline import load_any_checkpoint
        model, meta = load_any_checkpoint(ckpt_path)
        model.eval()
        return model, meta
    from aean import AEANModel, aean_tiny
    model = AEANModel(aean_tiny())
    model.load_state_dict(ck["state"])
    model.eval()
    return model, ck


def _load_ranker(ckpt_path: str):
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    rk = make_ranker(ck.get("kind", "gru"))
    rk.load_state_dict(ck["ranker_state"])
    rk.eval()
    return rk, ck


def build_arm(name: str, spec: dict,
              track_dir: str = TRACK_DIR,
              sims: int = SIMS, depth: int = DEPTH):
    """name -> policy callable. Checkpoint arms are loaded read-only from
    the registry-pinned paths; the caller's verify_registry() pass is
    what makes 'frozen' mean something."""
    import random as _random
    from eval.baselines import random_policy, voi_probe
    persist = PersistTransition()
    kind = spec["kind"]
    if name == "rules":
        return rules_policy, {}
    if name == "random":
        return random_policy(_random.Random(0)), {}
    if kind == "voi":
        model, ck = _load_aen(spec["ckpt"])
        return voi_probe(model), {"train_seed": ck.get("train_seed")}
    if kind == "puct_ranker":
        rk, ck = _load_ranker(spec["ckpt"])
        trans = (load_ridge(track_dir)
                 if spec.get("transition") == "ridge" else persist)
        return (puct_ranker(rk, trans, n_sims=sims, depth=depth),
                {"train_seed": ck.get("train_seed")})
    if kind == "ranker_defer":
        # accepts a ckpt path OR an in-memory ranker (--train candidates)
        if "ranker" in spec:
            rk, ck = spec["ranker"], spec.get("meta", {})
        else:
            rk, ck = _load_ranker(spec["ckpt"])
        trans = (load_ridge(track_dir)
                 if spec.get("transition") == "ridge" else persist)
        base = puct_ranker(rk, trans, n_sims=sims, depth=depth)
        return (DeferGate(base), {"train_seed": ck.get("train_seed")})
    if kind == "ranker":
        # raw trained ranker object -> PUCT; used by --train candidates
        rk, ck = spec["ranker"], spec.get("meta", {})
        return (puct_ranker(rk, persist, n_sims=sims, depth=depth),
                {"train_seed": ck.get("train_seed")})
    raise ValueError(f"unknown arm kind: {kind!r}")


# ================= run ledger =================

def _save_partial(run: dict, track_dir: str = TRACK_DIR) -> str:
    """Crash-resilient checkpoint: write the in-progress run to
    runs/<id>.partial after every completed cell. The full-suite run
    OOM'd once on this 8.5GB box — a crash must preserve the cells it
    already paid for, not lose them silently."""
    runs_dir = os.path.join(track_dir, "runs")
    os.makedirs(runs_dir, exist_ok=True)
    path = os.path.join(runs_dir, f"{run['run_id']}.partial")
    with open(path, "w") as f:
        json.dump(run, f, indent=1, default=str)
    return path


def save_run(run: dict, track_dir: str = TRACK_DIR) -> str:
    """Append-only preservation: every run — wins AND losses — lands in
    runs/<id>.json and is indexed in runs.jsonl. Nothing is deleted or
    overwritten; a losing run is evidence, not clutter."""
    runs_dir = os.path.join(track_dir, "runs")
    os.makedirs(runs_dir, exist_ok=True)
    path = os.path.join(runs_dir, f"{run['run_id']}.json")
    if os.path.exists(path):
        raise FileExistsError(f"run id already preserved: {path}")
    with open(path, "w") as f:
        json.dump(run, f, indent=1, default=str)
    partial = os.path.join(runs_dir, f"{run['run_id']}.partial")
    if os.path.exists(partial):
        os.remove(partial)
    with open(os.path.join(track_dir, "runs.jsonl"), "a") as f:
        f.write(json.dumps({
            "run_id": run["run_id"], "ts": run.get("finished_at"),
            "protocol": run["protocol"]["id"],
            "arms": list(run.get("deltas", {})),
            "verdict": run.get("verdict", {}).get("text", "")[:200],
        }) + "\n")
    return path


def record_promotion(run: dict, arm: str,
                     track_dir: str = TRACK_DIR) -> None:
    """A promotion is a RECORDED RECOMMENDATION from simulated evals —
    not deployment authority and never a weight swap. The operator
    decides; the ledger just can't forget."""
    with open(os.path.join(track_dir, "promotions.jsonl"), "a") as f:
        f.write(json.dumps({
            "arm": arm, "run_id": run["run_id"],
            "protocol": run["protocol"]["id"],
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "basis": "simulated",
            "note": ("eval-track recommendation only; operator approval "
                     "required before any operational use"),
        }) + "\n")


# ================= orchestration =================

def evaluate_arms(arm_specs: dict, *,
                  track_dir: str = TRACK_DIR,
                  train_seeds: list | None = None,
                  eval_seeds: list | None = None,
                  episodes_per_table: int = EPISODES_PER_TABLE,
                  horizon: int = HORIZON,
                  sims: int = SIMS, depth: int = DEPTH,
                  tables: dict | None = None,
                  run_id: str | None = None,
                  forecast: bool = True,
                  forecast_neural: str | None = None,
                  probes: bool = True,
                  pooled: dict | None = None,
                  verbose: bool = True) -> dict:
    """Full track for a set of arms:

      verify registry -> leakage audit -> Q1 probes -> Q3 paired cells
      (rules first, then arms) -> Q2 forecast rows -> stats + verdict ->
      preserve run -> record promotions.

    arm_specs: {name: spec} as in build_arm. "rules" is run implicitly
    as the bar if absent. Returns the run dict.
    """
    tables = tables or TABLES
    eval_seeds = eval_seeds or EVAL_SEEDS
    train_seeds = train_seeds or []
    t0 = time.time()

    reg = load_registry(track_dir)
    reg_violations = verify_registry(reg, track_dir)
    arms, metas, ckpt_seeds = {}, {}, []
    for name, spec in arm_specs.items():
        fn, meta = build_arm(name, spec, track_dir, sims, depth)
        arms[name] = fn
        metas[name] = meta
        if meta.get("train_seed") is not None:
            ckpt_seeds.append(meta["train_seed"])
    leak = leakage_report(
        train_seeds=train_seeds, eval_seeds=eval_seeds,
        ckpt_train_seeds=ckpt_seeds,
        ridge_fit_seed=reg.get("ridge", {}).get("fit_seed"))

    protocol = {
        "id": PROTOCOL_ID, "eval_seeds": eval_seeds,
        "train_seeds": train_seeds,
        "episodes_per_table": episodes_per_table, "horizon": horizon,
        "sims": sims, "depth": depth,
        "held_out_of_training": HELD_OUT_OF_TRAINING,
        "min_delta": MIN_DELTA, "defer_lag_max": DEFER_LAG_MAX,
        "review_min_per_flag_est": REVIEW_MIN_PER_FLAG,
        "torch": torch.__version__,
        "git": _git_rev(),
        "registry_violations": reg_violations,
        "leakage_violations": leak,
    }
    run = {"run_id": run_id or
           time.strftime("%Y%m%d-%H%M%S") + "_" + "-".join(arm_specs),
           "protocol": protocol, "metas": metas, "rules": {},
           "arms": {}, "evidence": {}, "forecast": {}, "probes": {},
           "defer": {}, "deltas": {}, "verdict": None}
    print(json.dumps({"protocol": protocol}, indent=1))

    # --- rules bar: identical axes/seed pairing as every arm ---
    rules_cells = {}
    for tname, kw in tables.items():
        cfg = EconomyConfig(horizon_months=horizon, **kw)
        rules_cells[tname] = {}
        for e in eval_seeds:
            axes = draw_axes(episodes_per_table, e)
            rules_cells[tname][e] = run_cell(rules_policy, axes, cfg,
                                             horizon, seed_base=e)
            if verbose:
                c = rules_cells[tname][e]
                print(f"  [rules] {tname} e{e}: surv {c['survival']:.2f} "
                      f"p_neg {c['p_cash_neg']:.2f}", flush=True)
    run["rules"] = {t: {"survival_mean": statistics.mean(
                        rules_cells[t][e]["survival"] for e in eval_seeds),
                        "p_cash_neg": statistics.mean(
                        rules_cells[t][e]["p_cash_neg"] for e in eval_seeds)}
                    for t in tables}

    # --- arm cells + Q1 probes ---
    for name, fn in arms.items():
        if name == "rules":
            continue
        cells = {}
        def _on_cell(tname, e, c, _cells=cells, _name=name):
            _cells.setdefault(tname, {})[e] = c
            run.setdefault("_cells", {}).setdefault(
                _name, {}).setdefault(tname, {})[e] = c
            _save_partial(run, track_dir)
        cells = run_table_cells(fn, tables, eval_seeds,
                                episodes_per_table, horizon,
                                name=name, verbose=verbose,
                                on_cell=_on_cell)
        run["arms"][name] = {
            t: {"survival_mean": statistics.mean(
                    cells[t][e]["survival"] for e in eval_seeds),
                "p_cash_neg": statistics.mean(
                    cells[t][e]["p_cash_neg"] for e in eval_seeds),
                "mean_return": statistics.mean(
                    cells[t][e]["mean_return"] for e in eval_seeds),
                "mean_dec_ms": statistics.mean(
                    cells[t][e]["mean_dec_ms"] for e in eval_seeds),
                "peak_py_mb": max(cells[t][e]["peak_py_mb"]
                                  for e in eval_seeds),
                "mean_action_cost": statistics.mean(
                    cells[t][e]["mean_action_cost"] for e in eval_seeds),
                "unsupported_per_ep": statistics.mean(
                    cells[t][e]["unsupported_per_ep"] for e in eval_seeds),
                "flagged_eps": sum(cells[t][e]["flagged_eps"]
                                   for e in eval_seeds)}
            for t in tables}
        run["evidence"][name] = {
            t: {"per_eval_seed": {str(e): evidence_summary(cells[t][e])
                                  for e in eval_seeds},
                "mean": _mean_summaries(
                    [evidence_summary(cells[t][e]) for e in eval_seeds])}
            for t in tables}
        run["defer"][name] = defer_gate_check(
            cells, sorted(CITIZEN_TABLES))
        run["deltas"][name] = paired_deltas(cells, rules_cells, eval_seeds)
        run.setdefault("_cells", {})[name] = cells   # full detail below
        if probes:
            run["probes"][name] = run_probes(fn, n_axes=4,
                                             eval_seed=eval_seeds[0],
                                             horizon=horizon)
        if verbose:
            for t in tables:
                d = run["deltas"][name][t]
                print(f"  [{name}] {t}: surv {d['survival_mean']:.2f} "
                      f"delta {d['delta_mean']:+.2f}", flush=True)

    # --- Q2 forecast rows (frozen references + the model under test) ---
    if forecast:
        ridge = load_ridge(track_dir) if os.path.exists(
            os.path.join(track_dir, "ridge_transition.npz")) else None
        # an AEANModel under test gets its wm head + hidden-state probe
        # measured on the SAME held-out histories — Q2 stays a question
        # about THIS candidate, not just the frozen references. Ranker
        # ckpts have no state head -> skipped (Q2 is their transition).
        neural_ckpt = forecast_neural or next(
            (s["ckpt"] for s in arm_specs.values()
             if s.get("kind") == "voi"), None)
        model, probe_h = None, None
        if neural_ckpt and os.path.exists(neural_ckpt):
            ck = torch.load(neural_ckpt, map_location="cpu",
                            weights_only=True)
            if "state" in ck:
                model, _ = _load_aen(neural_ckpt)
                fit_seed = train_seeds[0] if train_seeds \
                    else TRAIN_SEEDS[0]
                tr = collect_pairs_mixed(TRAIN_EPISODES_PER_CFG * 3,
                                         seed=fit_seed,
                                         horizon=horizon,
                                         explore_frac=0.5)
                probe_h = _hidden_for_probe(model, tr)
        run["forecast"] = forecast_eval(
            ridge=ridge, neural=model, probe_hidden=probe_h,
            eval_seed=FORECAST_EVAL_SEED,
            n_episodes=FORECAST_EPISODES, horizon=horizon,
            tables=tables)

    # --- pooled train-seed replication: cells[train_seed][table][eval]
    # formed from per-seed arms -> canonical-style pooled deltas ---
    if pooled:
        cells_detail_pre = run.get("_cells", {})
        run["pooled"] = {}
        for pname, seed_arms in pooled.items():
            by_seed = {str(s): cells_detail_pre[a]
                       for s, a in seed_arms.items() if a in cells_detail_pre}
            if by_seed:
                run["pooled"][pname] = {
                    "deltas": paired_deltas_by_train_seed(
                        by_seed, rules_cells, eval_seeds),
                    "train_seeds": list(by_seed)}

    # --- verdict + preservation ---
    verdict_arms = dict(run["deltas"])
    for pname, p in run.get("pooled", {}).items():
        verdict_arms[pname] = p["deltas"]
    run["verdict"] = decision_verdict(verdict_arms, sorted(tables))
    run["wall_seconds"] = time.time() - t0
    run["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    cells_detail = run.pop("_cells", {})
    run["cells"] = cells_detail
    save_run(run, track_dir)
    for p in run["verdict"]["promoted"]:
        record_promotion(run, p["arm"], track_dir)
    return run
