"""AEAN's compact, Kimi-K3-inspired neural backbone.

This is the local reference network, not Moonshot's pretrained model or a
verified reproduction of its complete implementation. No weights, code or
services are downloaded. AEAN's decision heads and kernel remain separate.
"""
import math

import torch
import torch.nn as nn

from .attention import RMSNorm
from .blocks import Block

ARCHITECTURE='kimi_k3_compact'


def backbone_spec(cfg):
    """Validate and describe the architecture without allocating model weights."""
    if getattr(cfg,'backbone_architecture',ARCHITECTURE)!=ARCHITECTURE:
        raise ValueError('supported local backbone: kimi_k3_compact')
    for name in ('vocab_size','d_model','n_layers','n_heads','head_dim','mla_period',
                 'kv_latent_dim','attn_res_dim','latent_moe_dim','n_experts','top_k',
                 'expert_hidden','dense_ffn_hidden','max_seq_len'):
        value=getattr(cfg,name)
        if isinstance(value,bool) or not isinstance(value,int) or value<1:
            raise ValueError(f'{name} must be a positive integer')
    for name in ('n_dense_layers','n_shared','kda_chunk_size'):
        value=getattr(cfg,name,0)
        if isinstance(value,bool) or not isinstance(value,int) or value<0:
            raise ValueError(f'{name} must be a nonnegative integer')
    if cfg.n_dense_layers>cfg.n_layers:raise ValueError('dense layer count exceeds total layers')
    if cfg.top_k>cfg.n_experts:raise ValueError('top_k exceeds expert count')
    if cfg.head_dim%2:raise ValueError('head_dim must be even for rotary attention')
    for name in ('kda_conv_size','mla_q_lora_rank','qk_nope_dim','qk_rope_dim',
                 'v_head_dim','moe_group_topk','moe_topk_group','attn_res_block',
                 'media_patch','media_tokens'):
        value=getattr(cfg,name,0)
        if isinstance(value,bool) or not isinstance(value,int) or value<0:
            raise ValueError(f'{name} must be a nonnegative integer')
    for name in ('rms_eps','rope_theta','routed_scaling','moe_aux_loss_coef'):
        value=getattr(cfg,name)
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0:
            raise ValueError(f'{name} must be finite and positive')
    value=cfg.kda_decay_floor
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<=value<=1:
        raise ValueError('kda_decay_floor must be between zero and one')
    if getattr(cfg,'kda_gate_space','sigmoid') not in ('sigmoid','log'):
        raise ValueError("kda_gate_space must be 'sigmoid' or 'log'")
    lb=getattr(cfg,'kda_log_gate_lb',-5.0)
    if isinstance(lb,bool) or not isinstance(lb,(int,float)) or not math.isfinite(lb) or lb>=0:
        raise ValueError('kda_log_gate_lb must be finite and negative')
    if getattr(cfg,'kda_conv_size',0)==1:
        raise ValueError('kda_conv_size of 1 is a no-op; use 0 or >=2')
    if getattr(cfg,'qk_rope_dim',0) and cfg.qk_rope_dim%2:
        raise ValueError('qk_rope_dim must be even for rotary attention')
    if getattr(cfg,'qk_nope_dim',0) and not getattr(cfg,'qk_rope_dim',0) \
            and not getattr(cfg,'mla_full_nope',False):
        raise ValueError('qk_nope_dim requires qk_rope_dim (or mla_full_nope)')
    for name in ('glu_act','attn_res_mode'):
        allowed={'glu_act':('legacy','situ'),'attn_res_mode':('add','k3')}[name]
        if getattr(cfg,name,'') not in allowed:
            raise ValueError(f"{name} must be one of {allowed}")
    for name in ('situ_beta1','situ_beta2'):
        value=getattr(cfg,name)
        if isinstance(value,bool) or not isinstance(value,(int,float)) \
                or not math.isfinite(value) or value<=0:
            raise ValueError(f'{name} must be finite and positive')
    value=getattr(cfg,'kda_alpha_rank',0)
    if isinstance(value,bool) or not isinstance(value,int) or value<0:
        raise ValueError('kda_alpha_rank must be a nonnegative integer')
    if getattr(cfg,'moe_router_act','softmax') not in ('softmax','sigmoid'):
        raise ValueError("moe_router_act must be 'softmax' or 'sigmoid'")
    if getattr(cfg,'moe_group_topk',0):
        if cfg.n_experts%cfg.moe_group_topk:
            raise ValueError('n_experts must divide evenly into moe_group_topk groups')
        if not getattr(cfg,'moe_topk_group',0) or cfg.moe_topk_group>cfg.moe_group_topk:
            raise ValueError('moe_topk_group must be in 1..moe_group_topk')
        if cfg.top_k>cfg.moe_topk_group*(cfg.n_experts//cfg.moe_group_topk):
            raise ValueError('top_k exceeds experts available in selected groups')
    schedule=['gated_mla' if i%cfg.mla_period==cfg.mla_period-1 else 'kda' for i in range(cfg.n_layers)]
    return dict(architecture=ARCHITECTURE,family='Kimi K3-inspired',implementation='AEAN local reference',
        pretrained_moonshot_weights=False,hidden_size=cfg.d_model,layers=cfg.n_layers,
        attention_schedule=schedule,kda_layers=schedule.count('kda'),gated_mla_layers=schedule.count('gated_mla'),
        attention_residuals=True,dense_layers=cfg.n_dense_layers,moe_layers=cfg.n_layers-cfg.n_dense_layers,
        routed_experts=cfg.n_experts,selected_experts=cfg.top_k,shared_experts=cfg.n_shared,
        activation='SiTU-style gated linear unit',configured_context_tokens=cfg.max_seq_len,
        context_validation='configuration bound; long-context quality and throughput not established',
        modalities=['text','AEAN typed structured state']
                  +(['image','audio','video'] if getattr(cfg,'media_encoders',False) else []),
        k3_parity=dict(kda_conv=cfg.kda_conv_size,full_rank_gate=cfg.kda_full_rank_gate,
                       gate_space=cfg.kda_gate_space,q_lora_rank=cfg.mla_q_lora_rank,
                       qk_nope=cfg.qk_nope_dim,qk_rope=cfg.qk_rope_dim,v_head=cfg.v_head_dim,
                       router_act=cfg.moe_router_act,grouped_topk=cfg.moe_group_topk,
                       topk_group=cfg.moe_topk_group,renorm=cfg.moe_renormalize,
                       routed_scaling=cfg.routed_scaling,latent_norm=cfg.latent_moe_norm,
                       aux_free=cfg.moe_aux_free,attn_res_block=cfg.attn_res_block,
                       untied_lm_head=cfg.untied_lm_head,
                       glu_act=cfg.glu_act,quantile_balancing=cfg.moe_qb,
                       shared_full_width=cfg.shared_full_width,
                       attn_res_mode=cfg.attn_res_mode,
                       kda_alpha_rank=cfg.kda_alpha_rank,
                       kda_out_norm=cfg.kda_out_norm,kda_l2q=cfg.kda_l2q,
                       mla_full_nope=cfg.mla_full_nope,final_mla=cfg.final_mla),
        limitations=['Compact local reference; no full-model numerical or weight compatibility claim.',
                     'Learned capability depends on separately evaluated weights; a new model starts randomly initialized.',
                     'No native Moonshot vision encoder, production inference kernels or pretrained tokenizer is supplied.'])


class KimiK3Backbone(nn.Module):
    """Token/state embeddings -> hybrid attention + depth residuals + sparse MoE.

    Flat module names preserve AEAN checkpoints (embed.*, blocks.*, norm.*).
    AEANModel inherits this module and appends the existing decision heads.
    """
    def __init__(self,cfg,*,initialize_state=True):
        super().__init__()
        backbone_spec(cfg)
        from .config import assert_instantiable
        assert_instantiable(cfg)
        self.cfg=cfg
        self.embed=nn.Embedding(cfg.vocab_size,cfg.d_model)
        self.blocks=nn.ModuleList(Block(cfg,i) for i in range(cfg.n_layers))
        self.norm=RMSNorm(cfg.d_model,cfg.rms_eps)
        if initialize_state:self._init_state_path()

    def _init_state_path(self):
        from .state_encoder import TypedStateEncoder,TypedStatePool
        self.state_encoder=TypedStateEncoder(self.cfg)
        self.state_pool=TypedStatePool(self.cfg)

    def _init_media_path(self):
        """Create optional modality encoders. Called only when
        cfg.media_encoders is set, so default checkpoints gain no keys."""
        from .media import MediaStack
        self.media_enc=MediaStack(self.cfg)

    def backbone(self,input_ids:torch.Tensor,state:torch.Tensor|None=None,
                 media:dict|None=None,cache=None,use_cache:bool=False,
                 return_prev:bool=False):
        if input_ids.ndim!=2 or not input_ids.shape[0] or not input_ids.shape[1]:
            raise ValueError('input_ids must have nonempty batch and token dimensions')
        if input_ids.shape[1]>self.cfg.max_seq_len:raise ValueError('input exceeds configured context bound')
        # The cache is only meaningful when we are also writing it back:
        # reading a populated cache with use_cache=False silently
        # conditions on stale state without advancing it.
        active_cache=cache if (cache is not None and use_cache) else None
        if active_cache is not None:
            if active_cache.batch!=input_ids.shape[0]:
                raise ValueError('cache batch size does not match input batch')
            model_device=self.embed.weight.device
            if active_cache.device is not None \
                    and torch.device(active_cache.device)!=model_device:
                raise ValueError('cache device does not match model device')
        if active_cache is not None and active_cache.pos>0 \
                and (state is not None or media is not None):
            raise ValueError('state/media are consumed during prefill, not incremental steps')
        x=self.embed(input_ids)
        if state is not None:
            if state.ndim!=3 or state.shape[0]!=input_ids.shape[0] or not state.shape[1] or not state.shape[2]:
                raise ValueError('state must have shape (matching batch, state steps, fields)')
            if input_ids.shape[1]+state.shape[1]>self.cfg.max_seq_len:
                raise ValueError('tokens plus state exceed configured context bound')
            x=torch.cat([x,self.state_pool(self.state_encoder(state))],dim=1)
        if media is not None:
            if not hasattr(self,'media_enc'):
                raise ValueError('media input requires cfg.media_encoders=True')
            mt=self.media_enc(media,x.shape[0])
            if x.shape[1]+mt.shape[1]>self.cfg.max_seq_len:
                raise ValueError('tokens plus media exceed configured context bound')
            x=torch.cat([x,mt.to(x.dtype)],dim=1)
        pos=active_cache.pos if active_cache is not None else 0
        # The configured context bound must hold for incremental decode
        # too: pos counts every token already processed (prefill + prior
        # steps), so pos + new tokens is the absolute sequence length.
        # Without this check a populated cache decodes past max_seq_len
        # silently -- rope positions leave the trained range with no error.
        if pos+x.shape[1]>self.cfg.max_seq_len:
            raise ValueError('sequence exceeds configured context bound')
        prev=[];new_entries=[]
        k3_res=getattr(self.cfg,'attn_res_mode','add')=='k3'
        if k3_res:
            # Eq.10: sources = embedding + completed block sums + the
            # running partial sum of the current block.
            S=max(1,getattr(self.cfg,'attn_res_block',0))
            emb_src=x;block_sums=[];partial=None
        for i,block in enumerate(self.blocks):
            layer_cache=None if active_cache is None else active_cache.layers[i]
            if k3_res:
                src=[emb_src]+block_sums+([partial] if partial is not None else [])
                x,entry=block(x,src,pos,layer_cache)
                partial=x if partial is None else partial+x
                if (i+1)%S==0 or i==len(self.blocks)-1:
                    block_sums.append(partial);partial=None
            else:
                x,entry=block(x,prev,pos,layer_cache)
            prev.append(x);new_entries.append(entry)
        out=self.norm(x)
        if active_cache is not None:
            active_cache.pos+=x.shape[1]
            for entry,slot in zip(new_entries,active_cache.layers):slot.update(entry)
        return (out,prev) if return_prev else out

    def new_cache(self,batch:int,device=None):
        from .cache import BackboneCache
        return BackboneCache(batch,len(self.blocks),self.cfg,device)

    def forward(self,input_ids:torch.Tensor,state:torch.Tensor|None=None,
                media:dict|None=None,cache=None,use_cache:bool=False,
                return_prev:bool=False):
        return self.backbone(input_ids,state,media,cache,use_cache,return_prev)

    def moe_aux_loss(self):
        losses=[block.mlp.last_aux_loss for block in self.blocks if block.is_moe]
        losses=[loss for loss in losses if isinstance(loss,torch.Tensor)]
        return torch.stack(losses).sum() if losses else self.embed.weight.new_zeros(())

    def backbone_info(self):
        info=backbone_spec(self.cfg)
        prefixes=('embed.','blocks.','norm.','state_encoder.','state_pool.',
                  'media_enc.')
        info['backbone_parameters']=sum(p.numel() for name,p in self.named_parameters() if name.startswith(prefixes))
        info['total_model_parameters']=sum(p.numel() for p in self.parameters())
        return info
