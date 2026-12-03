"""Run from the pinned SCLA source root. Writes JSON to stdout."""
import copy
import functools
import hashlib
import json
import math
import platform
import subprocess
import sys

import torch

from aean.planner import persist_step, puct_plan
from belief import PersistTransition
from env.economy import EconomyConfig, EconomyEnv
from env.trace import action_grid
from eval.baselines import puct_ranker_cont, puct_ranker_cont_unc
from ops.unified_core import K3LoopTransition
from scripts.cea01_critical_state_diag import build_probes
from aean.ranker import make_ranker


def traced_plan(*args, **kwargs):
    captured = {}

    def profile(frame, event, arg):
        if event == "return" and frame.f_code is puct_plan.__code__:
            captured.update(frame.f_locals.get("visits", {}))

    previous = sys.getprofile()
    sys.setprofile(profile)
    try:
        result = puct_plan(*args, **kwargs)
    finally:
        sys.setprofile(previous)
    return {
        "payload": [result.action_idx, result.params],
        "visits": list(captured.values()),
        "scores": [s if math.isfinite(s) else None for s in result.scores],
        "deferred": result.escalate,
        "reason": result.escalate_reason,
    }


class Ranker:
    def __call__(self, obs):
        return {
            "action_logits": torch.zeros(1, 11),
            "belief_mean": torch.zeros(1, 1),
            "belief_logvar": torch.zeros(1, 1),
            "uncertainty": torch.tensor(0.0),
            "value": torch.tensor(0.0),
        }


def controlled():
    env = EconomyEnv(EconomyConfig(seed=600))
    env.reset()
    obs = env.obs_features()
    menu = [(1, [0.1, 0, 0, 0]), (1, [0.25, 0, 0, 0]),
            (10, [0, 0, 0, 0]), (10, [0.1, 0, 0, 0])]

    def loss(model, state, action, params):
        return state.clone(), None, True, torch.tensor(-1.0)

    cases = [traced_plan(Ranker(), obs, options, n_sims=1, depth=1,
                         step_fn=loss) for options in (menu, menu[::-1])]

    def zero(model, state, action, params):
        return state.clone(), None, False, torch.tensor(0.0)

    ties = [traced_plan(Ranker(), obs, options, n_sims=2, depth=1,
                        step_fn=zero) for options in (menu[:2], menu[:2][::-1])]
    assert all(row["visits"] == [1, 0, 0, 0] and row["scores"][0] == -1.95
               and row["deferred"] for row in cases)
    assert cases[0]["payload"] == [1, [0.25, 0, 0, 0]]
    assert cases[1]["payload"] == [10, [0, 0, 0, 0]]
    assert ties[0]["visits"] == ties[1]["visits"] == [1, 1]
    assert ties[0]["payload"][0] == ties[1]["payload"][0]
    assert ties[0]["payload"][1] != ties[1]["payload"][1]

    draws = {}
    for memo in (False, True):
        generator = torch.Generator().manual_seed(7)
        samples = []

        def sample(model, state, action, params):
            reward = torch.rand((), generator=generator)
            samples.append(reward.item())
            return state.clone(), None, False, reward

        row = traced_plan(Ranker(), obs, menu[:1], n_sims=4, depth=1,
                          step_fn=sample, memo_edges=memo)
        draws[str(memo)] = {**row, "draws": samples}
    assert len(draws["True"]["draws"]) == 1
    assert len(draws["False"]["draws"]) == 4

    model = Ranker()
    grid = action_grid(env)
    rejected = traced_plan(model, obs, grid, n_sims=1, depth=1,
                           step_fn=functools.partial(
                               persist_step, transition=PersistTransition()))
    forwarded = [
        list(factory(model, PersistTransition(), n_sims=1, depth=1)(env))
        for factory in (puct_ranker_cont, puct_ranker_cont_unc)
    ]
    assert rejected["deferred"] and sum(rejected["visits"]) == 0
    assert all(payload == rejected["payload"] for payload in forwarded)
    terminal = EconomyEnv(EconomyConfig(seed=600, horizon_months=1))
    terminal.reset()
    _, reward, done, info = terminal.step(10, [0.0] * 4)
    assert done and terminal.state.cash > 0
    return {"terminal_oracle": {"cash": terminal.state.cash, "done": done,
                                "death": info["death"], "reward": reward,
                                "scan_score": reward - 0.95,
                                "zero_terminal_bootstrap_score": reward},
            "unvisited": cases, "ties": ties, "stochastic": draws,
            "deferred_plan": rejected, "wrappers_forward": forwarded}


