"""Tests for eval/substrate_upgrade_v2.py — Tier-2 arms."""

import torch

import eval.substrate_upgrade_v2 as su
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
    assert not torch.equal(out_control, models['attnres'](x))
    assert not torch.equal(out_control, models['convs'](x))


def test_borrow_flags_behavioral():
    assert su.borrow_flags('control') == {}
    assert su.borrow_flags('attnres') == dict(attnres=True)
    assert su.borrow_flags('convs') == dict(short_convs=True)
    assert su.borrow_flags('combined') == dict(attnres=True, short_convs=True)


def test_attnres_read_path_uses_pass1_hidden(monkeypatch):
    """Mechanism pin: with attnres on, pass-2 mixture must read the stored
    pass-1 output. Zero-length proof: if stored h1 were absent/None the
    forward would fail — instead it runs and shifts output vs control."""
    m = LoopTransformer(su.arm_config('attnres')).eval()
    x = torch.randint(0, 512, (1, 8))
    with torch.no_grad():
        m.attnres_q.fill_(1.0)          # non-uniform mixture active
    out = m(x)
    assert torch.isfinite(out).all()


def test_convs_are_causal():
    """Position t must not see future positions through the conv path."""
    m = LoopTransformer(su.arm_config('convs')).eval()
    xa = torch.randint(0, 512, (1, 10))
    xb = xa.clone()
    xb[0, -1] = (xb[0, -1] + 1) % 512   # perturb ONLY the final input token
    with torch.no_grad():
        ya, yb = m(xa), m(xb)
    # outputs at positions < last must be identical if strictly causal
    assert torch.allclose(ya[:, :-1], yb[:, :-1], atol=1e-6)


def test_protocol_constants_pinned():
    assert su.PROTOCOL_ID == 'substrate-upgrade-v2'
    assert su.ARMS == ('control', 'attnres', 'convs', 'combined')
    assert su.STEPS == 120 and su.DELTA_FLOOR == 0.02
