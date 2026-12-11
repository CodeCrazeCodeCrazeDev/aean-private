"""lr-schedule-v1 harness pins — plumbing only, no training results."""
import torch

from eval import lr_schedule_v1 as ls


def test_lr_shapes_frozen():
    # constant arm: lr unchanged everywhere
    for st in (1, 48, 288, 480):
        assert ls.lr_at(st, 'constant') == ls.LR
    # wsd: endpoints of the three phases
    assert ls.lr_at(1, 'wsd') == ls.LR / 48.0
    assert abs(ls.lr_at(48, 'wsd') - ls.LR) < 1e-12
    assert abs(ls.lr_at(288, 'wsd') - ls.LR) < 1e-12
    assert ls.lr_at(480, 'wsd') == 0.0
    # monotone decay in the decay phase
    assert ls.lr_at(300, 'wsd') > ls.lr_at(400, 'wsd') > ls.lr_at(479, 'wsd') >= 0.0
    # warmup monotone
    assert ls.lr_at(10, 'wsd') < ls.lr_at(20, 'wsd') < ls.lr_at(47, 'wsd')


def test_bitwise_pairing_same_architecture():
    torch.manual_seed(11)
    from aean.loop_transformer import LoopTransformer
    a = ls.arm_config('constant')
    b = ls.arm_config('wsd')
    torch.manual_seed(11)
    ma = LoopTransformer(a).eval()
    torch.manual_seed(11)
    mb = LoopTransformer(b).eval()
    xa = torch.randint(0, 512, (1, 12))
    # SAME architecture both arms — outputs bitwise identical at init
    assert torch.equal(ma(xa), mb(xa))


def test_verdict_rule_branches():
    steps = list(ls.EVAL_POINTS)

    def series(base, deltas):
        return [
            dict(arm='constant', seed=11, final_heldout_ce=base,
                 trace=[dict(step=st, heldout_ce=base, train_lm=0.0) for st in steps],
                 wall_seconds=1.0),
            dict(arm='wsd', seed=11, final_heldout_ce=base - deltas[-1],
                 trace=[dict(step=st, heldout_ce=base - d, train_lm=0.0)
                        for st, d in zip(steps, deltas)],
                 wall_seconds=1.0),
        ]

    out = ls.summarize(series(4.0, [0.0] * 9 + [0.05]), seeds=(11,),
                       arms=('constant', 'wsd'))
    assert out['schedule']['wsd']['verdict'] == 'WSD-SUPPORTED'
    out = ls.summarize(series(4.0, [0.0] * 9 + [-0.05]), seeds=(11,),
                       arms=('constant', 'wsd'))
    assert out['schedule']['wsd']['verdict'] == 'WSD-HARMED'
    out = ls.summarize(series(4.0, [0.0] * 9 + [0.01]), seeds=(11,),
                       arms=('constant', 'wsd'))
    assert out['schedule']['wsd']['verdict'] == 'WSD-NEUTRAL'
