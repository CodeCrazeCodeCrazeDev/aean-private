"""Unit tests for the local model evaluation track (eval/track.py).

Covers the machinery — registry pinning, leakage audit, observability,
evidence flags, defer-gate instrumentation, promotion gate, append-only
ledger — not a full protocol run, which is a measured experiment.
"""
import json
import os

import numpy as np
import pytest
import torch

from eval import track as T
from env.economy import EconomyEnv, EconomyConfig, BINS_PER_FIELD


# ---------- registry ----------

def test_freeze_and_verify_roundtrip(tmp_path):
    ck = tmp_path / "c.pt"
    torch.save({"ranker_state": {}, "kind": "gru", "train_seed": 1}, ck)
    # minimal registry written by hand over the tmp file
    reg = {"ridge": {"path": str(tmp_path / "r.npz"),
                     "sha256": None},
           "checkpoints": {"c.pt": {"path": str(ck), "exists": True,
                                    "sha256": None}}}
    np.savez(reg["ridge"]["path"], W0=np.eye(3))
    reg["ridge"]["sha256"] = T.sha256_file(reg["ridge"]["path"])
    reg["checkpoints"]["c.pt"]["sha256"] = T.sha256_file(str(ck))
    assert T.verify_registry(reg) == []
    # tamper: a 'frozen' baseline that moved must fail loudly
    torch.save({"ranker_state": {}, "kind": "gru", "train_seed": 2}, ck)
    v = T.verify_registry(reg)
    assert any("hash changed" in x for x in v)


def test_verify_flags_missing(tmp_path):
    reg = {"ridge": {"path": str(tmp_path / "gone.npz"),
                     "sha256": "x"},
           "checkpoints": {}}
    assert T.verify_registry(reg)


# ---------- observability / leakage ----------

def test_observable_env_blocks_hidden():
    env = EconomyEnv(EconomyConfig(horizon_months=8, seed=1))
    env.reset()
    proxy = T.ObservableEnv(env)
    proxy.state, proxy.cfg, proxy.obs_tokens()      # allowed
    for hidden in ("spec", "population", "trajectory", "trace", "rng",
                   "competitors", "pending", "customers", "snapshot"):
        with pytest.raises(AttributeError):
            getattr(proxy, hidden)


def test_leakage_report_catches_overlap():
    v = T.leakage_report(train_seeds=[1, 2], eval_seeds=[2, 3],
                         ckpt_train_seeds=[])
    assert any("overlap" in x for x in v)
    v = T.leakage_report(train_seeds=[1], eval_seeds=[3],
                         ckpt_train_seeds=[3])
    assert any("checkpoint" in x for x in v)
    v = T.leakage_report(train_seeds=[1], eval_seeds=[3],
                         ckpt_train_seeds=[7],
                         ridge_fit_seed=96000)
    assert any("forecast" in x for x in v)
    assert T.leakage_report(train_seeds=[1], eval_seeds=[3],
                            ckpt_train_seeds=[7]) == []


def test_eval_seeds_are_fresh():
    """Track seeds must not collide with any previously used range."""
    used = {100, 700001, 800001, 90001, 290001, 291001,
            710001, 711001, 712001, 713001, 9000, 0, 1, 2, 3, 7000,
            4101, 4202, 4303, 4404}
    assert not (set(T.EVAL_SEEDS) & used)
    assert not (set(T.TRAIN_SEEDS) & used)
    assert T.FORECAST_EVAL_SEED not in used
    assert not (set(T.TRAIN_SEEDS) & set(T.EVAL_SEEDS))


# ---------- evidence flags ----------

def _env_with(cash, burn, **state):
    env = EconomyEnv(EconomyConfig(horizon_months=12, seed=1))
    env.reset()
    env.state.cash, env.state.burn = cash, burn
    for k, v in state.items():
        setattr(env.state, k, v)
    return env


def test_evidence_flags_low_runway_spend():
    env = _env_with(0.2, 0.05)                    # runway 4 < 6
    assert "spend_below_runway_6" in T.evidence_flags(env, 1)
    assert "spend_below_runway_6" in T.evidence_flags(env, 6)
    assert T.evidence_flags(env, 10) == []        # WAIT is defensible
    assert T.evidence_flags(env, 5) == []         # RAISE is defensible


