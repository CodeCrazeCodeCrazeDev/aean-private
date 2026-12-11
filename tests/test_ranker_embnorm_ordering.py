import torch

from aean.ranker import RankerGRUEmbedRMS, make_ranker
from env.economy import with_action
from scripts.ranker_embnorm_ordering import (
    ARMS, BASE_ARM, CHALLENGER_ARM, EVAL_SEED, PROTOCOL_ID, TRAIN_SEEDS)


def test_protocol_contract_and_fresh_seed_block():
    assert PROTOCOL_ID == "ranker-embnorm-ordering-v1"
    assert TRAIN_SEEDS == [19107, 19208, 19309]
    assert EVAL_SEED == 191001
    assert ARMS[BASE_ARM]["kind"] == "gru"
    assert ARMS[CHALLENGER_ARM]["kind"] == "gru_embnorm"


def test_embnorm_gru_contract_and_parameter_delta():
    base = make_ranker("gru", hidden=128)
    challenger = make_ranker("gru_embnorm", hidden=128)
    obs = torch.zeros(1, 19, dtype=torch.long)
    inp = with_action(obs, 0, [0.1, 0.2, 0.3, 0.4])
    out = challenger(inp)
    assert out["action_logits"].shape == (1, 11)
    assert out["value"].shape == (1,)
    assert out["reward_pred"].shape == (1,)
    assert out["belief_mean"].shape == (1, 16)
    assert torch.isfinite(out["reward_pred"]).all()
    assert sum(p.numel() for p in challenger.parameters()) == \
        sum(p.numel() for p in base.parameters()) + 64


def test_embnorm_gru_matches_declared_formula():
    torch.manual_seed(0)
    model = RankerGRUEmbedRMS(hidden=8)
    toks = torch.randint(0, 20, (3, 6))
    x = model.embedding_norm(model.embed(toks))
    with torch.no_grad():
        h, _ = model.gru(x.transpose(0, 1).contiguous())
    assert torch.allclose(model.feats(toks), h[-1])


def test_embnorm_gru_is_behavioral_under_same_init():
    toks = torch.randint(0, 20, (2, 24))
    torch.manual_seed(11)
    base = make_ranker("gru", hidden=128).eval()
    torch.manual_seed(11)
    challenger = make_ranker("gru_embnorm", hidden=128).eval()
    with torch.no_grad():
        assert not torch.equal(base(toks)["action_logits"],
                               challenger(toks)["action_logits"])
