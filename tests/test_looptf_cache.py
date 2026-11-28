"""Loop-transformer incremental decoding cache: prefill/step/generate
parity with the full-sequence reference forward, across every config knob
that changes the forward math. CPU tiny config only; no weights, no
training, no network."""
from dataclasses import fields
from dataclasses import replace
from unittest.mock import patch

import pytest
import torch

from aean.loop_transformer import (
    LoopTransformer, LoopTFConfig, SparseMLA, loop_tf_tiny)


def model(**overrides):
    torch.manual_seed(417)
    return LoopTransformer(replace(loop_tf_tiny(), **overrides)).eval()


def ids(rows=2, t=18, seed=0):
    torch.manual_seed(seed)
    return torch.randint(0, 512, (rows, t))


# --- step-by-step parity -------------------------------------------------

PARITY_FLAGS = [
    dict(),                                   # the architecture as diagrammed
    dict(loop_passes=1),                      # ablation arm
    dict(pass2_two_bank=False),               # ablation arm
    dict(damp_gates=False),                   # ablation arm
    dict(embed_norm=True),
    dict(short_convs=True),                   # conv tails in the cache
    dict(attnres=True),
    dict(attnres=True, attnres_mode='dca'),
    dict(dca=True),
    dict(carve=True),
    dict(dca=True, carve=True),
    dict(loop_passes=1, short_convs=True),
    dict(tie_lm_head=False),
    dict(indexer_gate=True),                  # gate logit bias on both paths
    dict(indexer_gate=True, short_convs=True),
]


@pytest.mark.parametrize('kw', PARITY_FLAGS,
                         ids=[','.join(k) or 'default' for k in
                              [d.keys() for d in PARITY_FLAGS]])
def test_prefill_step_logits_match_full_forward(kw):
    """prefill() through position T-2 then step() at T-1 must reproduce the
    full forward's last-row logits (float reassociation only). T=18 > the
    tiny window_size=8 so the rolling bank-B shift runs."""
    m = model(vision=False, **kw)
    x = ids(rows=2, t=18)
    with torch.no_grad():
        full = m(x)
        prefill_last = m.prefill(x[:, :-1])
        step_last = m.step(x[:, -1:])
    assert torch.allclose(step_last[:, 0], full[:, -1], atol=1e-5, rtol=1e-5)
    assert torch.allclose(prefill_last[:, 0], full[:, -2],
                          atol=1e-5, rtol=1e-5)


def test_prefill_step_parity_with_vision_prefix():
    """Media rows occupy the leading cache positions; text logits must
    still match the full forward."""
    m = model()
    x = ids(rows=1, t=14)
    img = torch.rand(1, 3, 8, 8)
    with torch.no_grad():
        full = m(x, media={'image': img})
        m.prefill(x[:, :-1], media={'image': img})
        step_last = m.step(x[:, -1:])
    assert torch.allclose(step_last[:, 0], full[:, -1], atol=1e-5, rtol=1e-5)


def test_generate_cached_matches_reference_tokens():
    """Greedy cached generation returns the same token ids as the
    re-encoding reference path."""
    for kw in (dict(), dict(short_convs=True), dict(pass2_two_bank=False),
               dict(loop_passes=1), dict(dca=True, carve=True)):
        m = model(vision=False, **kw)
        x = ids(rows=1, t=5)
        with torch.no_grad():
            cached = m.generate(x, 6, use_cache=True)
            ref = m.generate(x, 6, use_cache=False)
        assert torch.equal(cached, ref)


def test_generate_cached_is_deterministic_and_prefix_stable():
    m = model(vision=False)
    x = ids(rows=1, t=6)
    with torch.no_grad():
        a = m.generate(x, 4)
        b = m.generate(x, 4)
    assert torch.equal(a, b)
    assert torch.equal(a[:, :6], x)


def test_step_requires_prefill():
    m = model(vision=False)
    with pytest.raises(RuntimeError, match='prefill'):
        with torch.no_grad():
            m.step(torch.tensor([[1]]))


def test_prefill_populates_from_single_forward():
    """The populated cache state is what the reference forward computed:
    window holds the last min(W,T) positions left-aligned with wstart the
    absolute index of slot 0, leader indexers keep full key history, and
    prefill logits ARE the forward's last row (same tensor)."""
    m = model(vision=False, short_convs=True)
    x = ids(rows=2, t=18)                       # T=18 > window 8: wraparound
    with torch.no_grad():
        full = m(x)
        out = m.prefill(x)
    assert torch.equal(out[:, 0], full[:, -1])  # literally the same forward
    cache = m._cache
    assert cache['pos'] == 18 and cache['batch'] == 2
    plan_execs = (m._plan['pre'] + m._plan['l1'] + m._plan['l2']
                  + m._plan['cod'])
    for pe in plan_execs:
        c = cache['execs'][pe['e']]
        if pe['bank'] == 'two':
            assert c['w_c'].shape[1] == m.cfg.window_size
            assert c['wstart'] == 18 - m.cfg.window_size
        else:
            assert c['c_kv'].shape[1] == 18     # full history
        if pe['is_leader'] and pe['kind'] != 'l2':
            assert c['idx_k'].shape[1] == 18    # leaders index; l2 reuses
        if m.cfg.short_convs:
            assert c['conv']['kv'].shape == (2, 3, m.cfg.kv_lora_rank)