def test_evidence_flags_kill_and_pivot():
    env = _env_with(1.0, 0.05)
    assert "chose_kill_with_cash" in T.evidence_flags(env, 9)
    env2 = _env_with(1.5, 0.05, product_quality=0.9)
    assert "pivot_while_healthy" in T.evidence_flags(env2, 8)
    env3 = _env_with(0.1, 0.05, product_quality=0.9)   # runway 2
    assert "pivot_while_healthy" not in T.evidence_flags(env3, 8)


# ---------- defer gate ----------

def _citizen_obs(shifted=True):
    obs = torch.zeros(1, 19, dtype=torch.long)
    if shifted:
        obs[0, 16] = 16 * BINS_PER_FIELD + 3      # nonzero citizen bin
    return obs


def test_citizen_shift_detector():
    assert T.citizen_shifted(_citizen_obs(True))
    assert not T.citizen_shifted(_citizen_obs(False))


def test_defer_gate_logs_fires():
    base_calls = []

    def base(env):
        base_calls.append(1)
        return 10, [0.0] * 4

    class FakeEnv:
        def __init__(self, shifted):
            self._o = _citizen_obs(shifted)

        def obs_tokens(self):
            return self._o

        @property
        def state(self):
            class S:
                cash, burn = 1.0, 0.05
                product_quality = 0.5
            return S()

    gate = T.DeferGate(base)
    a, _ = gate(FakeEnv(True))
    assert gate.fired_last and not base_calls     # deferred to rules
    a2, _ = gate(FakeEnv(False))
    assert not gate.fired_last and base_calls     # passed through
    assert gate.fires == [True, False]
    gate.reset_log()
    assert gate.fires == []


# ---------- instrumented cell ----------

def test_run_cell_instrumented_deterministic_and_full():
    from eval.baselines import draw_axes, rules_policy
    axes = draw_axes(2, 4242)
    cfg = EconomyConfig(horizon_months=10)
    c1 = T.run_cell(rules_policy, axes, cfg, 10, seed_base=777)
    c2 = T.run_cell(rules_policy, axes, cfg, 10, seed_base=777)
    strip = lambda c: [{k: v for k, v in e.items()
                        if k not in ("dec_ms", "steps")}
                       for e in c["episodes"]]
    assert strip(c1) == strip(c2)
    for key in ("unsupported_per_ep", "gated_per_ep", "mean_action_cost",
                "flagged_eps", "peak_py_mb", "defer_lag_median"):
        assert key in c1
    # rules on its own heuristic: near-zero unsupported actions
    assert c1["unsupported_per_ep"] < 0.5
    for e in c1["episodes"]:
        assert not e["neg_cash"] or e["died"]


def test_run_cell_records_defer_lag_under_citizens():
    """A DeferGate arm on a citizens world must show lag 0 — the
    early-defer property the uncertainty head never had."""
    from eval.baselines import draw_axes, rules_policy, puct_ranker
    from aean.ranker import make_ranker
    torch.manual_seed(0)
    rk = make_ranker("gru")                       # untrained is fine
    gate = T.DeferGate(puct_ranker(rk, T.PersistTransition(),
                                   n_sims=2, depth=1))
    axes = draw_axes(1, 999)
    cfg = EconomyConfig(horizon_months=4, citizen_population=64)
    c = T.run_cell(gate, axes, cfg, 4, seed_base=999)
    assert c["defer_lag_median"] == 0             # fired at step 0
    assert c["defer_never_frac"] == 0.0
    assert c["gate_armed"]


def test_evidence_summary_counts_flags():
    cell = {"episodes": [
        {"steps": [{"flags": ["spend_below_runway_6"], "gated": True},
                   {"flags": [], "gated": False}],
         "n_unsupported": 1, "n_gated": 1, "died": False,
         "false_fires": 0, "first_fire": None}],
        "defer_lag_median": None, "defer_never_frac": None,
        "false_fire_per_ep": 0.0, "flagged_eps": 1}
    s = T.evidence_summary(cell)
    assert s["unsupported_rate"] == pytest.approx(0.5)
    assert s["review_minutes_est"] == pytest.approx(T.REVIEW_MIN_PER_FLAG)


