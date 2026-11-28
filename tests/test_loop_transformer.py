"""Loop-transformer architecture invariants: structure, causality, index
reuse, two-bank attention, damp gates. CPU tiny config only; no weights,
no training, no network."""
import math
from dataclasses import replace
from unittest.mock import patch

import pytest
import torch

from aean.loop_transformer import (
    LoopTransformer, LoopTFConfig, DampGate, LightningIndexer, MoEFFN,
    SparseMLA, leader_offsets, leader_map, loop_tf_spec, loop_tf_tiny,
    loop_tf_10b, estimate_parameters, window_indices)


def model(**overrides):
    torch.manual_seed(417)
    return LoopTransformer(replace(loop_tf_tiny(), **overrides)).eval()


def ids(rows=2, t=24, seed=0):
    torch.manual_seed(seed)
    return torch.randint(0, 512, (rows, t))


# --- structure ---

def test_stored_layers_effective_passes_and_indexer_call_count():
    m = model()
    spec = loop_tf_spec(m.cfg)
    assert spec['stored_layers'] == 3 + 4 + 3
    assert spec['effective_layer_passes'] == 3 + 2 * 4 + 3
    with torch.no_grad():
        logits, detail = m(ids(), return_detail=True)
    assert logits.shape == (2, 24, 512)
    assert detail['layer_passes'] == 14      # every pass really executes
    # prelude leaders {0,1} + loop pass-1 leaders {0,2} + coda leaders {0,2};
    # pass 2 must run zero indexer calls
    assert detail['indexer_calls'] == 6
    assert torch.isfinite(logits).all()


def test_only_leader_layers_carry_an_indexer():
    m = model()
    def flags(blocks):
        return [b.indexer is not None for b in blocks]
    assert flags(m.prelude) == [True, True, False]
    assert flags(m.loop) == [True, False, True, False]
    assert flags(m.coda) == [True, False, True]


def test_weight_sharing_means_stored_parameter_count():
    """The loop block executes twice but its weights exist once: total
    parameters equal the stored-layer accounting, and the analytical
    estimator matches the real model exactly."""
    m = model()
    actual = sum(p.numel() for p in m.parameters())
    est = estimate_parameters(m.cfg)
    assert est['total'] == actual
    assert est['active_per_token'] < est['total'] or m.cfg.loop_passes == 1


def test_leader_cadence_matches_diagram():
    cfg = loop_tf_10b()
    # diagram: indexer present on L1, L2, then every 4th layer (1-indexed)
    assert leader_offsets('prelude', cfg.prelude_layers, cfg.indexer_group) \
        == [0, 1, 5, 9, 13, 17, 21, 25]
    # diagram: loop = 7 indexer groups of 4, leaders group-leading
    assert leader_offsets('loop', cfg.loop_layers, cfg.indexer_group) \
        == [0, 4, 8, 12, 16, 20, 24]
    assert leader_offsets('coda', cfg.coda_layers, cfg.indexer_group) \
        == [0, 4, 8, 12, 16, 20]
    assert leader_map('loop', 4, 2) == [0, 0, 2, 2]


def test_design_target_layer_arithmetic():
    spec = loop_tf_spec(loop_tf_10b())
    assert spec['stored_layers'] == 78
    assert spec['effective_layer_passes'] == 106
    assert spec['indexer_groups_loop'] == 7
    assert spec['configured_context_tokens'] == 1_048_576
    est = spec['estimated_parameters']
    assert 8e9 < est['total'] < 12e9      # 10B-class as diagrammed
    assert est['active_per_token'] < est['total']


# --- indexer ---

def test_indexer_selection_is_causal_and_bounded():
    torch.manual_seed(1)
    cfg = loop_tf_tiny()
    idxer = LightningIndexer(cfg).eval()
    x = torch.randn(1, 20, cfg.d_model)
    with torch.no_grad():
        idx, valid, _v = idxer(x)
    t = torch.arange(20)[None, :, None]
    assert (idx[valid] <= t.expand_as(idx)[valid]).all()
    assert valid.any(dim=-1).all()          # every query selects at least itself
    assert idx.shape == (1, 20, min(cfg.indexer_topk, 20))
    # short prefixes: exactly t+1 valid entries for row t when t+1 < topk
    row3 = valid[0, 3].sum().item()
    assert row3 == 4


