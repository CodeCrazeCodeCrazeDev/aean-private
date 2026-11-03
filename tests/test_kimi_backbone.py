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
    assert info['total_model_parameters']==2140177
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
