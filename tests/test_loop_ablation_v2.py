"""loop-ablation-v2 harness plumbing: conversion-fork integrity, verdict
logic, pairing, corpus pinning. The verdict tests stub train_seed; the
fork-integrity tests use real tiny construction because they exist to
catch the silent nobody-trains failure (verified live 2026-11-26:
separate deepcopy calls give the forked optimizer private parameter
copies, step() becomes a no-op, every arm frozen at base)."""
import copy

import pytest

from eval import loop_ablation_v2 as la


def run_with(monkeypatch, ce_by_arm, seeds=(11, 23, 37)):
    def fake_train_seed(seed, train, heldout, arms=la.ARMS, **kw):
        rows = [dict(arm=arm, seed=seed,
                     trace=[{'step': 0, 'heldout_ce': 7.0}],
                     wall_seconds=1.0, final_heldout_ce=ce_by_arm[arm],
                     steps_per_second=1.0, gates={})
                for arm in arms]
        return rows, dict(seed=seed, base_steps=kw.get('base_steps', 1),
                          base_final_heldout_ce=7.0, base_wall_seconds=1.0)
    monkeypatch.setattr(la, 'train_seed', fake_train_seed)
    monkeypatch.setattr(la, 'load_corpus',
                        lambda *a, **k: (b'x' * 1000, b'y' * 200, 'fakehash'))
    return la.run(seeds=seeds, base_steps=1, cont_steps=1)


def test_verdict_supported_when_convert_wins_every_seed(monkeypatch):
    r = run_with(monkeypatch, {'control_loop1': 2.10, 'convert_loop2': 2.00,
                               'convert_nobank': 2.05, 'convert_nodamp': 2.02})
    assert r['primary']['verdict'] == 'CONVERT-SUPPORTED'
    assert r['primary']['mean_delta'] == pytest.approx(0.1)


def test_verdict_harmed_when_convert_loses_every_seed(monkeypatch):
    r = run_with(monkeypatch, {'control_loop1': 2.00, 'convert_loop2': 2.10,
                               'convert_nobank': 2.08, 'convert_nodamp': 2.09})
    assert r['primary']['verdict'] == 'CONVERT-HARMED'


def test_verdict_neutral_below_floor_or_mixed_signs(monkeypatch):
    r = run_with(monkeypatch, {'control_loop1': 2.01, 'convert_loop2': 2.00,
                               'convert_nobank': 2.0, 'convert_nodamp': 2.0})
    assert r['primary']['verdict'] == 'CONVERT-NEUTRAL'


def test_ablation_deltas_descriptive_only(monkeypatch):
    r = run_with(monkeypatch, {'control_loop1': 2.1, 'convert_loop2': 2.0,
                               'convert_nobank': 2.3, 'convert_nodamp': 1.9})
    assert r['ablations']['convert_nobank'][11] == pytest.approx(0.3)
    assert r['ablations']['convert_nodamp'][11] == pytest.approx(-0.1)
    assert set(r['ablations']['convert_nobank']) == {11, 23, 37}


def test_protocol_constants_pinned():
    assert la.PROTOCOL_ID == 'loop-ablation-v2'
    assert la.ARMS == ('control_loop1', 'convert_loop2',
                       'convert_nobank', 'convert_nodamp')
    assert la.SEEDS == (11, 23, 37)
    assert la.BASE_STEPS == 120
    assert la.CONT_STEPS == 60
    assert la.DELTA_FLOOR == 0.02
    assert la.CORPUS_SHA256 == ('fb0b9a68172b43876ef444dcd740c8485b4d41'
                                '36acca4aac9ac7403c746bf9e3')


def test_conversion_map_is_behavioral_only():
    assert la.conversion('control_loop1') == {}
    assert la.conversion('convert_loop2') == dict(loop_passes=2, damp_gates=True)
    assert la.conversion('convert_nobank')['pass2_two_bank'] is False
    assert la.conversion('convert_nodamp')['damp_gates'] is False
    with pytest.raises(ValueError):
        la.conversion('nonsense')