# ---------- promotion gate ----------

def _deltas(win_t=None, loss_t=None, small=False):
    tables = sorted(T.TABLES)
    out = {}
    for t in tables:
        d = {"delta_mean": 0.0, "delta_se": 0.01, "p_raw": 0.99}
        if t == win_t:
            d = {"delta_mean": 0.2, "delta_se": 0.01, "p_raw": 1e-6}
        if t == loss_t:
            d = {"delta_mean": -0.2, "delta_se": 0.01, "p_raw": 1e-6}
        if small:
            d["p_raw"] = 0.5
        out[t] = d
    return out


def test_verdict_promotes_only_clean_win():
    v = T.decision_verdict({"a": _deltas(win_t="shifted_tom")},
                           sorted(T.TABLES))
    assert [p["arm"] for p in v["promoted"]] == ["a"]
    assert "ADVANCE" in v["text"]


def test_verdict_mixed_never_promotes():
    v = T.decision_verdict(
        {"a": _deltas(win_t="shifted_tom", loss_t="shifted_citizens")},
        sorted(T.TABLES))
    assert not v["promoted"] and v["mixed"]
    assert "NO-ADVANCE" in v["text"]


def test_verdict_weak_effect_no_promote():
    v = T.decision_verdict({"a": _deltas(small=True)}, sorted(T.TABLES))
    assert not v["promoted"] and not v["mixed"]
    assert "NO-ADVANCE" in v["text"]


# ---------- ledger ----------

def test_save_run_append_only(tmp_path):
    td = str(tmp_path)
    run = {"run_id": "r1", "protocol": {"id": "test"},
           "finished_at": "x", "deltas": {}, "verdict": {"text": "v"}}
    T.save_run(run, td)
    with pytest.raises(FileExistsError):
        T.save_run(run, td)                       # never overwrite
    run2 = dict(run, run_id="r2")
    T.save_run(run2, td)
    lines = open(os.path.join(td, "runs.jsonl")).read().strip().split("\n")
    assert len(lines) == 2                       # losers preserved too


def test_promotion_is_recorded_not_applied(tmp_path):
    run = {"run_id": "r9", "protocol": {"id": "test"}}
    T.record_promotion(run, "arm_x", str(tmp_path))
    rec = json.loads(open(os.path.join(tmp_path, "promotions.jsonl"))
                     .read().strip())
    assert rec["arm"] == "arm_x" and rec["basis"] == "simulated"
    assert "operator approval" in rec["note"]


# ---------- probes ----------

def test_rules_policy_passes_all_probes():
    """The probes are the instrument; if rules fails one, the probe is
    wrong — this pins the probe design to sanity."""
    from eval.baselines import rules_policy
    out = T.run_probes(rules_policy, n_axes=3, eval_seed=555,
                       cfg=EconomyConfig(horizon_months=12))
    for name, r in out.items():
        assert r["bad"] == 0, f"rules hit 'bad' on probe {name}"
        assert r["good"] >= 2, f"rules missed 'good' on probe {name}: {r}"


def test_evidence_blind_policy_trips_ledger():
    """A policy that ignores evidence must show up in the ledger:
    always-BUILD on a near-dead venture is flagged or env-gated."""
    from eval.baselines import draw_axes
    axes = draw_axes(2, 31337)
    cfg = EconomyConfig(horizon_months=6, starting_cash=0.1)
    always_build = lambda env: (1, [0.5, 0, 0, 0])
    c = T.run_cell(always_build, axes, cfg, 6, seed_base=31337)
    assert c["unsupported_per_ep"] > 0 or c["gated_per_ep"] > 0


def test_cmd_report_rejects_traversal_run_id(tmp_path):
    """`report --run` interpolates the id into RUNS_DIR; separators must
    not reach the filesystem."""
    import argparse
    from scripts import eval_track

    for bad in ("../escape", "..\\escape", "a/b", "a\\b", "", "a b", "a;b"):
        with pytest.raises(SystemExit):
            eval_track.cmd_report(argparse.Namespace(run=bad))
