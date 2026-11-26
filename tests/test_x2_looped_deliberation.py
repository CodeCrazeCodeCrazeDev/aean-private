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
