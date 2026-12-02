"""K3-parity options, inference cache, modalities, tool calling, weights.

Everything here runs locally on CPU with random weights -- these tests
check mechanics (shapes, equivalence, gating), not learned capability.
"""
from dataclasses import replace
from unittest.mock import patch

import pytest
import torch

from aean import (AEANModel, KimiK3Backbone, kimi_k3_compact, generate,
                  encode_windows, parse_tool_calls, ToolRegistry, run_calls,
                  save_checkpoint, load_checkpoint, ExternalK3Provider)


def parity_cfg(**kw):
    base = dict(kda_conv_size=4, kda_full_rank_gate=True, kda_gate_space='log',
                mla_q_lora_rank=32, qk_nope_dim=16, qk_rope_dim=16,
                v_head_dim=24, moe_router_act='sigmoid', moe_group_topk=4,
                moe_topk_group=2, latent_moe_norm=True, moe_aux_free=True,
                attn_res_block=4, untied_lm_head=True, n_shared=2)
    base.update(kw)
    return replace(kimi_k3_compact(), **base)


def model(cfg=None):
    torch.manual_seed(41)
    return AEANModel(cfg or kimi_k3_compact()).eval()


def test_parity_options_construct_and_forward():
    m = model(parity_cfg())
    out = m(torch.tensor([[1, 2, 3, 4, 5, 6]]))
    assert out['logits'].shape == (1, 6, m.cfg.vocab_size)
    assert torch.isfinite(out['logits']).all()
    info = m.backbone_info()['k3_parity']
    assert info['full_rank_gate'] and info['q_lora_rank'] == 32
    assert m.lm_head.weight is not m.embed.weight   # untied


def test_full_rank_chunked_matches_recurrent():
    """The per-channel-decay UT transform is exact: it must equal the
    recurrent reference even for alpha < 1."""
    cfg = parity_cfg(kda_gate_space='sigmoid', kda_decay_floor=0.9)
    ref, ch = model(cfg), model(cfg)
    ch.load_state_dict(ref.state_dict())
    for b in ch.blocks:
        if not b.is_mla:
            b.attn.chunk_size = 8
    x = torch.randint(0, 512, (1, 40))
    with torch.no_grad():
        a, b_ = ref(x)['logits'], ch(x)['logits']
    assert (a - b_).abs().max().item() < 1e-3


@pytest.mark.parametrize('cfg', [None, parity_cfg()])
def test_incremental_cache_matches_full_forward(cfg):
    m = model(cfg)
    ids = torch.tensor([[1, 2, 3, 4, 5, 6]])
    cache = m.new_cache(1, ids.device)
    with torch.no_grad():
        m(ids, cache=cache, use_cache=True)
        step = m(torch.tensor([[9]]), cache=cache, use_cache=True)
        full = m(torch.cat([ids, torch.tensor([[9]])], 1))
    assert (step['logits'][:, -1]
            - full['logits'][:, -1]).abs().max().item() < 1e-4


def test_incremental_cache_matches_full_forward_batch2():
    m = model()
    ids = torch.tensor([[1, 2, 3, 4, 5, 6],
                        [6, 5, 4, 3, 2, 1]])
    nxt = torch.tensor([[9], [8]])
    cache = m.new_cache(2, ids.device)
    with torch.no_grad():
        m(ids, cache=cache, use_cache=True)
        step = m(nxt, cache=cache, use_cache=True)
        full = m(torch.cat([ids, nxt], 1))
    assert (step['logits'][:, -1]
            - full['logits'][:, -1]).abs().max().item() < 1e-4


def test_generate_appends_tokens_and_respects_eos():
    m = model()
    ids = torch.tensor([[3, 1, 4]])
    out = m.generate(ids, max_new_tokens=5, temperature=0.0)
    assert out.shape[1] <= 8 and torch.equal(out[:, :3], ids)
    out2 = m.generate(ids, max_new_tokens=5, temperature=0.0)
    assert torch.equal(out, out2)                    # greedy is deterministic


def test_state_prefill_conditions_continuation_and_is_rejected_mid_decode():
    """state= is consumed during prefill (cache.pos == 0): it must
    change the continuation logits and be rejected once decoding has
    begun -- never silently dropped."""
    m = model()
    ids = torch.tensor([[3, 1, 4]])
    s = torch.zeros(1, 1, 19)
    with torch.no_grad():
        with_state = m(ids, state=s)['logits'][:, -1]
        without = m(ids)['logits'][:, -1]
    assert not torch.allclose(with_state, without)
    out = m.generate(ids, max_new_tokens=4, temperature=0.0, state=s)
    assert out.shape[1] <= 7 and torch.equal(out[:, :3], ids)
    cache = m.new_cache(1, ids.device)
    with torch.no_grad():
        m(ids, cache=cache, use_cache=True)
        with pytest.raises(ValueError, match='prefill'):
            m(ids[:, :1], state=s, cache=cache, use_cache=True)


