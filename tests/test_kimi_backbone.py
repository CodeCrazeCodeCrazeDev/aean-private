"""Local architecture, causality and compatibility; no downloaded weights or training."""
from dataclasses import replace
from unittest.mock import patch

import pytest
import torch

from aean import AEANModel,KimiK3Backbone,kimi_k3_compact,backbone_spec
from aean.attention import KimiDeltaAttention,GatedMLA
from aean.blocks import LatentMoE,DenseFFN


def model():
    torch.manual_seed(317)
    return AEANModel(kimi_k3_compact()).eval()


def test_actual_hybrid_layers_are_the_selected_backbone():
    m=model()
    assert isinstance(m,KimiK3Backbone)
    assert sum(isinstance(b.attn,KimiDeltaAttention) for b in m.blocks)==6
    assert sum(isinstance(b.attn,GatedMLA) for b in m.blocks)==2
    assert isinstance(m.blocks[0].mlp,DenseFFN)
    assert all(isinstance(b.mlp,LatentMoE) for b in m.blocks[1:])
    info=m.backbone_info()
    assert info['architecture']=='kimi_k3_compact' and info['pretrained_moonshot_weights'] is False
    assert info['total_model_parameters']==2237393
    assert info['backbone_parameters']<info['total_model_parameters']


def test_backbone_standalone_and_model_share_exact_hidden_state_interface():
    m=model();b=KimiK3Backbone(m.cfg).eval()
    keys=set(b.state_dict())
    b.load_state_dict({k:v for k,v in m.state_dict().items() if k in keys},strict=True)
    ids=torch.tensor([[1,2,3,4]])
    with torch.no_grad():
        direct=b(ids);hidden=m.backbone(ids)
        out,prev=b(ids,return_prev=True)
    assert direct.shape==(1,4,m.cfg.d_model) and torch.equal(direct,hidden)
    assert len(prev)==m.cfg.n_layers and torch.equal(out,direct)


def test_future_tokens_cannot_change_earlier_representations():
    m=model();a=torch.tensor([[1,2,3,4,5,6]]);b=a.clone();b[0,-2:]=torch.tensor([20,21])
    with torch.no_grad():first=m.backbone(a);second=m.backbone(b)
    assert torch.allclose(first[:,:4],second[:,:4],atol=1e-6,rtol=1e-6)
    assert not torch.allclose(first[:,-1],second[:,-1])


def test_structured_state_and_existing_decision_heads_survive():
    m=model();ids=torch.tensor([[1,2,3,4]])
    with torch.no_grad():
        a=m(ids,state=torch.zeros(1,1,19));b=m(ids,state=torch.ones(1,1,19))
    assert a['logits'].shape==(1,5,m.cfg.vocab_size)
    assert a['action_logits'].shape==(1,m.cfg.n_action_types)
    assert a['wm_logits'].shape==(1,m.cfg.wm_state_fields,m.cfg.wm_bins)
    assert a['wm_ensemble'].shape==(1,m.cfg.n_wm_heads-1,m.cfg.wm_state_fields,m.cfg.wm_bins)
    assert all(torch.isfinite(v).all() for v in a.values() if v is not None)
    # Different state routing changes expert batch shapes; float32 GEMM can
    # differ slightly even though the causal prefix has no state dependency.
    assert (a['logits'][:,:4]-b['logits'][:,:4]).abs().max()<1e-4
    assert not torch.allclose(a['action_logits'],b['action_logits'])
    assert m.lm_head.weight is m.embed.weight


def test_legacy_flat_checkpoint_and_old_config_roundtrip(tmp_path):
    from training.pipeline import save_ckpt,load_ckpt
    m=model();m.cfg.__dict__.pop('backbone_architecture',None)
    state=m.state_dict()
    assert 'embed.weight' in state and 'norm.weight' in state and 'blocks.0.norm1.weight' in state
    assert not any(k.startswith('backbone.') for k in state)
    path=tmp_path/'local-fixture.pt';save_ckpt(m,m.cfg,str(path),{'synthetic':True})
    restored,meta=load_ckpt(str(path));restored.eval()
    assert meta['synthetic']
    assert state.keys()==restored.state_dict().keys()
    assert all(torch.equal(value,restored.state_dict()[key]) for key,value in state.items())
    ids=torch.tensor([[1,2,3]])
    with torch.no_grad():
        a=m(ids);b=restored(ids)
    assert all(torch.equal(a[k],b[k]) for k in a if a[k] is not None)


@pytest.mark.parametrize('change',[
    {'backbone_architecture':'moonshot_pretrained'},{'mla_period':0},{'top_k':17},
    {'head_dim':31},{'n_dense_layers':9},{'n_shared':-1},{'kda_chunk_size':-1},
    {'kda_decay_floor':float('nan')},{'rms_eps':0},{'n_layers':True}])
