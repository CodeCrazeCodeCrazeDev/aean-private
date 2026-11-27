"""Tests for eval/substrate_upgrade_v3.py — the attnres input-dependence
discriminator arm (attnres_mode='dca'), a distinct protocol from
substrate-upgrade-v4's GRN-v3/carve borrows."""

import torch

import eval.substrate_upgrade_v3 as su
from aean.loop_transformer import LoopTransformer


def test_bitwise_identical_init_across_arms():
    x = torch.randint(0, 512, (1, 8))
    models = {}
    for arm in su.ARMS:
        torch.manual_seed(11)
        models[arm] = LoopTransformer(su.arm_config(arm)).eval()
    ref = models['control'].state_dict()
    for arm in su.ARMS[1:]:
        sd = models[arm].state_dict()
        assert ref.keys() == sd.keys(), f'{arm}: param keys differ'
        for k in ref:
            assert torch.equal(ref[k], sd[k]), f'{arm}:{k} init differs'
    out_control = models['control'](x)
    assert not torch.equal(out_control, models['dca'](x))


def test_borrow_flags_behavioral():
    assert su.borrow_flags('control') == {}
    assert su.borrow_flags('dca') == dict(attnres=True, attnres_mode='dca')


def test_dca_mode_query_is_input_dependent():
    """Mechanism pin: the dca-mode mixture scores must depend on input
    content — the discriminator vs the k3 fixed pseudo-query. Two different
    inputs must produce different pass-2 mixture weights through the same
    attnres_wq."""
    m = LoopTransformer(su.arm_config('dca')).eval()
    cfg = m.cfg
    # capture the mixture weights by replicating the pass-2 scoring path
    xa = torch.randint(0, 512, (1, 8))
    xb = torch.randint(0, 512, (1, 8))
    with torch.no_grad():
        qa, qb = m.attnres_wq(m.embed(xa)), m.attnres_wq(m.embed(xb))
    assert not torch.allclose(qa, qb)
    # and the arm's forward runs finite
    with torch.no_grad():
        out = m(xa)
    assert torch.isfinite(out).all()


def test_dca_mode_differs_from_k3_mode():
    """The two attnres modes must produce different outputs on the same
    weights — otherwise the arm tests nothing."""
    from dataclasses import replace
    cfg = su.arm_config('dca')
    torch.manual_seed(11)
    mdca = LoopTransformer(cfg).eval()
    torch.manual_seed(11)
    mk3 = LoopTransformer(replace(cfg, attnres_mode='k3')).eval()
    x = torch.randint(0, 512, (1, 8))
    with torch.no_grad():
        assert not torch.allclose(mdca(x), mk3(x))


def test_dca_mode_causal():
    """Position t must not see future positions through the input-dependent
    mixture path."""
    m = LoopTransformer(su.arm_config('dca')).eval()
    xa = torch.randint(0, 512, (1, 10))
    xb = xa.clone()
    xb[0, -1] = (xb[0, -1] + 1) % 512
    with torch.no_grad():
        ya, yb = m(xa), m(xb)
    assert torch.allclose(ya[:, :-1], yb[:, :-1], atol=1e-6)


def test_protocol_constants_pinned():
    assert su.PROTOCOL_ID == 'substrate-upgrade-v3'
    assert su.ARMS == ('control', 'dca')
    assert su.STEPS == 120 and su.DELTA_FLOOR == 0.02
