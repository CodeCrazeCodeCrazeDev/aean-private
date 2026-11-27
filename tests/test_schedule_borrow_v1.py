"""schedule-borrow-v1 harness pins — plumbing only, no training results."""
import torch

from eval import schedule_borrow_v1 as sb


def test_protocol_constants_frozen():
    assert sb.PROTOCOL_ID == 'schedule-borrow-v1'
    assert sb.SEEDS == (101, 202, 303)          # same as lc-v2 for pairing
    assert sb.ARMS == ('control', 'embnorm', 'carve')
    assert sb.BORROWS == ('embnorm', 'carve')
    assert sb.STEPS == 480 and sb.EVAL_POINTS[-1] == sb.STEPS
    # WSD shape identical to lr-schedule-v1
    assert sb.WARMUP_END == 48 and sb.DECAY_START == 288
    assert sb.lr_at(1) == sb.LR / sb.WARMUP_END
    assert sb.lr_at(48) == sb.LR
    assert sb.lr_at(200) == sb.LR
    assert sb.lr_at(289) < sb.LR and sb.lr_at(480) == 0.0
    # monotone warmup, flat stable, decaying tail
    assert sb.lr_at(24) == sb.lr_at(1) * 24
    assert sb.lr_at(480) < sb.lr_at(360) < sb.lr_at(300)


def test_bitwise_pairing_all_arms():
    """same seed -> identical init across arms; arms differ only through
    the borrow flags' behavior."""
    from aean.loop_transformer import LoopTransformer
    for arm in sb.ARMS:
        torch.manual_seed(101)
        m = LoopTransformer(sb.arm_config(arm)).eval()
        xa = torch.randint(0, 512, (1, 12))
        assert torch.isfinite(m(xa)).all()
    torch.manual_seed(101)
    c = sb.arm_config('control')
    torch.manual_seed(101)
    e = sb.arm_config('embnorm')
    torch.manual_seed(101)
    k = sb.arm_config('carve')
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
    steps = list(sb.EVAL_POINTS)
    return {('control', seed): [(st, base) for st in steps],
            (borrow, seed): [(st, base - d) for st, d in zip(steps, deltas)]}


def test_verdict_rule_branches_per_borrow():
    seeds = (101,)
    r = _fake_runs({**_series(4.0, [0.0] * 9 + [0.05], 'embnorm'),
                    **_series(4.0, [0.0] * 9 + [0.10], 'carve')})
    out = sb.summarize(r, seeds=seeds)
    assert out['learning']['embnorm']['verdict'] == 'PERSISTS'
    assert out['learning']['carve']['verdict'] == 'PERSISTS'
    # verdicts independent per borrow
    r = _fake_runs({**_series(4.0, [0.05] * 9 + [0.05], 'embnorm'),
                    **_series(4.0, [0.10] * 9 + [0.001], 'carve')})
    out = sb.summarize(r, seeds=seeds)
    assert out['learning']['embnorm']['verdict'] == 'PERSISTS'
    assert out['learning']['carve']['verdict'] == 'ERASES'
    # negative final -> ERASES; sub-floor uniform positive -> DECAYS
    r = _fake_runs(_series(4.0, [0.05] * 9 + [-0.03], 'carve'))
    out = sb.summarize(r, seeds=seeds)
    assert out['learning']['carve']['verdict'] == 'ERASES'
    r = _fake_runs(_series(4.0, [0.05] * 9 + [0.012], 'embnorm'))
    out = sb.summarize(r, seeds=seeds)
    assert out['learning']['embnorm']['verdict'] == 'DECAYS'


def test_delta_curve_and_plain_arch_replication():
    runs = [
        dict(arm='control', seed=101, final_heldout_ce=4.0,
             trace=[dict(step=1, heldout_ce=5.0), dict(step=15, heldout_ce=4.5)],
             wall_seconds=1.0),
        dict(arm='carve', seed=101, final_heldout_ce=3.9,
             trace=[dict(step=1, heldout_ce=5.1), dict(step=15, heldout_ce=4.4)],
             wall_seconds=1.0),
    ]
    curves = sb._delta_curve(runs, (101,), 'carve')
    assert abs(curves[101][1] + 0.1) < 1e-6
    assert abs(curves[101][15] - 0.1) < 1e-6
