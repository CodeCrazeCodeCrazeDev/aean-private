"""Tests for eval/indexer_gate.py — verdict logic, bitwise pairing,
protocol pinning. Verdict tests stub train_arm; pairing tests construct
real models without training."""

import torch

import eval.indexer_gate as ig
from aean.loop_transformer import LoopTransformer


def _stub_runs(monkeypatch, finals):
    """finals: {(arm, seed): ce} — stub train_arm to return those CEs."""
    def fake(seed, arm, train, heldout, **kw):
        return dict(arm=arm, seed=seed, final_heldout_ce=finals[(arm, seed)],
                    trace=[], wall_seconds=0.0)
    monkeypatch.setattr(ig, 'train_arm', fake)
    monkeypatch.setattr('eval.loop_ablation_v2.load_corpus',
                        lambda: (bytes(1000), bytes(1000), 'x'))


def _finals(fn):
    out = {}
    for s in ig.SEEDS:
        for a in ig.ARMS:
            out[(a, s)] = fn(a)
    return out


def test_verdict_supported_when_gate_wins_every_seed(monkeypatch):
    _stub_runs(monkeypatch, _finals(lambda a: 5.0 if a == 'control' else 4.9))
    out = ig.run()
    assert out['borrows']['gate_aux']['verdict'] == 'GATE-SUPPORTED'
    # gate_only is a substitution probe: even a uniform positive sign read
    # is descriptive evidence, never a SUPPORT verdict.
    assert out['borrows']['gate_only']['verdict'] == 'DESCRIPTIVE'
    assert out['borrows']['gate_only']['sign_read'] == 'uniform_positive_above_floor'
    assert out['borrows']['gate_only']['substitution_holds'] is True


def test_verdict_harmed_when_gate_loses_every_seed(monkeypatch):
    _stub_runs(monkeypatch, _finals(lambda a: 5.0 if a == 'control' else 5.1))
    out = ig.run()
    assert out['borrows']['gate_aux']['verdict'] == 'GATE-HARMED'


def test_verdict_neutral_below_floor_or_mixed_signs(monkeypatch):
    _stub_runs(monkeypatch, _finals(
        lambda a: 5.0 if a == 'control' else 4.995))
    out = ig.run()
    assert out['borrows']['gate_aux']['verdict'] == 'GATE-NEUTRAL'
    # mixed signs across seeds -> NEUTRAL
    finals2 = {}
    for i, s in enumerate(ig.SEEDS):
        finals2[('control', s)] = 5.0
        finals2[('gate_aux', s)] = 4.9 if i < 2 else 5.2
        finals2[('gate_only', s)] = 5.0
    _stub_runs(monkeypatch, finals2)
    out2 = ig.run()
    assert out2['borrows']['gate_aux']['verdict'] == 'GATE-NEUTRAL'
    # gate_only == control exactly: substitution holds (within floor)
    assert out2['borrows']['gate_only']['substitution_holds'] is True


def test_substitution_read_is_descriptive_not_support():
    """gate_only within the noise band -> substitution_holds True even
    though the sign rule can never call a tie SUPPORTED."""
    runs = [dict(arm=a, seed=s,
                 final_heldout_ce=5.0 if a != 'gate_only' else 5.005,
                 trace=[], wall_seconds=0.0)
            for a in ig.ARMS for s in ig.SEEDS]
    out = ig.summarize(runs)
    g = out['borrows']['gate_only']
    assert g['verdict'] == 'DESCRIPTIVE'
    assert g['sign_read'] == 'mixed_or_below_floor'
    assert g['substitution_holds'] is True
    # clearly worse -> substitution fails
    runs2 = [dict(arm=a, seed=s,
                  final_heldout_ce=5.0 if a != 'gate_only' else 5.1,
                  trace=[], wall_seconds=0.0)
             for a in ig.ARMS for s in ig.SEEDS]
    assert ig.summarize(runs2)['borrows']['gate_only'][
        'substitution_holds'] is False


def test_bitwise_identical_init_across_arms():
    """indexer_gate adds no parameters: same seed, different arms —
    initial weights must be bitwise identical."""
    models = {}
    for arm in ig.ARMS:
        torch.manual_seed(11)
        models[arm] = LoopTransformer(ig.arm_config(arm)).eval()
    ref = models['control'].state_dict()
    for arm in ig.ARMS[1:]:
        sd = models[arm].state_dict()
        assert ref.keys() == sd.keys(), f'{arm}: param keys differ'
        for k in ref:
            assert torch.equal(ref[k], sd[k]), f'{arm}:{k} init differs'
    x = torch.randint(0, models['control'].cfg.vocab_size, (1, 8))
    out_control = models['control'](x)
    assert not torch.equal(out_control, models['gate_aux'](x))


def test_arm_configs():
    assert ig.borrow_flags('control') == {}
    assert ig.borrow_flags('gate_aux') == dict(indexer_gate=True)
    assert ig.borrow_flags('gate_only') == dict(indexer_gate=True,
                                                indexer_aux=False)
    for arm in ig.ARMS:
        cfg = ig.arm_config(arm)
        assert cfg.loop_passes == 2 and cfg.damp_gates is True
        assert cfg.init_scheme == 'scaled'
    assert ig.arm_config('gate_only').indexer_aux is False
    assert ig.arm_config('gate_aux').indexer_aux is True


def test_protocol_constants_pinned():
    assert ig.PROTOCOL_ID == 'indexer-gate-v1'
    assert ig.SEEDS == (11, 23, 37)
    assert ig.ARMS == ('control', 'gate_aux', 'gate_only')
    assert ig.STEPS == 120 and ig.DELTA_FLOOR == 0.02
