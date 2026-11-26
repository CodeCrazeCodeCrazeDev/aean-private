"""X2 looped-deliberation part 1: two-pass shared-weight GRU ranker.

These tests pin the ranker MECHANICS only (shared weights, forward
contract, two-pass readout differs from one-pass). The paired-world
eval/verdict lives in eval/x2_looped_deliberation.py and is covered
separately once the experiment ships.
"""
import torch

from aean.ranker import VOCAB, RankerGRUTwoPass, make_ranker
from eval.x2_looped_deliberation import (ARMS, PROTOCOL_ID, decide_verdict,
                                         holm_adjust)


def _ids(batch=2, seq=25, seed=0):
    g = torch.Generator().manual_seed(seed)
    return torch.randint(0, VOCAB, (batch, seq), generator=g)


def test_gru2_same_params_and_keys_as_gru():
    torch.manual_seed(0)
    one = make_ranker("gru")
    two = make_ranker("gru2")
    assert isinstance(two, RankerGRUTwoPass)
    assert sum(p.numel() for p in two.parameters()) == \
        sum(p.numel() for p in one.parameters())
    assert set(two.state_dict()) == set(one.state_dict())


def test_gru2_forward_contract():
    torch.manual_seed(0)
    rk = make_ranker("gru2").eval()
    out = rk(_ids())
    assert out["action_logits"].shape == (2, 11)
    assert out["value"].shape == (2,)
    assert out["reward_pred"].shape == (2,)
    assert out["uncertainty"].shape == (2,)
    assert out["belief_mean"].shape == (2, 16)
    assert out["belief_logvar"].shape == (2, 16)


def test_gru2_differs_from_one_pass_under_shared_weights():
    torch.manual_seed(0)
    one = make_ranker("gru").eval()
    two = make_ranker("gru2").eval()
    two.load_state_dict(one.state_dict())   # identical weights
    ids = _ids(seed=7)
    with torch.no_grad():
        o1, o2 = one(ids), two(ids)
    assert not torch.allclose(o1["value"], o2["value"])
    assert not torch.allclose(o1["action_logits"], o2["action_logits"])
    assert (o1["value"] - o2["value"]).abs().max() > 1e-6


def test_protocol_id_and_arms():
    assert PROTOCOL_ID == "x2-looped-deliberation-v1"
    assert ARMS == ("ranker_gru", "ranker_gru2")


def test_decide_verdict_keep_and_delete():
    base = {"in_distribution": {"significant_win": False,
                                "significant_loss": False},
            "shifted_tom": {"significant_win": False,
                            "significant_loss": False}}
    d = decide_verdict(base)
    assert d["keep"] is False and "DELETE-L3" in d["text"]
    win = dict(base)
    win["in_distribution"] = {"significant_win": True,
                              "significant_loss": False}
    d = decide_verdict(win)
    assert d["keep"] is True and "KEEP-L3" in d["text"]
    assert d["wins"] == ["in_distribution"]
    loss = dict(base)
    loss["shifted_tom"] = {"significant_win": True,
                           "significant_loss": True}
    d = decide_verdict(loss)
    assert d["keep"] is False


def test_holm_adjust_orders_adjusted_p():
    adj = holm_adjust([0.01, 0.04, 0.5])
    assert adj[0] < adj[1] < adj[2]
    assert adj == [0.03, 0.08, 0.5]


# ---------------------------------------------------------------------------
# Experiment-level coverage (added once the experiment shipped, per the
# note above). Artifact tests skip cleanly when the artifact is absent.
# ---------------------------------------------------------------------------
import json as _json
import os as _os

import pytest as _pytest

ARTIFACT = _os.path.join("data", "x2_looped_deliberation.json")


def _artifact():
    if not _os.path.exists(ARTIFACT):
        _pytest.skip("official artifact not present")
    return _json.load(open(ARTIFACT))


def test_memo_edges_bitwise_equal_decision():
    """The memo_edges optimization must not change any PUCT output."""
    from functools import partial

    from aean.planner import persist_step, puct_plan
    from belief import PersistTransition
    from env.economy import EconomyConfig, EconomyEnv
    from eval.baselines import action_grid

    torch.manual_seed(0)
    rk = make_ranker("gru2").eval()
    env = EconomyEnv(EconomyConfig(horizon_months=24, seed=710001))
    env.reset()
    step = partial(persist_step, transition=PersistTransition())
    kw = dict(n_sims=16, depth=2, step_fn=step)
    r1 = puct_plan(rk, env.obs_tokens(), action_grid(env),
                   memo_edges=False, **kw)
    r2 = puct_plan(rk, env.obs_tokens(), action_grid(env),
                   memo_edges=True, **kw)
    assert r1.action_idx == r2.action_idx
    assert r1.params == r2.params
    assert all(abs(a - b) < 1e-12
               for a, b in zip(r1.scores, r2.scores))


def test_artifact_protocol_and_cap():
    art = _artifact()
    p = art["protocol"]
    assert p["id"] == "x2-looped-deliberation-v1"
    assert p["smoke"] is False
    assert p["constants_mirror"] == "canonical-verdict-v1"
    assert p["arms"] == ["ranker_gru", "ranker_gru2"]
    # the predeclared 2-CPU-hour experiment cap (doc 88 §5)
    assert art["wall_seconds"] < 7200


def test_artifact_verdict_consistent_with_deltas():
    """The recorded verdict must be reproducible from the artifact's own
    head-to-head delta table — no post-hoc editing."""
    art = _artifact()
    h2h = art["deltas"]["head_to_head"]
    recomputed = decide_verdict(h2h)
    assert recomputed["keep"] == art["verdict"]["keep"]
    assert recomputed["wins"] == art["verdict"]["wins"]
    assert recomputed["losses"] == art["verdict"]["losses"]


def test_artifact_pairing_structure():
    """Every table must have exactly one delta per (train, eval) seed
    pair — the pairing unit the Holm correction is computed over."""
    art = _artifact()
    n = len(art["protocol"]["train_seeds"]) * \
        len(art["protocol"]["eval_seeds"])
    for tname, d in art["deltas"]["head_to_head"].items():
        assert d["n_paired_cells"] == n, tname
        assert len(d["per_cell_deltas"]) == n, tname
        assert 0.0 <= d["p_holm"] <= 1.0 or d["p_holm"] != d["p_holm"]


def test_artifact_downside_metrics_present():
    art = _artifact()
    for arm in art["protocol"]["arms"]:
        for tname, cell in art["arms"][arm].items():
            assert 0.0 <= cell["survival_mean"] <= 1.0
            assert 0.0 <= cell["p_cash_neg"] <= 1.0
            assert len(cell["per_train_seed"]) == \
                len(art["protocol"]["train_seeds"])