def test_window_stream_reproducible_and_seed_dependent():
    a = la._windows_stream(11, 5, 2, 48, 10000)
    b = la._windows_stream(11, 5, 2, 48, 10000)
    c = la._windows_stream(23, 5, 2, 48, 10000)
    assert a == b and a != c
    # phase A and phase B windows come from one continuous stream so
    # every arm of a seed consumes identical phase-B windows
    assert len(a) == 5 and all(len(w) == 2 for w in a)


# --- real-construction fork-integrity tests (the silent-death regression) ---

@pytest.fixture(scope='module')
def tiny_base():
    torch = pytest.importorskip('torch')
    torch.manual_seed(11)
    base = la.base_config()
    model = __import__('aean.loop_transformer', fromlist=['LoopTransformer']) \
        .LoopTransformer(base).train()
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3)
    return torch, model, opt


def test_fork_optimizer_references_forked_model_params(tiny_base):
    """Regression pin for the 2026-11-26 silent-death bug: deepcopying
    model and optimizer in SEPARATE calls leaves the optimizer holding
    private parameter copies — backward() populates grads on the model's
    params, the optimizer's copies keep grad=None, step() trains nothing,
    and the experiment vacuously reports CONVERT-NEUTRAL. The fork must
    copy the pair in one call so memoization ties them."""
    torch, base, opt = tiny_base
    model, optimizer = copy.deepcopy((base, opt))
    model_params = list(model.parameters())
    opt_params = [p for g in optimizer.param_groups for p in g['params']]
    assert len(opt_params) == len(model_params)
    tied = sum(any(mp is op for op in opt_params) for mp in model_params)
    assert tied == len(model_params)
    # negative control: the buggy pattern really is untied (documents
    # what this test would catch)
    bug_model = copy.deepcopy(base)
    bug_opt = copy.deepcopy(opt)
    bug_tied = sum(any(mp is op for op in bug_opt.param_groups[0]['params'])
                   for mp in list(bug_model.parameters())[:20])
    assert bug_tied == 0


def test_forked_arm_actually_trains_and_converts(tiny_base):
    """End-to-end fork integrity: after a conversion fork, training steps
    move the forked model's parameters, and the converted cfg is live —
    loop_passes=2 doubles loop-layer executions and produces beta gates
    while the control executes one pass with no gates."""
    torch, base, opt = tiny_base
    import torch.nn.functional as F
    from dataclasses import replace

    model, optimizer = copy.deepcopy((base, opt))
    model.cfg = replace(model.cfg, **la.conversion('convert_loop2'))
    model.train()
    x = torch.randint(0, 200, (1, 24))
    # parameters()[0] was the embedding when this pin was written; the
    # substrate borrows later added always-constructed direct Parameters
    # (attnres_q/dca/carve) that enumerate first and train only under their
    # flags — the assertion now pins the INTENT: some parameter must move.
    before = [p.detach().clone() for p in model.parameters()]
    logits = model(x[:, :-1])
    loss = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                           x[:, 1:].reshape(-1)) + 0.5 * model.indexer_aux_loss()
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()
    assert any(not torch.equal(b, p.detach())
               for b, p in zip(before, model.parameters()))

    # conversion is behaviorally live: two passes + gates, control neither
    model.eval()
    with torch.no_grad():
        _, detail = model(x[:, :-1], return_detail=True)
    assert detail['beta1'] is not None and detail['beta2'] is not None
    passes2 = detail['layer_passes']

    control, _opt2 = copy.deepcopy((base, opt))
    control.eval()
    with torch.no_grad():
        _, cdetail = control(x[:, :-1], return_detail=True)
    assert cdetail['beta1'] is None
    n_loop = len(control.loop)
    assert passes2 - cdetail['layer_passes'] == n_loop  # exactly one extra loop pass