def test_multi_step_parity_against_extended_forwards():
    """Not just one step: several sequential decode steps each match the
    full forward rerun on the extended sequence."""
    m = model(vision=False, dca=True, carve=True)
    x = ids(rows=1, t=10)
    with torch.no_grad():
        logits = m.prefill(x)
        seq = x
        for _ in range(3):
            nxt = logits.argmax(-1)
            seq = torch.cat([seq, nxt], dim=1)
            step_logits = m.step(nxt)
            full = m(seq)
            assert torch.allclose(step_logits[:, 0], full[:, -1],
                                  atol=1e-5, rtol=1e-5)
            logits = step_logits


def test_step_input_validation():
    m = model(vision=False)
    with torch.no_grad():
        m.prefill(ids(rows=2, t=5))
    bad = [
        torch.tensor([1]),                       # 1-D
        torch.tensor([[1, 2], [3, 4]]),          # multi-token row
        torch.tensor([[1]]),                     # batch mismatch
    ]
    for tok in bad:
        with pytest.raises(ValueError):
            with torch.no_grad():
                m.step(tok)


def test_prefill_step_refused_in_training_mode():
    """The cache skips training-side updates (router bias, aux losses) —
    running it under train() would silently corrupt paired experiments."""
    m = model(vision=False)
    m.train()
    with pytest.raises(RuntimeError, match='inference-only'):
        with torch.no_grad():
            m.prefill(ids(rows=1, t=4))
    m.eval()
    with torch.no_grad():
        m.prefill(ids(rows=1, t=4))
    m.train()
    with pytest.raises(RuntimeError, match='inference-only'):
        with torch.no_grad():
            m.step(torch.tensor([[1]]))


def test_generate_eos_stops_early_and_matches_reference():
    """eos_token_id halts once every row emits it (token kept); both
    decode paths truncate identically."""
    m = model(vision=False)
    x = ids(rows=1, t=5)
    with torch.no_grad():
        eos = int(m.generate(x, 1)[0, -1])        # force a known eos
        cached = m.generate(x, 10, eos_token_id=eos)
        ref = m.generate(x, 10, use_cache=False, eos_token_id=eos)
    assert torch.equal(cached, ref)
    assert cached.shape[1] <= 6                  # stopped right after eos
    assert int(cached[0, -1]) == eos


def test_generate_without_eos_unchanged():
    m = model(vision=False)
    x = ids(rows=1, t=5)
    with torch.no_grad():
        a = m.generate(x, 6, eos_token_id=None)
        b = m.generate(x, 6)
    assert torch.equal(a, b)


def test_step_rejects_moved_model_cache():
    """A cache populated on one device is stale after model.to() — step
    must fail loudly rather than gather across devices."""
    m = model(vision=False)
    with torch.no_grad():
        m.prefill(ids(rows=1, t=5))
    m._cache['device'] = torch.device('meta')   # simulate a post-move stale cache
    with pytest.raises(RuntimeError, match='moved devices'):
        with torch.no_grad():
            m.step(torch.tensor([[1]]))


def test_generate_temperature_zero_is_greedy():
    """temperature=None and temperature=0 both mean argmax — identical
    output on both decode paths."""
    m = model(vision=False)
    x = ids(rows=1, t=5)
    with torch.no_grad():
        base = m.generate(x, 6)
        for kw in (dict(temperature=0.0), dict(temperature=None)):
            assert torch.equal(m.generate(x, 6, **kw), base)
            assert torch.equal(m.generate(x, 6, use_cache=False, **kw), base)


def test_generate_temperature_samples_valid_ids():
    """temperature>0 samples softmax(logits/T): prompt prefix preserved,
    ids in range, deterministic under a fixed seed."""
    m = model(vision=False)
    x = ids(rows=2, t=5)
    with torch.no_grad():
        torch.manual_seed(7)
        a = m.generate(x, 6, temperature=1.0)
        torch.manual_seed(7)
        b = m.generate(x, 6, temperature=1.0)
        c = m.generate(x, 6, temperature=1.0, use_cache=False)
    assert torch.equal(a, b)                       # same seed, same draw
    assert torch.equal(a[:, :5], x)                # prompt prefix intact
    assert c.shape == a.shape
    assert int(a[:, 5:].min()) >= 0 and int(a[:, 5:].max()) < m.cfg.vocab_size