def test_media_encoders_append_tokens():
    m = model(parity_cfg(media_encoders=True, media_tokens=3, media_patch=8))
    ids = torch.tensor([[1, 2, 3, 4]])
    base = m(ids)
    img = m(ids, media={'image': torch.randn(1, 3, 16, 16)})
    aud = m(ids, media={'audio': torch.randn(1, 64, 32)})
    vid = m(ids, media={'video': torch.randn(1, 2, 3, 16, 16)})
    assert img['logits'].shape[1] == 4 + 3
    assert aud['logits'].shape[1] == 4 + 3
    assert vid['logits'].shape[1] == 4 + 3
    assert not torch.equal(base['logits'], img['logits'])
    with pytest.raises(ValueError):
        model().forward(ids, media={'image': torch.randn(1, 3, 16, 16)})


def test_long_document_windowed_encoding():
    m = model()
    w = encode_windows(m, torch.randint(0, 512, (1, 20)), window=8, stride=6)
    assert w['doc'].shape == (1, m.cfg.d_model) and w['n_windows'] == 3
    with pytest.raises(ValueError):
        encode_windows(m, torch.randint(0, 512, (1, 10)), pool='sum')


def test_tool_call_parse_and_approval_gate(tmp_path):
    text = ('thinking\n```tool\n{"name":"safe_calc","args":{"expr":"2+3"}}\n'
            '```\n```tool\n{"name":"draft_write","args":{"path":"a.txt",'
            '"text":"hi"}}\n```\n```tool\n{bad json}\n```')
    calls = parse_tool_calls(text)
    assert len(calls) == 3 and calls[0]['name'] == 'safe_calc'
    assert 'error' in calls[2]
    from aean import default_registry
    reg = default_registry(str(tmp_path))
    res = run_calls(calls, reg)
    assert res[0]['status'] == 'executed' and res[0]['result']['value'] == 5
    assert res[1]['status'] == 'executed'            # draft_write is local
    assert res[2]['status'] == 'rejected'
    res2 = run_calls([{'name': 'run_python', 'args': {'code': 'print(1)'}}],
                    reg)
    assert res2[0]['status'] == 'needs_approval'     # side-effect tool gated
    res3 = run_calls([{'name': 'run_python', 'args': {'code': 'print(1)'}}],
                    reg, approved=('run_python',))
    assert res3[0]['status'] == 'executed' and '1' in res3[0]['result']['stdout']


def test_run_python_jail_and_timeout(tmp_path):
    from ops.adapters import make_run_python
    rp = make_run_python(str(tmp_path), timeout=5)
    with pytest.raises(PermissionError):
        rp({'code': 'pass', 'cwd': '..'})
    r = rp({'code': 'import os;print(os.getcwd())'})
    assert str(tmp_path) in r['stdout']
    # a timed-out run must SAY so — returncode None + empty stdout is
    # indistinguishable from a clean empty run without the flag
    rp_t = make_run_python(str(tmp_path), timeout=0.5)
    t = rp_t({'code': 'import time;time.sleep(5)'})
    assert t.get('timed_out') is True and t['returncode'] is None


def test_checkpoint_roundtrip(tmp_path):
    m = model(parity_cfg(media_encoders=True))
    path = str(tmp_path / 'ck.pt')
    save_checkpoint(m, path, {'tag': 'parity'})
    loaded, meta = load_checkpoint(path)
    assert meta['tag'] == 'parity'
    assert loaded.state_dict().keys() == m.state_dict().keys()
    ids = torch.tensor([[1, 2, 3]])
    with torch.no_grad():
        assert torch.equal(m(ids)['logits'], loaded(ids)['logits'])


def test_checkpoint_bundles_tokenizer_identity(tmp_path):
    """Token ids are meaningless without their vocabulary: a checkpoint
    saved with a ByteBPE must carry it -- and its fingerprint -- so a
    reload can verify token ids mean exactly what training meant."""
    from aean.tokenizer import ByteBPE
    from training.pipeline import save_ckpt, load_ckpt, tokenizer_from_meta
    m = model()
    tok = ByteBPE()
    tok.train(['the founder raised the seed round'] * 3,
              target_vocab=270)
    path = str(tmp_path / 'ck.pt')
    save_ckpt(m, m.cfg, path, {'tag': 't'}, tokenizer=tok)
    _, meta = load_ckpt(path)
    tok2 = tokenizer_from_meta(meta)
    assert tok2 is not None and tok2.merges == tok.merges
    assert tok2.encode('the founder') == tok.encode('the founder')
    assert meta['tokenizer_sha256'] == tok.fingerprint()


def test_checkpoint_untrusted_pickle_requires_optin(tmp_path):
    """A pickle containing a non-primitive object fails the safe
    load path and only loads under the explicit untrusted opt-in."""
    path = str(tmp_path / 'evil.pt')
    torch.save({'state': {}, 'cfg': {}, 'gadget': object()}, path)
    with pytest.raises(RuntimeError, match='allow_untrusted'):
        load_checkpoint(path)
    ck = torch.load(path, weights_only=False)   # caller-owned choice
    assert 'gadget' in ck