def test_invalid_architecture_is_rejected_before_weight_allocation(change):
    cfg=replace(kimi_k3_compact(),**change)
    with patch('torch.nn.Embedding',side_effect=AssertionError('allocated too early')):
        with pytest.raises(ValueError):KimiK3Backbone(cfg)


def test_context_bound_includes_appended_state_tokens():
    m=AEANModel(replace(kimi_k3_compact(),max_seq_len=4)).eval()
    with pytest.raises(ValueError,match='state exceed'):m(torch.tensor([[1,2,3,4]]),state=torch.zeros(1,1,19))
    with pytest.raises(ValueError,match='context bound'):m(torch.tensor([[1,2,3,4,5]]))
    with pytest.raises(ValueError,match='nonempty'):m(torch.empty(1,0,dtype=torch.long))
    with pytest.raises(ValueError,match='matching batch'):m(torch.tensor([[1,2]]),state=torch.zeros(2,1,19))


def test_info_and_factories_do_not_allocate_or_mutate_weights():
    with patch('torch.nn.Embedding',side_effect=AssertionError('metadata allocated weights')):
        for name in ('tiny','mid','seed','growth','scale'):
            assert backbone_spec(kimi_k3_compact(name))['implementation']=='AEAN local reference'
    m=model();before={k:v.clone() for k,v in m.state_dict().items()}
    m.backbone_info()
    assert all(torch.equal(value,m.state_dict()[key]) for key,value in before.items())
    with pytest.raises(ValueError):kimi_k3_compact('unknown')


def test_local_forward_needs_no_remote_runtime():
    with patch('urllib.request.urlopen',side_effect=AssertionError('network forbidden')):
        with patch('torch.hub.load',side_effect=AssertionError('download forbidden')):
            m=model()
            with torch.no_grad():result=m(torch.tensor([[1,2,3]]))
            assert torch.isfinite(result['logits']).all()


def _kda_tensors(attn, x):
    """Replicate forward()'s q/k/v/beta/alpha prep for direct recurrence
    comparison (chunked vs recurrent on identical inputs)."""
    import torch.nn.functional as F
    B, T, _ = x.shape
    qkv, _ = attn._conv(x, None)
    q, k, v = qkv.chunk(3, dim=-1)
    q = q.view(B, T, attn.h, attn.dk)
    k = F.normalize(k.view(B, T, attn.h, attn.dk), dim=-1)
    if attn.l2q:
        q = F.normalize(q, dim=-1)
    v = v.view(B, T, attn.h, attn.dv)
    return q, k, v, torch.sigmoid(attn.beta(x)), attn._decay(x)


@pytest.mark.parametrize('full_rank', [False, True])
@pytest.mark.parametrize('floor', [0.9, 0.1])
def test_chunked_kda_matches_recurrent_under_strong_decay(full_rank, floor):
    """The chunked delta rule must equal the sequential reference at ANY
    decay strength. The old scalar WY path drifted ~1.1 at floor=0.1 and
    the per-channel transform's 1/Gamma blew up below ~1e-6 cumprod --
    weak-decay chunks still vectorize, strong ones fall back per chunk."""
    from dataclasses import replace
    cfg = replace(kimi_k3_compact(), kda_full_rank_gate=full_rank,
                  kda_decay_floor=floor, kda_chunk_size=32,
                  kda_conv_size=0)
    torch.manual_seed(41)
    attn = KimiDeltaAttention(cfg).eval()
    x = torch.randn(1, 100, cfg.d_model)
    with torch.no_grad():
        q, k, v, beta, alpha = _kda_tensors(attn, x)
        o_rec, S_rec = attn._recurrent(q, k, v, beta, alpha, None)
        o_ch, S_ch = attn._chunked(q, k, v, beta, alpha, None)
    assert (o_ch - o_rec).abs().max().item() < 1e-5
    assert (S_ch - S_rec).abs().max().item() < 1e-5


def test_chunked_kda_fallback_preserves_state_carry():
    """A strong-decay chunk mid-sequence must still hand the exact S to
    the following weak-decay chunk -- no seam at the fallback boundary."""
    from dataclasses import replace
    cfg = replace(kimi_k3_compact(), kda_full_rank_gate=True,
                  kda_decay_floor=0.05, kda_chunk_size=16,
                  kda_conv_size=0)
    torch.manual_seed(42)
    attn = KimiDeltaAttention(cfg).eval()
    x = torch.randn(2, 67, cfg.d_model)   # odd length -> padding + fallback
    with torch.no_grad():
        q, k, v, beta, alpha = _kda_tensors(attn, x)
        attn.chunk_size = 0
        o_rec, _ = attn._recurrent(q, k, v, beta, alpha, None)
        attn.chunk_size = 16
        o_ch, _ = attn._chunked(q, k, v, beta, alpha, None)
    assert (o_ch - o_rec).abs().max().item() < 1e-5