def test_step_respects_max_seq_len():
    """A populated cache must not decode past the configured context
    bound — the same guard KimiK3Backbone.forward carries. Without it a
    manual prefill/step loop runs rope positions beyond the trained
    range with no error (generate()'s own loop breaks instead)."""
    m = model(vision=False, max_seq_len=8)
    x = ids(rows=1, t=6)
    with torch.no_grad():
        m.prefill(x)                                  # pos -> 6
        m.step(torch.tensor([[1]]))                   # 6+1 <= 8 -> pos 7
        m.step(torch.tensor([[1]]))                   # 7+1 <= 8 -> pos 8
        with pytest.raises(ValueError, match='context bound'):
            m.step(torch.tensor([[1]]))               # 8+1 > 8


def test_generate_in_training_mode_uses_reference_path():
    """The cache is inference-only: a training-mode generate must take the
    re-encoding path (per-token MoE bias updates would see a different
    token count per step)."""
    m = model(vision=False)
    m.train()
    x = ids(rows=1, t=5)
    with patch.object(LoopTransformer, '_generate_cached',
                      side_effect=AssertionError('cache used in training')):
        with torch.no_grad():
            a = m.generate(x, 3)
            b = m.generate(x, 3, use_cache=True)
    assert torch.equal(a, b)


def test_cache_state_dict_invariant():
    """Pairing safety: the cache lives in plain attributes — a cached
    generate must not touch parameters or the state dict."""
    m = model(vision=False)
    before = {k: v.clone() for k, v in m.state_dict().items()}
    with torch.no_grad():
        m.generate(ids(rows=1, t=6), 5)
    after = m.state_dict()
    assert set(after) == set(before)
    for k in before:
        assert torch.equal(after[k], before[k]), k


def test_exec_plan_covers_all_executions_and_dca_rows():
    """The cache plan must enumerate exactly one entry per block execution,
    e matching the rt['e'] convention that indexes dca_b/dca_w/carve rows."""
    m = model(vision=False)
    m.reset_cache()
    plan = m._plan
    execs = plan['pre'] + plan['l1'] + plan['l2'] + plan['cod']
    assert len(execs) == 3 + 4 + 4 + 3        # tiny: 14 executions
    assert [pe['e'] for pe in execs] == list(range(14))
    # pass-2 two-bank layers read the SAME layer's pass-1 latents
    for j, pe in enumerate(plan['l2']):
        assert pe['bankA_e'] == len(plan['pre']) + j
    # leaders keep index history; l2 never indexes
    for pe in execs:
        if pe['kind'] == 'l2':
            assert pe['lookup'][0] == 'l1'


def test_loop1_ablation_writes_no_bank_latents():
    """loop_passes=1 must not pay bank-A latent storage: a pass 2 that
    never runs consumes nothing (fixed — need_kv previously ignored
    loop_passes)."""
    m = model(vision=False, loop_passes=1)
    captured = []
    orig = type(m.loop[0]).forward
    def spy(self, x, pos, indices, valid, **kw):
        captured.append(kw.get('need_kv'))
        return orig(self, x, pos, indices, valid, **kw)
    with patch.object(type(m.loop[0]), 'forward', spy):
        with torch.no_grad():
            m(ids(rows=1, t=10))
    assert captured and not any(captured)


def test_config_has_no_dead_carve_knobs():
    """The abandoned first carve sketch left a duplicate field (its
    docstring described machinery that was never implemented) and a
    never-read carve_pressure knob — both removed."""
    names = [f.name for f in fields(LoopTFConfig)]
    assert names.count('carve') == 1
    assert 'carve_pressure' not in names


def test_config_rejects_bad_mode_enums():
    """router_mode/attnres_mode were unvalidated: a typo silently fell
    back to the default branch (getattr(...) == 'quantile' -> False).
    Validation now rejects unknown modes before weight allocation."""
    for bad in (dict(router_mode='typo'), dict(attnres_mode='typo')):
        with pytest.raises(ValueError):
            model(vision=False, **bad)
    m = model(vision=False, router_mode='quantile', attnres_mode='dca')
    assert m is not None


def test_generate_rejects_negative_temperature():
    m = model(vision=False)
    with pytest.raises(ValueError, match='temperature'):
        with torch.no_grad():
            m.generate(ids(rows=1, t=4), 3, temperature=-0.5)


def test_indexer_gate_flows_main_loss_grad():
    """indexer_gate exists to train the indexer from the main loss despite
    discrete top-k selection. Pin the mechanism: every indexer weight
    carries a nonzero gradient after a forward+sum backward."""
    m = model(vision=False, indexer_gate=True)
    m.train()
    m(ids(rows=2, t=12)).sum().backward()
    idx_params = [(n, p) for n, p in m.named_parameters()
                  if 'indexer' in n]
    assert idx_params and all(
        p.grad is not None and p.grad.abs().sum() > 0
        for n, p in idx_params)


def test_indexer_gate_off_has_no_gate_term():
    """With the flag off the block's entry carries gate=None -- no bias may
    reach the attention scores."""
    m = model(vision=False, indexer_gate=False)
    entries = []
    for blk in m.prelude:
        if blk.indexer is not None:
            _, e = blk(torch.randn(1, 8, m.cfg.d_model),
                       0, None, None, run_indexer=True)
            entries.append(e)
    assert entries and all(e['gate'] is None for e in entries)