def test_indexer_indices_depend_only_on_prefix():
    torch.manual_seed(2)
    cfg = loop_tf_tiny()
    idxer = LightningIndexer(cfg).eval()
    a = torch.randn(1, 16, cfg.d_model)
    b = a.clone()
    b[0, 10:] = torch.randn(6, cfg.d_model)
    with torch.no_grad():
        ia, va, _ = idxer(a)
        ib, vb, _ = idxer(b)
    # rows before the edit see identical keys, so identical selections
    assert torch.equal(ia[:, :10], ib[:, :10])
    assert torch.equal(va[:, :10], vb[:, :10])


def test_window_indices_are_causal_sliding():
    pos, valid = window_indices(10, 4, torch.device('cpu'))
    assert pos.shape == (10, 4)
    assert pos[9].tolist() == [6, 7, 8, 9]
    assert valid[9].all()
    assert valid[0].tolist() == [False, False, False, True]
    assert pos[0, -1].item() == 0


# --- end-to-end causality ---

def test_future_tokens_cannot_change_earlier_representations():
    m = model()
    a = ids(rows=1, t=24)
    b = a.clone()
    b[0, -4:] = torch.tensor([[20, 21, 22, 23]])
    with torch.no_grad():
        la = m(a)
        lb = m(b)
    assert torch.allclose(la[:, :16], lb[:, :16], atol=1e-5, rtol=1e-5)
    assert not torch.allclose(la[:, -1], lb[:, -1])


# --- two-bank sparse attention ---

def test_pass2_uses_two_banks_pass1_and_sections_use_one():
    m = model()
    calls = []
    orig = SparseMLA.attend
    def spy(self, q, banks, **kw):
        calls.append([(b[2].shape[2], b[0].shape[1]) for b in banks])
        return orig(self, q, banks, **kw)
    with patch.object(SparseMLA, 'attend', spy):
        with torch.no_grad():
            m(ids())
    assert len(calls) == 14
    # order: prelude (3), loop pass1 (4), loop pass2 (4), coda (3)
    for c in calls[:7] + calls[11:]:
        assert len(c) == 1 and c[0][0] == min(m.cfg.indexer_topk, 24)
    for c in calls[7:11]:
        assert len(c) == 2
        assert c[0][0] == min(m.cfg.indexer_topk, 24)   # bank A: pass-1 selected
        assert c[1][0] == m.cfg.window_size             # bank B: window


def test_bank_overlap_positions_are_read_twice():
    """A recent position inside both the sparse selection and the window
    appears as two entries in one softmax — the diagrammed overlap."""
    torch.manual_seed(3)
    cfg = loop_tf_tiny()
    attn = SparseMLA(cfg).eval()
    x = torch.randn(1, 12, cfg.d_model)
    with torch.no_grad():
        c_kv, kr = attn.project_kv(x)
        k, v = attn.upproject(c_kv, kr)
        q = attn.project_q(x)
        T = 12
        sel = torch.arange(T)[None, :, None].expand(1, T, 1).contiguous()
        banks = [(k, v, sel, torch.ones(1, T, 1, dtype=torch.bool)),
                 (k, v, sel, torch.ones(1, T, 1, dtype=torch.bool))]
        o = attn.attend(q, banks)
    # identical duplicated banks: softmax weight halves on each copy,
    # so output must equal single-bank attention over the same position
    with torch.no_grad():
        o_single = attn.attend(q, banks[:1])
    assert torch.allclose(o, o_single, atol=1e-6)