def optimizer_fixture():
    model = K3LoopTransition(19, 11)
    g = torch.Generator().manual_seed(21)
    obs = torch.rand(18, 19, generator=g)
    samples = []
    for i in range(16):
        samples.append((obs[i:i+1], i % 11, [0.1, 0, 0, 0],
                        0.0, (i + 1) % 8 == 0, obs[i+1:i+2]))
    rows = {}
    for method in ("train_pairs", "train_pairs_unrolled"):
        trials, states = [], []
        for seed in (7, 7, 8):
            candidate = copy.deepcopy(model)
            rng = torch.get_rng_state().clone()
            loss = getattr(candidate, method)(samples, epochs=1, batch=4,
                                              seed=seed)
            state = list(candidate.state_dict().values())
            states.append(state)
            trials.append({"seed": seed, "loss": float(loss),
                           "steps": candidate.last_train_steps_ok,
                           "coverage": candidate.last_train_coverage,
                           "finite": all(t.isfinite().all().item() for t in state),
                           "global_rng_unchanged": torch.equal(rng, torch.get_rng_state())})
        bad = list(samples)
        bad[0] = (*bad[0][:-1], torch.full_like(samples[0][-1], float("inf")))
        candidate = copy.deepcopy(model)
        try:
            getattr(candidate, method)(bad, epochs=1, batch=4, seed=7)
            rejection = None
        except (ValueError, RuntimeError) as error:
            rejection = str(error)
        mutation = any(not torch.equal(a, b) for a, b in
                       zip(model.state_dict().values(), candidate.state_dict().values()))
        identical = all(torch.equal(a, b) for a, b in zip(states[0], states[1]))
        different = any(not torch.equal(a, b) for a, b in zip(states[0], states[2]))
        rows[method] = {"runs": trials, "same_seed_bitwise": identical,
                        "different_seed_changes_weights": different,
                        "infinite_target_rejection": rejection,
                        "bad_input_mutates_weights": mutation}
    independent = [(s[0], s[1], s[2], s[3], s[4], s[-1] * 0.5) for s in samples]
    outcomes = []
    for _ in range(2):
        candidate = copy.deepcopy(model)
        before = torch.get_rng_state().clone()
        candidate.train_pairs_unrolled(independent, epochs=1, batch=4, seed=7)
        outcomes.append((candidate, torch.equal(before, torch.get_rng_state())))
    rows["unrolled_no_chains"] = {
        "requested_seed": 7,
        "recorded_seeds": [c.last_train_seed for c, _ in outcomes],
        "global_rng_unchanged": [unchanged for _, unchanged in outcomes],
        "same_seed_bitwise": all(torch.equal(a, b) for a, b in zip(
            outcomes[0][0].state_dict().values(), outcomes[1][0].state_dict().values())),
    }
    for p in model.parameters():
        assert p.isfinite().all()
    return rows


def six_state():
    artifact = "data/frozen_artifact_v1.pt"
    digest = hashlib.sha256(open(artifact, "rb").read()).hexdigest()
    ranker = make_ranker("cont")
    neural = K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=2, hist_k=5)
    weights = torch.load(artifact, map_location="cpu", weights_only=True)
    missing, unexpected = neural.load_state_dict(weights["transition"], strict=False)
    assert set(missing) == {
        "loop_block_citizen.0.weight", "loop_block_citizen.0.bias",
        "loop_block_citizen.2.weight", "loop_block_citizen.2.bias",
        "var_head.weight", "var_head.bias",
    } and not unexpected
    ranker.load_state_dict(weights["ranker"])
    neural.eval()
    ranker.eval()
    neural.sampled_imagination = False
    neural.hard_loop_routing = False
    neural.hard_regime_routing = False
    rows = []
    all_probes = build_probes()
    for stratum in ("ordinary", "shifted", "crisis"):
        for pr in [p for p in all_probes if p["stratum"] == stratum][:2]:
            env = EconomyEnv(EconomyConfig(seed=pr["seed"],
                                           citizen_population=64 if stratum == "shifted" else 0))
            legacy = EconomyEnv(EconomyConfig(seed=pr["seed"]))
            env.restore(pr["snap"])
            legacy.restore(pr["snap"])
            grid = action_grid(env)
            row = {"seed": pr["seed"], "stratum": stratum, "grid": grid,
                   "restored_config_population": legacy.cfg.citizen_population,
                   "source_config_population": env.cfg.citizen_population,
                   "restored_population_object": legacy.population is not None,
                   "token_root_equal_under_restore": torch.equal(env.obs_tokens(), legacy.obs_tokens()),
                   "cells": {}, "oracle": []}
            for view, root in (("tokens", env.obs_tokens()), ("continuous", env.obs_features())):
                for budget in (8, 32):
                    for depth in (1, 2, 4):
                        arms = {}
                        for name, transition in (("neural", neural),
                                                 ("persist", PersistTransition())):
                            arms[name] = traced_plan(
                                ranker, root, grid, n_sims=budget, depth=depth,
                                step_fn=functools.partial(persist_step, transition=transition),
                                memo_edges=True)
                        row["cells"][f"{view}_s{budget}_d{depth}"] = arms
            for a, params in grid:
                measurements = []
                for target in (env, legacy):
                    target.restore(pr["snap"])
                    _, reward, done, info = target.step(a, list(params))
                    with torch.inference_mode():
                        leaf = -1.0 if done else ranker(target.obs_tokens())["value"].item()
                    measurements.append({"reward": reward, "done": done,
                                         "gated": info["gated"], "leaf": leaf,
                                         "score": reward + .95 * leaf,
                                         "realized_action": target.trace[-1]["action"]})
                row["oracle"].append({"payload": [a, params],
                                      "source": measurements[0], "legacy": measurements[1]})
            rows.append(row)
    return {"artifact_sha256": digest, "inactive_missing_weights": missing, "rows": rows}


if __name__ == "__main__":
    torch.set_num_threads(1)
    torch.manual_seed(171)
    results = {"commit": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True).strip(),
        "python": platform.python_version(), "torch": torch.__version__,
        "controlled": controlled(), "seeded_fixture": optimizer_fixture(), "six_state": six_state()}
    print(json.dumps(results, indent=2, allow_nan=False))
