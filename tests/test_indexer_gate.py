"""indexer_gate machinery — the gradient path through attention.

Mechanism: selected keys' attention logits get
log_sigmoid(indexer_score) + log 2 (zero at a neutral score), so the
indexer trains from the main next-token loss while top-k selection stays
discrete. No new parameters — arm pairing is bitwise-trivial.
"""
import torch
import torch.nn.functional as F
from dataclasses import replace

from aean.loop_transformer import LoopTransformer, loop_tf_tiny


def _model(**flags):
    torch.manual_seed(0)
    cfg = replace(loop_tf_tiny(), vision=False, **flags)
    return LoopTransformer(cfg)


def _leaders(m):
    return [b for sec in (m.prelude, m.loop, m.coda)
            for b in sec if b.indexer is not None]


def _batch(m, t=16, b=2, seed=0):
    g = torch.Generator().manual_seed(seed)
    return torch.randint(0, m.cfg.vocab_size, (b, t), generator=g)


def test_gate_gives_every_leader_indexer_a_gradient_path():
    """The mechanism itself: with indexer_aux OFF, the main loss alone
    must put a nonzero gradient on every leader indexer's projections."""
    m = _model(indexer_gate=True, indexer_aux=False).train()
    x = _batch(m)
    logits = m(x[:, :-1])
    loss = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                           x[:, 1:].reshape(-1))
    loss.backward()
    for b in _leaders(m):
        for proj in (b.indexer.q, b.indexer.k, b.indexer.w):
            g = proj.weight.grad
            assert g is not None and g.abs().max() > 0


def test_no_gate_no_aux_means_no_indexer_gradient():
    """Contrast arm: indexer_gate off and no aux loss — the main loss
    alone must NOT reach the indexer (selection is discrete)."""
    m = _model(indexer_gate=False, indexer_aux=False).train()
    x = _batch(m)
    logits = m(x[:, :-1])
    F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                    x[:, 1:].reshape(-1)).backward()
    for b in _leaders(m):
        assert b.indexer.q.weight.grad is None


def test_gate_off_is_bitwise_identical_to_default():
    """Default-off pairing: flag off must produce byte-identical logits."""
    a = _model(indexer_gate=False)
    b = _model()
    a.eval(); b.eval()
    x = _batch(a)
    with torch.no_grad():
        assert (a(x) - b(x)).abs().max().item() == 0.0


def test_gate_adds_no_parameters():
    """state_dicts are identical across the flag — init pairing is free."""
    on = _model(indexer_gate=True)
    off = _model(indexer_gate=False)
    assert list(on.state_dict()) == list(off.state_dict())


def test_gate_is_zero_at_neutral_scores():
    """log_sigmoid(0) + log2 == 0 at a neutral score: the offset removes
    the constant across-bank bias a raw log-sigmoid gate would introduce.
    Random-init indexer scores are nonzero, so neutrality does not mean
    the flag is logits-identical at initialization."""
    v = torch.zeros(2, 4, 8)
    g = F.logsigmoid(v) + torch.log(torch.tensor(2.0))
    assert g.abs().max().item() < 1e-6
    big = F.logsigmoid(torch.full((1, 1, 1), 100.0)) + torch.log(torch.tensor(2.0))
    assert big.max().item() < 0.7          # bounded positive boost


def test_gate_changes_logits_when_on():
    """Sanity: the flag must actually do something — on-vs-off logits
    differ (the gate is not a no-op)."""
    on = _model(indexer_gate=True)
    off = _model(indexer_gate=False)
    # identical init
    on.load_state_dict(off.state_dict())
    on.eval(); off.eval()
    x = _batch(on)
    with torch.no_grad():
        d = (on(x) - off(x)).abs().max().item()
    assert d > 0


def test_cached_decode_parity_with_gate():
    """The incremental cache carries the gate through the step path —
    prefill+step must track the full forward."""
    m = _model(indexer_gate=True).eval()
    ids = _batch(m, t=20)
    with torch.no_grad():
        ref = m(ids)[:, -1:, :]
        last = m.prefill(ids)
        assert (ref - last).abs().max().item() == 0.0
        cur = ids
        for _ in range(3):
            nxt = last.argmax(-1)
            step = m.step(nxt)
            cur = torch.cat([cur, nxt], dim=1)
            want = m(cur)[:, -1:, :]
            assert (want - step).abs().max().item() < 1e-5
            last = step


def test_indexer_breaks_score_ties_by_earlier_position_across_prefix_lengths():
    from aean.loop_transformer import LightningIndexer

    cfg = replace(loop_tf_tiny(), indexer_topk=2)
    indexer = LightningIndexer(cfg)
    with torch.no_grad():
        indexer.w.weight.zero_()
        inputs = torch.ones(2, 6, cfg.d_model)
        full, valid, _ = indexer(inputs)
        assert not valid[:, 0, 1].any()
        _, _, history, _ = indexer.step(inputs[:, :1], None)
        for position in range(1, inputs.shape[1]):
            chosen, flags, history, _ = indexer.step(
                inputs[:, position:position + 1], history)
            assert flags.all()
            assert chosen[:, 0].tolist() == [[0, 1], [0, 1]]
            assert torch.equal(chosen[:, 0], full[:, position])
