"""Tests for eval/substrate_upgrade_v4.py — Tier-3 arms (dca, carve)."""

import torch

import eval.substrate_upgrade_v4 as su
from aean.loop_transformer import (LoopTransformer, LoopTFBlock, _carve_write,
                                   _rms_feat, carve_row_project)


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
    assert not torch.equal(out_control, models['carve'](x))


def test_borrow_flags_behavioral():
    assert su.borrow_flags('control') == {}
    assert su.borrow_flags('dca') == dict(dca=True)
    assert su.borrow_flags('carve') == dict(carve=True)
    assert su.borrow_flags('combined') == dict(dca=True, carve=True)


def test_dca_init_equivalence_approx():
    """Donor claim: at init (b ones, w zeros) the GRN-v3 composition
    reproduces the standard residual stream, so a DCA model is functionally
    equivalent to the control model — up to float reassociation in the
    slot sum, not bitwise. Measured max dev 6.3e-07 at freeze time."""
    torch.manual_seed(11)
    control = LoopTransformer(su.arm_config('control')).eval()
    torch.manual_seed(11)
    dca = LoopTransformer(su.arm_config('dca')).eval()
    x = torch.randint(0, 512, (2, 16))
    with torch.no_grad():
        oc, od = control(x), dca(x)
    assert torch.allclose(oc, od, atol=1e-5, rtol=1e-5), \
        f'max dev {(oc - od).abs().max()} — the composition does not ' \
        'reproduce the residual stream at init'


def test_dca_composition_path_active():
    """Mechanism pin: moving a DCA mixture weight off init must change the
    output — the composed-input path is really in the forward."""
    m = LoopTransformer(su.arm_config('dca')).eval()
    x = torch.randint(0, 512, (1, 8))
    with torch.no_grad():
        before = m(x)
        m.dca_b[3, 0, 3].mul_(0.5)      # execution 3, query use, last-delta slot
        after = m(x)
    assert not torch.allclose(before, after)


def test_carve_gates_scale_writes():
    """Mechanism pin: zeroing the carve gates removes the sublayer writes —
    the output must move away from the gated forward while staying finite."""
    m = LoopTransformer(su.arm_config('carve')).eval()
    x = torch.randint(0, 512, (1, 8))
    with torch.no_grad():
        gated = m(x)
        g = m.carve_g.detach().clone()
        m.carve_g.zero_()
        unwritten = m(x)
        m.carve_g.copy_(g)
    assert torch.isfinite(unwritten).all()
    assert not torch.allclose(gated, unwritten)


def test_carve_row_projection_bounds():
    c = torch.tensor([0.8, 0.8, -0.1])     # L1 1.7 > 1
    p = carve_row_project(c)
    assert p.abs().sum() <= 1.0 + 1e-6
    c2 = torch.tensor([0.5, 0.5, 0.5])     # L1 1.5 -> rescaled to 1, sum 1.0 > .95
    p2 = carve_row_project(c2)
    assert p2.sum() <= 0.95 + 1e-6
    c3 = torch.tensor([0.2, -0.1, 0.05])   # already inside both bounds
    assert torch.allclose(carve_row_project(c3), c3)


def test_carve_zero_branch_write_is_zero_not_nan():
    """The rms-normalized write divides by the branch magnitude. An exactly
    zero attention/MLP branch must contribute zero — the unguarded ratio was
    inf and inf*0 wiped the whole stream to NaN."""
    cfg = su.arm_config('carve')
    block = LoopTFBlock(cfg, False).eval()
    with torch.no_grad():
        block.attn.out.weight.zero_()
        for p in block.moe.parameters():
            p.zero_()
    x = torch.randn(1, 4, cfg.d_model)
    idx = torch.arange(4).view(1, 4, 1)
    valid = torch.ones(1, 4, 1, dtype=torch.bool)
    gates = (torch.ones(()), torch.ones(()))
    y, _ = block(x, 0, idx, valid, write_gates=gates)
    assert torch.isfinite(y).all()
    assert torch.equal(y, x)


def test_carve_rms_reduced_precision_is_stable():
    """fp16 squaring overflows at magnitude 300 even though the fp32 RMS is
    finite; reduced-precision carving math must not inherit that overflow."""
    x = torch.full((1, 2, 4), 300.0, dtype=torch.float16)
    assert torch.isfinite(_rms_feat(x)).all()
    branch = torch.zeros_like(x)
    y = _carve_write(x, branch, torch.ones(()))
    assert y.dtype == x.dtype
    assert torch.equal(y, x)


def test_carve_nan_branch_is_not_masked():
    x = torch.randn(1, 2, 4)
    branch = torch.full_like(x, float('nan'))
    y = _carve_write(x, branch, torch.ones(()))
    assert torch.isnan(y).all()


def test_carve_depth_mix_reduced_precision_is_stable():
    cfg = su.arm_config('carve')
    m = LoopTransformer(cfg).eval()
    x = torch.full((1, 2, cfg.d_model), 300.0, dtype=torch.float16)
    rt = {'e': 0, 'states': [torch.full_like(x, 300.0)]}
    y = m._carve_connect(rt, x)
    assert y.dtype == x.dtype
    assert torch.isfinite(y).all()


def test_depth_borrows_causal():
    """Position t must not see future positions through the depth-mixing
    or connection paths (deltas/states are position-local except through
    causally masked attention)."""
    for arm in ('dca', 'carve', 'combined'):
        m = LoopTransformer(su.arm_config(arm)).eval()
        xa = torch.randint(0, 512, (1, 10))
        xb = xa.clone()
        xb[0, -1] = (xb[0, -1] + 1) % 512   # perturb ONLY the final input token
        with torch.no_grad():
            ya, yb = m(xa), m(xb)
        assert torch.allclose(ya[:, :-1], yb[:, :-1], atol=1e-6), \
            f'{arm}: future token leaked into earlier positions'


def test_protocol_constants_pinned():
    assert su.PROTOCOL_ID == 'substrate-upgrade-v4'
    assert su.ARMS == ('control', 'dca', 'carve', 'combined')
    assert su.STEPS == 120 and su.DELTA_FLOOR == 0.02