def test_use_cache_false_ignores_populated_cache():
    """Passing a populated cache with use_cache=False must NOT condition
    on stale state -- previously it read S/c_kv but never advanced them,
    silently corrupting the forward."""
    m = model()
    ids = torch.randint(0, m.cfg.vocab_size, (1, 6))
    with torch.no_grad():
        cache = m.new_cache(1, ids.device)
        m.backbone(ids[:, :3], cache=cache, use_cache=True)
        stale = m.backbone(ids[:, 3:], cache=cache, use_cache=False)
        fresh = m.backbone(ids[:, 3:])
    assert torch.equal(stale, fresh)


def test_rotary_preserves_activation_dtype():
    """rope_cache emits fp32; rotary must cast to the input dtype or an
    fp16/bf16 forward promotes to fp32 and the next Linear dtype-errors."""
    from aean.attention import rotary, rope_cache
    cos, sin = rope_cache(4, 32, 10_000.0, torch.device('cpu'))
    x = torch.randn(1, 4, 2, 32, dtype=torch.float16)
    out = rotary(x, cos, sin)
    assert out.dtype == torch.float16
    assert torch.isfinite(out).all()


def test_incremental_decode_respects_max_seq_len():
    """A populated cache must not decode past the configured context
    bound -- previously pos grew unboundedly and rope positions left
    the trained range with no error."""
    cfg = replace(kimi_k3_compact(), max_seq_len=8)
    m = AEANModel(cfg).eval()
    ids = torch.randint(0, cfg.vocab_size, (1, 6))
    with torch.no_grad():
        cache = m.new_cache(1, ids.device)
        m.backbone(ids, cache=cache, use_cache=True)          # pos -> 6
        # pos + 2 == bound exactly: still allowed
        m.backbone(torch.randint(0, cfg.vocab_size, (1, 2)),
                   cache=cache, use_cache=True)
        assert cache.pos == 8
        with pytest.raises(ValueError, match='context bound'):
            m.backbone(torch.randint(0, cfg.vocab_size, (1, 1)),
                       cache=cache, use_cache=True)          # 8 + 1 > 8


def test_generate_stops_gracefully_at_context_bound():
    """With incremental decode bounded, generate() must stop at
    max_seq_len and return what it decoded -- not raise mid-loop."""
    cfg = replace(kimi_k3_compact(), max_seq_len=8)
    m = AEANModel(cfg).eval()
    ids = torch.randint(0, cfg.vocab_size, (1, 6))
    with torch.no_grad():
        out = m.generate(ids, max_new_tokens=5)
        assert out.shape[1] <= cfg.max_seq_len
        # a prompt already at the bound returns unchanged
        full = torch.randint(0, cfg.vocab_size, (1, 8))
        assert torch.equal(m.generate(full, max_new_tokens=3), full)


def test_full_nope_mla_incremental_decode_uses_latent_absorption():
    """Cached full-NoPE MLA decode should not re-up-project every old key
    and value. The absorbed latent path is algebraically equivalent and is
    what keeps long-context decode cost in the compressed representation."""
    cfg=kimi_k3_compact()
    mla=GatedMLA(cfg).eval()
    x=torch.randn(1,6,cfg.d_model)
    cache={}
    with torch.no_grad():
        _,prefill_entry=mla(x[:,:5],0,cache)
        cache.update(prefill_entry)
        with patch.object(mla.k_nope_up,'forward',
                          side_effect=AssertionError('re-up-projected keys')), \
             patch.object(mla.v_up,'forward',
                          side_effect=AssertionError('re-up-projected values')):
            out,entry=mla(x[:,5:],5,cache)
    assert out.shape==(1,1,cfg.d_model)
    assert torch.isfinite(out).all()
    assert entry['c_kv'].shape==(1,6,cfg.kv_latent_dim)


def test_incremental_cache_batch_and_device_are_validated():
    m=model()
    ids=torch.randint(0,m.cfg.vocab_size,(2,4))
    with torch.no_grad():
        cache=m.new_cache(1,ids.device)
        with pytest.raises(ValueError,match='batch'):
            m.backbone(ids,cache=cache,use_cache=True)
        cache=m.new_cache(2,torch.device('cuda:0'))
        with pytest.raises(ValueError,match='device'):
            m.backbone(ids,cache=cache,use_cache=True)