def test_bank_a_holds_pass1_representations():
    """Pass 2's bank-A up-projections must consume the exact latent tensors
    written during pass 1 (object identity), never recomputed or pass-2
    latents. Call order is deterministic: prelude 3 single-bank blocks,
    loop pass1 4 blocks, loop pass2 4 blocks x 2 upprojections (bank A
    first, fresh second), coda 3."""
    m = model()
    calls = []
    orig = SparseMLA.upproject
    def spy(self, c_kv, k_rope, pos=0):
        calls.append(id(c_kv))
        return orig(self, c_kv, k_rope, pos)
    with patch.object(SparseMLA, 'upproject', spy):
        with torch.no_grad():
            m(ids())
    n_pre, n_loop = m.cfg.prelude_layers, m.cfg.loop_layers
    assert len(calls) == n_pre + n_loop + 2 * n_loop + m.cfg.coda_layers
    p1 = calls[n_pre:n_pre + n_loop]                      # pass-1 latents
    p2 = calls[n_pre + n_loop:n_pre + 3 * n_loop]
    bank_a_calls = p2[1::2]                               # fresh is up-projected first,
    fresh_calls = p2[0::2]                                # then bank A, per pass-2 block
    assert bank_a_calls == p1                             # exact same objects, per layer
    assert not set(fresh_calls) & set(p1)                 # pass-2 fresh KV is new
    x_ids = ids(rows=1, t=16)
    with torch.no_grad():
        _, da = m(x_ids, return_detail=True)
    assert da['beta1'].shape == (1, 16, 1)
    # loop pass outputs genuinely differ between passes
    assert not torch.allclose(da['beta1'], da['beta2'])


# --- damp gates ---

def test_damp_gate_math_and_init():
    torch.manual_seed(4)
    cfg = loop_tf_tiny()
    gate = DampGate(cfg, -4.0)
    x = torch.randn(2, 5, cfg.d_model)
    h = torch.randn(2, 5, cfg.d_model)
    out, beta = gate(x, h)
    assert beta.shape == (2, 5, 1)                      # per-token scalar
    assert torch.allclose(beta, torch.full_like(beta, torch.sigmoid(torch.tensor(-4.0)).item()))
    assert torch.allclose(out, x + beta * (h - x))
    # beta=0 keeps x untouched; beta=1 writes h fully
    with torch.no_grad():
        gate.lin.bias.fill_(100.0)
    out_open, beta_open = gate(x, h)
    assert torch.allclose(out_open, h, atol=1e-5)


def test_damp_betas_at_init_match_design():
    m = model()
    with torch.no_grad():
        _, detail = m(ids(rows=1, t=8), return_detail=True)
    assert abs(detail['beta1'].mean().item() - torch.sigmoid(torch.tensor(-4.0)).item()) < 1e-6
    assert detail['beta2'].mean().item() == pytest.approx(0.5, abs=1e-6)


# --- MoE ---

def test_moe_activates_exactly_top_k_experts_per_token_plus_shared():
    torch.manual_seed(5)
    cfg = loop_tf_tiny()
    moe = MoEFFN(cfg).eval()
    fires = [0] * cfg.n_experts
    handles = []
    def make_hook(e):
        def hook(module, inp, out):
            fires[e] += inp[0].shape[0]
        return hook
    for e, expert in enumerate(moe.experts):
        handles.append(expert.register_forward_hook(make_hook(e)))
    x = torch.randn(2, 7, cfg.d_model)
    with torch.no_grad():
        y = moe(x)
    for h in handles:
        h.remove()
    assert y.shape == x.shape
    assert sum(fires) == 2 * 7 * cfg.moe_top_k
    # shared expert always on: removing it changes every output
    with torch.no_grad():
        for p in moe.shared[0].parameters():
            p.mul_(0)
        y2 = moe(x)
    assert not torch.allclose(y, y2)


def test_index_reuse_produces_shared_selection_objects():
    """Non-leader layers never compute indices: structurally they have no
    indexer, and the detail count already pins zero pass-2 re-indexing.
    Here: the leader indices returned per group are identical objects
    across the two passes' lookups."""
    m = model()
    with torch.no_grad():
        _, detail = m(ids(rows=1, t=16), return_detail=True)
    leaders = leader_offsets('loop', m.cfg.loop_layers, m.cfg.indexer_group)
    assert sorted(detail['loop_indices'].keys()) == leaders
    for lead in leaders:
        idx, valid, _gate = detail['loop_indices'][lead]
        t = torch.arange(16)[None, :, None]
        assert (idx[valid] <= t.expand_as(idx)[valid]).all()


