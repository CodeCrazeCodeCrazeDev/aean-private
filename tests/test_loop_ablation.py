"""loop-ablation-v1 harness plumbing: decision rule, pairing streams,
corpus pinning. No real training — train_arm is stubbed; the verdict
logic is what these tests pin."""
import pytest

from eval import loop_ablation as la


def fake_train_arm(final_ce):
    def fake(arm, seed, train, heldout, **kw):
        return dict(arm=arm, seed=seed,
                    trace=[{'step': 0, 'heldout_ce': final_ce}],
                    wall_seconds=1.0, final_heldout_ce=final_ce,
                    steps_per_second=1.0)
    return fake


def run_with(monkeypatch, ce_by_arm, seeds=(11, 23, 37)):
    def fake(arm, seed, train, heldout, **kw):
        return dict(arm=arm, seed=seed,
                    trace=[{'step': 0, 'heldout_ce': 7.0}],
                    wall_seconds=1.0, final_heldout_ce=ce_by_arm[arm],
                    steps_per_second=1.0)
    monkeypatch.setattr(la, 'train_arm', fake)
    monkeypatch.setattr(la, 'load_corpus',
                        lambda *a, **k: (b'x' * 1000, b'y' * 200, 'fakehash'))
    return la.run(seeds=seeds, steps=3)


def test_verdict_supported_when_loop2_wins_every_seed(monkeypatch):
    r = run_with(monkeypatch, {'loop2': 2.0, 'loop1': 2.1,
                               'loop2_nobank': 2.2, 'loop2_nodamp': 2.15})
    assert r['primary']['verdict'] == 'LOOP-SUPPORTED'
    assert r['primary']['mean_delta'] == pytest.approx(0.1)


def test_verdict_harmed_when_loop2_loses_every_seed(monkeypatch):
    r = run_with(monkeypatch, {'loop2': 2.2, 'loop1': 2.0,
                               'loop2_nobank': 2.1, 'loop2_nodamp': 2.1})
    assert r['primary']['verdict'] == 'LOOP-HARMED'


def test_verdict_neutral_below_floor_or_mixed_signs(monkeypatch):
    # below the 0.02 floor even though sign-uniform
    r = run_with(monkeypatch, {'loop2': 2.0, 'loop1': 2.01,
                               'loop2_nobank': 2.0, 'loop2_nodamp': 2.0})
    assert r['primary']['verdict'] == 'LOOP-NEUTRAL'


def test_ablation_deltas_reported_not_verdicted(monkeypatch):
    r = run_with(monkeypatch, {'loop2': 2.0, 'loop1': 2.1,
                               'loop2_nobank': 2.3, 'loop2_nodamp': 1.9})
    assert r['ablations']['loop2_nobank'][11] == pytest.approx(0.3)
    assert r['ablations']['loop2_nodamp'][11] == pytest.approx(-0.1)
    # descriptive only: the ablation block is bare per-seed deltas,
    # no decision rule applies to them
    assert set(r['ablations']['loop2_nobank']) == {11, 23, 37}


def test_window_stream_reproducible_per_seed_independent_of_arm():
    a = la._windows_stream(11, 5, 2, 48, 10000)
    b = la._windows_stream(11, 5, 2, 48, 10000)
    c = la._windows_stream(23, 5, 2, 48, 10000)
    assert a == b and a != c
    assert len(a) == 5 and all(len(w) == 2 for w in a)


def test_eval_windows_fixed_regardless_of_seed():
    assert la._eval_windows(11, 5000, 48, 4) == la._eval_windows(99, 5000, 48, 4)


def test_corpus_hash_mismatch_fails_closed(tmp_path):
    p = tmp_path / 'corpus.txt'
    p.write_bytes(b'tampered')
    with pytest.raises(ValueError, match='protocol id'):
        la.load_corpus(str(p), sha256='0' * 64)


def test_arm_configs_cover_exactly_the_four_predeclared_arms():
    assert la.ARMS == ('loop2', 'loop1', 'loop2_nobank', 'loop2_nodamp')
    for arm in la.ARMS:
        la.arm_config(arm, 11)
    with pytest.raises(ValueError):
        la.arm_config('loop3', 11)


def test_predeclared_constants_are_recorded_in_output(monkeypatch):
    r = run_with(monkeypatch, {'loop2': 2.0, 'loop1': 2.1,
                               'loop2_nobank': 2.2, 'loop2_nodamp': 2.1})
    pd = r['predeclared']
    assert pd['steps'] == 3          # records the steps actually run
    assert pd['corpus_sha256'] == 'fakehash'
    assert r['protocol_id'] == 'loop-ablation-v1'
    assert pd['aux_weight'] == la.AUX_WEIGHT
