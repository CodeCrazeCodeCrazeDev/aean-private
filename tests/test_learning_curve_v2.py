"""learning-curve-v2 harness pins — plumbing only, no training results."""
import torch

from eval import learning_curve_v2 as lc


def test_protocol_constants_frozen():
    assert lc.PROTOCOL_ID == 'learning-curve-v2'
    assert lc.SEEDS == (101, 202, 303)          # fresh seeds, disjoint from
                                              # discovery seeds 11/23/37
    assert lc.ARMS == ('control', 'embnorm', 'carve')
    assert lc.BORROWS == ('embnorm', 'carve')
    assert lc.STEPS == 480 and lc.EVAL_POINTS[-1] == lc.STEPS
    assert lc.EVAL_POINTS == (1, 15, 30, 60, 90, 120, 180, 240, 360, 480)


def test_bitwise_pairing_all_arms():
    """same seed -> identical init param draw order across arms; arms differ
    only through the borrow flags' behavior."""
    from aean.loop_transformer import LoopTransformer
    for arm in ('control', 'embnorm', 'carve'):
        torch.manual_seed(101)
        cfg = lc.arm_config(arm)
        m = LoopTransformer(cfg).eval()
        xa = torch.randint(0, 512, (1, 12))
        out = m(xa)
        assert torch.isfinite(out).all()
    torch.manual_seed(101)
    c = lc.arm_config('control')
    torch.manual_seed(101)
    e = lc.arm_config('embnorm')
    torch.manual_seed(101)
    k = lc.arm_config('carve')
    assert c.embed_norm is False and e.embed_norm is True
    assert c.carve is False and k.carve is True
    torch.manual_seed(101)
    mc = LoopTransformer(c).eval()
    torch.manual_seed(101)
    me = LoopTransformer(e).eval()
    torch.manual_seed(101)
    mk = LoopTransformer(k).eval()
    xa = torch.randint(0, 512, (1, 12))
    assert not torch.equal(mc(xa), me(xa))
    assert not torch.equal(mc(xa), mk(xa))


def _fake_runs(series_map):
    runs = []
    for (arm, seed), series in series_map.items():
        runs.append(dict(arm=arm, seed=seed,
                         final_heldout_ce=series[-1][1],
                         trace=[dict(step=st, heldout_ce=ce, train_lm=0.0)
                                for st, ce in series],
                         wall_seconds=1.0))
    return runs


def _series(base, deltas, borrow, seed=101):
    steps = list(lc.EVAL_POINTS)
    return {('control', seed): [(st, base) for st in steps],
            (borrow, seed): [(st, base - d) for st, d in zip(steps, deltas)]}


def test_verdict_rule_branches_per_borrow():
    seeds = (101,)
    # PERSISTS for both borrows
    r = _fake_runs({**_series(4.0, [0.0] * 9 + [0.05], 'embnorm'),
                    **_series(4.0, [0.0] * 9 + [0.10], 'carve')})
    out = lc.summarize(r, seeds=seeds)
    assert out['learning']['embnorm']['verdict'] == 'PERSISTS'
    assert out['learning']['carve']['verdict'] == 'PERSISTS'
    # ERASES: carve final below band, embnorm persists — verdicts independent
    r = _fake_runs({**_series(4.0, [0.05] * 9 + [0.05], 'embnorm'),
                    **_series(4.0, [0.10] * 9 + [0.001], 'carve')})
    out = lc.summarize(r, seeds=seeds)
    assert out['learning']['embnorm']['verdict'] == 'PERSISTS'
    assert out['learning']['carve']['verdict'] == 'ERASES'
    # ERASES: negative final even if positive earlier
    r = _fake_runs(_series(4.0, [0.05] * 9 + [-0.03], 'carve'))
    out = lc.summarize(r, seeds=seeds)
    assert out['learning']['carve']['verdict'] == 'ERASES'
    # DECAYS: positive uniform but below floor
    r = _fake_runs(_series(4.0, [0.05] * 9 + [0.012], 'embnorm'))
    out = lc.summarize(r, seeds=seeds)
    assert out['learning']['embnorm']['verdict'] == 'DECAYS'


def test_delta_curve_step_alignment():
    runs = [
        dict(arm='control', seed=101, final_heldout_ce=4.0,
             trace=[dict(step=1, heldout_ce=5.0), dict(step=15, heldout_ce=4.5)],
             wall_seconds=1.0),
        dict(arm='carve', seed=101, final_heldout_ce=3.9,
             trace=[dict(step=1, heldout_ce=5.1), dict(step=15, heldout_ce=4.4)],
             wall_seconds=1.0),
    ]
    curves = lc._delta_curve(runs, (101,), 'carve')
    assert abs(curves[101][1] + 0.1) < 1e-6
    assert abs(curves[101][15] - 0.1) < 1e-6
