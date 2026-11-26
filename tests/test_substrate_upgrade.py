"""Tests for eval/substrate_upgrade.py — verdict logic, bitwise pairing,
protocol pinning. Verdict tests stub train_arm; pairing tests construct
real models without training."""

import torch
from dataclasses import replace

import eval.substrate_upgrade as su
from aean.loop_transformer import LoopTransformer


def _stub_runs(monkeypatch, finals):
    """finals: {(arm, seed): ce} — stub train_arm to return those CEs."""
    def fake(seed, arm, train, heldout, **kw):
        return dict(arm=arm, seed=seed, final_heldout_ce=finals[(arm, seed)],
                    trace=[], wall_seconds=0.0)
    monkeypatch.setattr(su, 'train_arm', fake)
    monkeypatch.setattr('eval.loop_ablation_v2.load_corpus',
                        lambda: (bytes(1000), bytes(1000), 'x'))


def test_verdict_supported_when_borrow_wins_every_seed(monkeypatch):
    finals = {}
    for s in su.SEEDS:
        finals[('control', s)] = 5.0
        for a in su.ARMS[1:]:
            finals[(a, s)] = 4.9          # every borrow better by 0.1
    _stub_runs(monkeypatch, finals)
    out = su.run()
    assert all(v['verdict'] == 'BORROW-SUPPORTED' for v in out['borrows'].values())


def test_verdict_harmed_when_borrow_loses_every_seed(monkeypatch):
    finals = {}
    for s in su.SEEDS:
        finals[('control', s)] = 5.0
        for a in su.ARMS[1:]:
            finals[(a, s)] = 5.1
    _stub_runs(monkeypatch, finals)
    out = su.run()
    assert all(v['verdict'] == 'BORROW-HARMED' for v in out['borrows'].values())


def test_verdict_neutral_below_floor_or_mixed_signs(monkeypatch):
    finals = {}
    for s in su.SEEDS:
        finals[('control', s)] = 5.0
        for a in su.ARMS[1:]:
            finals[(a, s)] = 4.995        # uniform positive but below floor
    _stub_runs(monkeypatch, finals)
    out = su.run()
    assert all(v['verdict'] == 'BORROW-NEUTRAL' for v in out['borrows'].values())
    finals2 = {}
    for i, s in enumerate(su.SEEDS):
        finals2[('control', s)] = 5.0
        for a in su.ARMS[1:]:
            finals2[(a, s)] = 4.9 if i < 2 else 5.2   # mixed signs
    _stub_runs(monkeypatch, finals2)
    out2 = su.run()
    assert all(v['verdict'] == 'BORROW-NEUTRAL' for v in out2['borrows'].values())


def test_bitwise_identical_init_across_arms():
    """The pairing validity backbone: same seed, different arms — initial
    weights must be bitwise identical because borrow modules are always
    constructed and flags are behavioral only."""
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
    # flags are actually behavioral: outputs must differ when a borrow is on
    out_control = models['control'](x)
    assert not torch.equal(out_control, models['embnorm'](x))


def test_borrow_flags_are_behavioral_only():
    assert su.borrow_flags('control') == {}
    assert su.borrow_flags('quantile') == dict(router_mode='quantile')
    assert 'embed_norm' not in su.borrow_flags('mtp')
    for arm in su.ARMS:
        cfg = su.arm_config(arm)
        assert cfg.loop_passes == 2 and cfg.damp_gates is True
        assert cfg.init_scheme == 'scaled' and cfg.indexer_aux is True


def test_protocol_constants_pinned():
    assert su.PROTOCOL_ID == 'substrate-upgrade-v1'
    assert su.SEEDS == (11, 23, 37)
    assert su.ARMS == ('control', 'embnorm', 'quantile', 'mtp', 'combined')
    assert su.STEPS == 120 and su.DELTA_FLOOR == 0.02
    assert su.MTP_WEIGHT == 0.1


def test_combined_arm_descriptive_not_verdicted():
    finals = {}
    for s in su.SEEDS:
        for a in su.ARMS:
            finals[(a, s)] = 5.0
    import pytest
    # combined must not appear among the verdicted borrows
    runs = [dict(arm=a, seed=s, final_heldout_ce=5.0, trace=[], wall_seconds=0.0)
            for a in su.ARMS for s in su.SEEDS]
    out = su.summarize(runs)
    assert 'combined' not in out['borrows']
    assert 'combined_descriptive' in out