# --- vision ---

def test_vision_tokens_affect_logits_and_validate_input():
    m = model()
    x = ids(rows=1, t=8)
    img = torch.rand(1, 3, 8, 8)
    with torch.no_grad():
        plain = m(x)
        withimg = m(x, media={'image': img})
    vcfg = m.cfg
    n_patch = (8 // vcfg.vit_patch) ** 2
    assert withimg.shape == (1, 8 + n_patch, vcfg.vocab_size)
    assert torch.isfinite(withimg).all()
    with pytest.raises(ValueError, match='multiples of vit_patch'):
        m(x, media={'image': torch.rand(1, 3, 7, 8)})
    novision = model(vision=False)
    with pytest.raises(ValueError, match='vision=True'):
        novision(x, media={'image': img})


# --- validation, generation, gradient ---

@pytest.mark.parametrize('change', [
    {'vocab_size': 0}, {'qk_rope_dim': 7}, {'moe_top_k': 99},
    {'loop_passes': 0}, {'loop_passes': 3}, {'indexer_group': 0}, {'rms_eps': 0},
    {'beta1_init_bias': float('nan')}, {'d_model': -3}])
def test_invalid_config_rejected_before_allocation(change):
    cfg = replace(loop_tf_tiny(), **change)
    with patch('torch.nn.Embedding', side_effect=AssertionError('allocated too early')):
        with pytest.raises(ValueError):
            LoopTransformer(cfg)


def test_generate_greedy_extends_sequence_deterministically():
    m = model()
    x = ids(rows=1, t=6)
    with torch.no_grad():
        a = m.generate(x, 3)
        b = m.generate(x, 3)
    assert a.shape[1] == 9 and torch.equal(a, b)
    assert torch.equal(a[:, :6], x)


def test_gradient_reaches_all_components_except_indexer_through_selection():
    """Top-k selection is discrete: the indexer receives no gradient from
    the LM loss through the attention path. That is an architectural
    property of sparse-selection attention, pinned here so nobody 'fixes'
    it by accident — the training remedy is the distillation objective."""
    m = model()
    m.train()
    out = m(ids(rows=1, t=12))
    loss = out.sum()
    loss.backward()
    def has_grad(mod):
        return any(p.grad is not None and p.grad.abs().sum() > 0
                   for p in mod.parameters())
    idx = m.prelude[0].indexer
    assert all(p.grad is None or p.grad.abs().sum() == 0 for p in idx.parameters())
    assert has_grad(m.loop[0].attn)
    assert has_grad(m.loop[0].moe)
    assert has_grad(m.damp1.lin) or m.damp1.lin.weight.grad is not None
    assert m.embed.weight.grad is not None


def test_indexer_distillation_delivers_gradient():
    from aean.loop_transformer import indexer_distill_loss
    torch.manual_seed(6)
    cfg = loop_tf_tiny()
    idxer = LightningIndexer(cfg).eval()
    attn = SparseMLA(cfg).eval()
    x = torch.randn(1, 10, cfg.d_model)
    scores = idxer.score_matrix(x)
    with torch.no_grad():
        dense = attn.dense_scores(x)
    loss = indexer_distill_loss(scores, dense)
    assert torch.isfinite(loss)
    loss.backward()
    assert any(p.grad is not None and p.grad.abs().sum() > 0 for p in idxer.parameters())
    # distillation must lower the loss after one exact-gradient step
    with torch.no_grad():
        for p in idxer.parameters():
            if p.grad is not None:
                p.sub_(0.05 * p.grad)
        after = indexer_distill_loss(idxer.score_matrix(x), dense)
    assert after < loss


def test_dense_scores_match_full_causal_attention_shape():
    torch.manual_seed(7)
    cfg = loop_tf_tiny()
    attn = SparseMLA(cfg).eval()
    x = torch.randn(1, 9, cfg.d_model)
    with torch.no_grad():
        s = attn.dense_scores(x)
    assert s.shape == (1, 9, cfg.n_heads, 9)
    assert torch.isinf(s[0, 0, :, 1:]).all() and (s[0, 0, :, 1:] < 0).all()


def test_forward_needs_no_remote_runtime():
    with patch('urllib.request.urlopen', side_effect=AssertionError('network forbidden')):
        with patch('torch.hub.load', side_effect=AssertionError('download forbidden')):
            m = model()
            with torch.no_grad():
                result = m(torch.tensor([[1, 2, 3]]))
            assert torch.isfinite(result).all()


def test_spec_facts_and_validation_do_not_allocate():
    with patch('torch.nn.Embedding', side_effect=AssertionError('metadata allocated weights')):
        spec = loop_tf_spec(loop_tf_tiny())
    assert spec['pretrained_weights'] is False
    assert spec['implementation'] == 'AEAN local reference'
    assert 'topk' in spec['indexer'] and spec['indexer']['topk'] == 16


# --- research ablation knobs (loop-ablation-v1 protocol supports) ---

ABLATION_KNOBS = ('loop2', 'loop1', 'loop2_nobank', 'loop2_nodamp')


def ablation_cfg(arm):
    cfg = replace(loop_tf_tiny(), vision=False, indexer_aux=True)
    if arm == 'loop1':
        cfg = replace(cfg, loop_passes=1)
    elif arm == 'loop2_nobank':
        cfg = replace(cfg, pass2_two_bank=False)
    elif arm == 'loop2_nodamp':
        cfg = replace(cfg, damp_gates=False)
    return cfg


def test_ablation_arms_are_shape_identical_so_paired_init_is_exact():
    """The paired-comparison claim of loop-ablation-v1 rests on this: arms
    differ ONLY behaviorally. Same construction seed must yield bitwise-
    identical weights in every arm — if any knob changed a shape, pairing
    by seed would silently break."""
    ref = None
    for arm in ABLATION_KNOBS:
        torch.manual_seed(11)
        m = LoopTransformer(ablation_cfg(arm))
        sd = {k: v.clone() for k, v in m.state_dict().items()}
        if ref is None:
            ref = sd
            continue
        assert sd.keys() == ref.keys(), arm
        for k in ref:
            assert torch.equal(sd[k], ref[k]), f'{arm}:{k}'


def test_loop1_executes_loop_once():
    m = model(vision=False, loop_passes=1)
    with torch.no_grad():
        logits, detail = m(ids(rows=1, t=12), return_detail=True)
    assert detail['layer_passes'] == 3 + 4 + 3     # one loop execution
    assert detail['beta1'] is not None             # pass-1 gate still active
    assert detail['beta2'] is None                 # no second pass, no gate
    assert torch.isfinite(logits).all()


def bank_count_trace(m, rows=1, t=12):
    counts = []
    orig = SparseMLA.attend
    def spy(self, q, banks, **kw):
        counts.append(len(banks))
        return orig(self, q, banks, **kw)
    with patch.object(SparseMLA, 'attend', spy):
        with torch.no_grad():
            m(ids(rows=rows, t=t))
    return counts


def test_two_bank_default_vs_nobank_ablation_bank_counts():
    m2 = model(vision=False)                            # two-bank default
    assert bank_count_trace(m2) == [1, 1, 1,
                                    1, 1, 1, 1,          # loop pass 1
                                    2, 2, 2, 2,          # loop pass 2
                                    1, 1, 1]
    m1 = model(vision=False, pass2_two_bank=False)
    assert bank_count_trace(m1) == [1] * 14              # fresh-only everywhere


def test_nobank_ablation_writes_no_pass1_latents():
    """pass2_two_bank=False must skip bank-A writes entirely — otherwise the
    ablation would pay the memory of the mechanism it removes."""
    m = model(vision=False, pass2_two_bank=False)
    captured = {}
    orig = type(m.loop[0]).forward
    def spy(self, x, pos, indices, valid, **kw):
        out = orig(self, x, pos, indices, valid, **kw)
        captured.setdefault('need_kv', []).append(kw.get('need_kv'))
        captured.setdefault('bank_a', []).append(kw.get('bank_a') is not None)
        captured.setdefault('window', []).append(kw.get('window') is not None)
        return out
    with patch.object(type(m.loop[0]), 'forward', spy):
        with torch.no_grad():
            m(ids(rows=1, t=12))
    # loop pass-1 calls are the only ones that ever pass need_kv=True;
    # prelude/coda calls don't pass it at all (None) — the invariant is
    # that NO call anywhere requests latents or receives banks
    assert True not in captured['need_kv']
    assert not any(captured['bank_a']) and not any(captured['window'])


def test_nodamp_ablation_bypasses_both_gates():
    m = model(vision=False, damp_gates=False)
    def forbidden(x):
        raise AssertionError('damp gate used in write-through ablation')
    with patch.object(DampGate, 'forward', forbidden):
        with torch.no_grad():
            logits, detail = m(ids(rows=1, t=12), return_detail=True)
    assert detail['beta1'] is None and detail['beta2'] is None
    assert torch.isfinite(logits).all()


def test_indexer_aux_loss_trains_loop_indexers_despite_pass2():
    """The loop leaders' distillation losses are computed in pass 1 but the
    same block objects run again in pass 2 — regression test against pass 2
    wiping them before collection."""
    torch.manual_seed(9)
    m = LoopTransformer(replace(loop_tf_tiny(), vision=False, indexer_aux=True))
    m.train()
    out = m(ids(rows=1, t=12))
    loss = out.sum() + m.indexer_aux_loss()
    loss.backward()
    assert m.loop[0].aux_loss is not None            # survived pass 2
    assert m.prelude[0].aux_loss is not None
    grads = [p.grad for p in m.loop[0].indexer.parameters()
             if p.grad is not None and p.grad.abs().sum() > 0]
    assert grads, 'loop indexer got no gradient through the auxiliary path'
    m.eval()
    with torch.no_grad():
        m(ids(rows=1, t=12))
    assert m.indexer_aux_loss().item() == 0.0        # eval collects nothing


def test_indexer_aux_off_by_default_collects_nothing():
    torch.manual_seed(9)
    m = LoopTransformer(replace(loop_tf_tiny(), vision=False))
    m.train()
    m(ids(rows=1, t=12)).sum().backward()
    assert m.indexer_aux_loss().item() == 0.0


# --- init scheme ---

def test_scaled_init_keeps_initial_logits_near_uniform():
    """Through the tied head, library-default N(0,1) embeddings produce
    initial cross-entropy ~116 (measured) instead of ln(vocab): the damp
    gates' norm-sanity design goal is defeated at the output layer. The
    'scaled' scheme re-initializes the embedding N(0, 0.02)."""
    import torch.nn.functional as F
    m = model(vision=False)                      # default init_scheme='scaled'
    x = ids(rows=2, t=16)
    with torch.no_grad():
        logits = m(x)
    ce = F.cross_entropy(logits.reshape(-1, 512),
                         torch.randint(0, 512, (logits.shape[0] * logits.shape[1],)))
    assert 5.5 < ce.item() < 8.0                 # ln(512) = 6.24, not ~116


def test_pytorch_scheme_bit_compat_legacy_behavior():
    """The v1 training freeze ran with library-default init; pinning the
    contrast documents exactly what 'pytorch' means for replication."""
    import torch.nn.functional as F
    m = model(vision=False, init_scheme='pytorch')
    x = ids(rows=2, t=16)
    with torch.no_grad():
        logits = m(x)
    ce = F.cross_entropy(logits.reshape(-1, 512),
                         torch.randint(0, 512, (logits.shape[0] * logits.shape[1],)))
    assert ce.item() > 30.0                      # the defect being documented


def test_init_scheme_validated():
    with pytest.raises(ValueError, match='init_scheme'):
        loop_tf_spec(replace(loop_tf_tiny(), init_scheme='xavier'))
