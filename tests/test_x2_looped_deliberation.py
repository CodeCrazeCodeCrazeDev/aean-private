"""X2 looped-deliberation part 1: two-pass shared-weight GRU ranker.

These tests pin the ranker MECHANICS only (shared weights, forward
contract, two-pass readout differs from one-pass). The paired-world
eval/verdict lives in eval/x2_looped_deliberation.py and is covered
separately once the experiment ships.
"""
import torch

from aean.ranker import VOCAB, RankerGRUTwoPass, make_ranker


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