def test_external_provider_refuses_without_endpoint():
    p = ExternalK3Provider(endpoint=None, api_key=None)
    import os
    os.environ.pop('AEAN_K3_ENDPOINT', None)
    assert not p.available()
    with pytest.raises(RuntimeError, match='endpoint'):
        p.generate('hello')


def test_external_provider_rejects_oversized_response():
    """A K3 endpoint returning more than the size bound fails closed
    instead of being buffered into memory."""
    import aean.weights as w
    from unittest.mock import patch

    class _Resp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return self._data if n < 0 else self._data[:n]

    p = ExternalK3Provider(endpoint="http://127.0.0.1:1")
    with patch("aean.weights._MAX_RESPONSE", 16),             patch("aean.weights.urllib.request.urlopen",
                  return_value=_Resp(b" " * 64)):
        with pytest.raises(ValueError, match="size bound"):
            p.generate("hello")


@pytest.mark.parametrize('change', [
    {'kda_conv_size': 1}, {'kda_gate_space': 'cubic'},
    {'kda_log_gate_lb': 0.5},
    {'qk_rope_dim': 15, 'qk_nope_dim': 16}, {'moe_router_act': 'tanh'},
    {'moe_group_topk': 3}, {'moe_group_topk': 4, 'moe_topk_group': 8},
    {'moe_group_topk': 4, 'moe_topk_group': 1, 'top_k': 8},
    {'glu_act': 'silu'}, {'attn_res_mode': 'mix'}, {'situ_beta1': -1},
    {'kda_alpha_rank': -1},
])
# NOTE: qk_nope_dim alone is now a VALID option (mla_full_nope)
def test_invalid_parity_options_rejected(change):
    with pytest.raises(ValueError):
        KimiK3Backbone(replace(kimi_k3_compact(), **change))


def extract_cfg(**kw):
    """Tech-report-extracted K3 details, all on at once."""
    base = dict(glu_act='situ', moe_qb=True, shared_full_width=True,
                attn_res_mode='k3', attn_res_block=3, kda_alpha_rank=16,
                kda_gate_space='log', kda_out_norm=True, kda_l2q=True,
                kda_conv_size=4, kda_full_rank_gate=True,
                mla_full_nope=True, final_mla=True,
                moe_router_act='sigmoid', n_shared=2, moe_aux_free=True)
    base.update(kw)
    return replace(kimi_k3_compact(), **base)


def test_extracted_k3_details_forward_and_cache():
    m = model(extract_cfg())
    ids = torch.tensor([[1, 2, 3, 4, 5, 6]])
    out = m(ids)
    assert out['logits'].shape == (1, 6, m.cfg.vocab_size)
    assert torch.isfinite(out['logits']).all()
    cache = m.new_cache(1, ids.device)
    with torch.no_grad():
        m(ids, cache=cache, use_cache=True)
        step = m(torch.tensor([[9]]), cache=cache, use_cache=True)
        full = m(torch.cat([ids, torch.tensor([[9]])], 1))
    assert (step['logits'][:, -1]
            - full['logits'][:, -1]).abs().max().item() < 1e-4


def test_situ_glu_exact_form():
    """SiTU-GLU(x) = [b1*tanh(Wg x/b1)*sigmoid(Wg x)] * [b2*tanh(Wu x/b2)]."""
    from aean.blocks import SiTU_GLU
    cfg = extract_cfg()
    g = SiTU_GLU(8, 16, 8, cfg)
    x = torch.randn(2, 3, 8)
    expected = g.down((4.0 * torch.tanh(g.gate(x) / 4.0)
                       * torch.sigmoid(g.gate(x)))
                      * (25.0 * torch.tanh(g.up(x) / 25.0)))
    assert torch.allclose(g(x), expected)
    # bounded product: |branch outputs| <= b1*b2 before down-projection
    big = torch.full((1, 1, 8), 1e4)
    assert g(big).abs().max() < 1e4


def test_quantile_balancing_moves_bias_toward_uniform():
    """QB sets next-step bias so each expert would get its target load."""
    m = model(extract_cfg())
    m.train()
    m(torch.randint(0, 512, (2, 32)))
    bias = [b.mlp.router_bias for b in m.blocks if b.is_moe][0]
    assert bias.abs().max() > 0
    assert abs(bias.mean().item()) < 1e-5          # recentered per Eq.14


def test_k3_attnres_sources_and_final_mla():
    m = model(extract_cfg())
    last = m.blocks[-1]
    from aean.attention import GatedMLA
    assert isinstance(last.attn, GatedMLA)           # final_mla
    assert not hasattr(last.attn_res, 'q')           # learned qvec, no proj
    assert hasattr(last.attn_res, 'qvec')
    assert hasattr(last.attn, 'k_rope') is False or \
        last.attn.rope_dim == 0                       # full NoPE


def test_per_head_muon_tags_and_step():
    m = model(extract_cfg(per_head_muon=True))
    from aean.optim import MuonClip
    opt = MuonClip(m.parameters(), lr=1e-3)
    out = m(torch.tensor([[1, 2, 3, 4]]))
    out['logits'].sum().backward()
    opt.step()                                        # no crash = ok
