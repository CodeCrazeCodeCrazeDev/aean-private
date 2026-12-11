"""learning-curve-v1 harness pins — plumbing only, no training results."""
import torch

from eval import learning_curve_v1 as lc


def test_eval_points_frozen():
    assert lc.EVAL_POINTS == (1, 15, 30, 60, 90, 120, 180, 240, 360, 480)
    assert lc.STEPS == 480 and lc.EVAL_POINTS[-1] == lc.STEPS


def test_bitwise_pairing_control_convs():
    """same seed -> identical init param draw order across arms; arms differ
    only through the convs flag's behavior."""
    torch.manual_seed(11)
    a = lc.arm_config('control')
    torch.manual_seed(11)
    b = lc.arm_config('convs')
    assert a.short_convs is False and b.short_convs is True
    from aean.loop_transformer import LoopTransformer
    torch.manual_seed(11)
    ma = LoopTransformer(a)
    torch.manual_seed(11)
    mb = LoopTransformer(b)
    xa = torch.randint(0, 512, (1, 12))
    assert not torch.equal(ma.eval()(xa), mb.eval()(xa))  # behavioral difference


def _fake_runs(series_map):
    runs = []
    for (arm, seed), series in series_map.items():
        runs.append(dict(arm=arm, seed=seed,
                         final_heldout_ce=series[-1][1],
                         trace=[dict(step=st, heldout_ce=ce, train_lm=0.0)
                                for st, ce in series],
                         wall_seconds=1.0))
    return runs


def _series(base, deltas):
    steps = list(lc.EVAL_POINTS)
    return {('control', 11): [(st, base) for st in steps],
            ('convs', 11): [(st, base - d) for st, d in zip(steps, deltas)]}


def test_verdict_rule_branches():
    seeds = (11,)
    # PERSISTS: uniform positive, mean >= floor
    r = _fake_runs(_series(4.0, [0.0] * 9 + [0.05]))
    out = lc.summarize(r, seeds=seeds, arms=('control', 'convs'))
    assert out['learning']['convs']['verdict'] == 'PERSISTS'
    # ERASES: final below erase band
    r = _fake_runs(_series(4.0, [0.05] * 9 + [0.001]))
    out = lc.summarize(r, seeds=seeds, arms=('control', 'convs'))
    assert out['learning']['convs']['verdict'] == 'ERASES'
    # ERASES: negative final even if positive earlier
    r = _fake_runs(_series(4.0, [0.05] * 9 + [-0.03]))
    out = lc.summarize(r, seeds=seeds, arms=('control', 'convs'))
    assert out['learning']['convs']['verdict'] == 'ERASES'
    # DECAYS: positive uniform but below floor
    r = _fake_runs(_series(4.0, [0.05] * 9 + [0.012]))
    out = lc.summarize(r, seeds=seeds, arms=('control', 'convs'))
    assert out['learning']['convs']['verdict'] == 'DECAYS'


def test_delta_curve_step_alignment():
    runs = [
        dict(arm='control', seed=11, final_heldout_ce=4.0,
             trace=[dict(step=1, heldout_ce=5.0), dict(step=15, heldout_ce=4.5)],
             wall_seconds=1.0),
        dict(arm='convs', seed=11, final_heldout_ce=3.9,
             trace=[dict(step=1, heldout_ce=5.1), dict(step=15, heldout_ce=4.4)],
             wall_seconds=1.0),
    ]
    curves = lc._delta_curve(runs, (11,))
    assert abs(curves[11][1] + 0.1) < 1e-6
    assert abs(curves[11][15] - 0.1) < 1e-6
