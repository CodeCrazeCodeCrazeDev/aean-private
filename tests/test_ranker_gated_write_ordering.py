import pytest
import torch

from aean.ranker import RankerGRUGatedWrite, make_ranker
from env.economy import with_action
from scripts.ranker_gated_write_ordering import ARMS


def test_gated_gru_contract_and_parameter_delta():
    base = make_ranker("gru", hidden=128)
    gated0 = make_ranker("gru_gate0", hidden=128)
    gated01 = make_ranker("gru_gate01", hidden=128)
    obs = torch.zeros(1, 19, dtype=torch.long)
    inp = with_action(obs, 0, [0.1, 0.2, 0.3, 0.4])
    out = gated01(inp)
    assert out["action_logits"].shape == (1, 11)
    assert torch.isfinite(out["reward_pred"]).all()
    assert sum(p.numel() for p in gated01.parameters()) == \
        sum(p.numel() for p in base.parameters()) + 1
    assert gated0.write_gate.item() == 0.0
    assert gated01.write_gate.item() == pytest.approx(0.1)


def test_gated_write_matches_declared_formula():
    torch.manual_seed(0)
    model = RankerGRUGatedWrite(hidden=8, gate_init=0.25)
    toks = torch.randint(0, 20, (3, 6))
    emb = model.embed(toks).transpose(0, 1).contiguous()
    with torch.no_grad():
        h, _ = model.gru(emb)
        z, y = h[-2], h[-1]
        scale = (z.pow(2).mean(-1, keepdim=True).sqrt()
                 / y.pow(2).mean(-1, keepdim=True).sqrt().clamp_min(1e-12))
        expected = z + 0.25 * scale * y
        assert torch.allclose(model.feats(toks), expected)
