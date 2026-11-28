"""MoonViT-V2: weight-exact port of Moonshot's vision tower + PatchMergerV2
projector, from moonshotai/Kimi-K3 modeling_kimi_k3.py (MIT-licensed model
code, ported without the transformers dependency).

This module can load the REAL pretrained vision_tower.*/mm_projector.*
tensors from the K3 checkpoint (shards 95-96 of the safetensors index).
The projector emits config.text_hidden_size=7168-dim features; to feed
AEAN's narrower backbone an additional UNTRAINED adapter is required --
the vision features are real, the adapter is random until trained.

Packed sequence convention (same as the reference): pixel_values is
(L, 3, patch, patch) for L patches, and grid_thws is (N, 3) temporal/
height/width per image-or-video.
"""

import math

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

# K3 vision_config values (HF config.json)
K3_VISION = dict(
    hidden_size=1024, num_hidden_layers=27, num_attention_heads=12,
    qkv_hidden_size=1536, intermediate_size=4096, patch_size=14,
    merge_kernel_size=(2, 2), merge_type='sd2_tpool',
    mm_hidden_size=1024, text_hidden_size=7168,
    init_pos_emb_height=64, init_pos_emb_width=64, init_pos_emb_time=4,
    pos_emb_interpolation_mode='bilinear', patch_embed_proj_bias=False,
    norm_type='rmsnorm', activation_func='gelu_pytorch_tanh',
    attn_bias=False, linear_bias=False, projector_ln_eps=1e-5,
    mm_projector_type='patchmergerv2')


def _sincos_1d(embed_dim, t_size):
    omega = np.arange(embed_dim // 2, dtype=np.float32) / (embed_dim / 2.0)
    out = np.einsum('m,d->md', np.arange(t_size, dtype=np.float32),
                    1.0 / 10000 ** omega)
    return np.concatenate([np.sin(out), np.cos(out)], axis=1)


def apply_rope(xq, xk, freqs_cis):
    fc = freqs_cis.unsqueeze(-2)
    xq_ = torch.view_as_complex(xq.float().view(*xq.shape[:-1], -1, 2))
    xk_ = torch.view_as_complex(xk.float().view(*xk.shape[:-1], -1, 2))
    return (torch.view_as_real(xq_ * fc).flatten(-2).type_as(xq),
            torch.view_as_real(xk_ * fc).flatten(-2).type_as(xk))


class Learnable2DPosEmb(nn.Module):
    def __init__(self, height, width, num_frames, dim, mode='bilinear'):
        super().__init__()
        self.height, self.width, self.mode = height, width, mode
        self.weight = nn.Parameter(torch.empty(height, width, dim))
        self.register_buffer('time_weight', torch.from_numpy(
            _sincos_1d(dim, num_frames)).float().unsqueeze(1),
            persistent=False)
        nn.init.normal_(self.weight)

    def forward(self, x, grid_thws):
        embs = []
        for t, h, w in grid_thws.tolist():
            if (h, w) == self.weight.shape[:-1]:
                e2 = self.weight.flatten(end_dim=1)
            else:
                e2 = F.interpolate(
                    self.weight.permute(2, 0, 1).unsqueeze(0), size=(h, w),
                    mode=self.mode).squeeze(0).permute(1, 2, 0
                                                      ).flatten(end_dim=1)
            e3 = e2 if t == 1 else e2.unsqueeze(0).repeat(t, 1, 1) \
                + self.time_weight[:t]
            embs.append(e3.reshape(-1, e3.shape[-1]))
        return x + torch.cat(embs)


class PatchEmbed(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.proj = nn.Conv2d(3, cfg['hidden_size'], cfg['patch_size'],
                              stride=cfg['patch_size'],
                              bias=cfg['patch_embed_proj_bias'])
        self.pos_emb = Learnable2DPosEmb(
            cfg['init_pos_emb_height'], cfg['init_pos_emb_width'],
            cfg['init_pos_emb_time'], cfg['hidden_size'],
            cfg['pos_emb_interpolation_mode'])

    def forward(self, x, grid_thws):
        return self.pos_emb(self.proj(x).view(x.size(0), -1), grid_thws)


class Rope2D(nn.Module):
    def __init__(self, dim, max_hw=512, theta=10000):
        super().__init__()
        assert dim % 4 == 0
        self.dim, self.max_hw, self.theta = dim, max_hw, theta

    def _precompute(self, device):
        N = self.max_hw ** 2
        flat = torch.arange(N, dtype=torch.float32, device=device)
        xp, yp = flat % self.max_hw, flat // self.max_hw
        dr = torch.arange(0, self.dim, 4, dtype=torch.float32,
                          device=device)[:self.dim // 4]
        fr = 1.0 / self.theta ** (dr / self.dim)
        xo, yo = torch.outer(xp, fr), torch.outer(yp, fr)
        xc = torch.polar(torch.ones_like(xo), xo)
        yc = torch.polar(torch.ones_like(yo), yo)
        return torch.cat([xc.unsqueeze(-1), yc.unsqueeze(-1)],
                         -1).reshape(self.max_hw, self.max_hw, -1)

    def get_freqs(self, grid_thws, device):
        # non-persistent buffers do not move with model.to(device) --
        # recompute when the cached freqs are on a stale device
        if not hasattr(self, 'freqs') or self.freqs.device != device:
            self.register_buffer('freqs', self._precompute(device),
                                 persistent=False)
        return torch.cat([self.freqs[:h, :w].reshape(-1, self.dim // 2)
                          .repeat(t, 1)
                          for t, h, w in grid_thws.tolist()], dim=0)


class Int8Linear(nn.Module):
    """Weight-only int8 linear for RAM-bound loading: weight stored
    int8 + per-output-channel fp16 scale (~50% of bf16); the dequantized
    copy is a per-call transient, never resident."""

    def __init__(self, in_f, out_f, bias=True):
        super().__init__()
        self.register_buffer('weight_int8',
                             torch.zeros(out_f, in_f, dtype=torch.int8))
        self.register_buffer('weight_scale',
                             torch.ones(out_f, dtype=torch.float16))
        self.bias = nn.Parameter(torch.zeros(out_f)) if bias else None

    def forward(self, x):
        w = self.weight_int8.to(x.dtype) \
            * self.weight_scale.to(x.dtype).unsqueeze(1)
        return F.linear(x, w, self.bias)


class EncoderLayer(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        h, qk = cfg['hidden_size'], cfg['qkv_hidden_size']
        self.h = cfg['num_attention_heads']
        self.dh = qk // self.h
        norm = nn.RMSNorm if cfg['norm_type'] == 'rmsnorm' else nn.LayerNorm
        self.norm0, self.norm1 = norm(h), norm(h)
        self.wqkv = nn.Linear(h, qk * 3, bias=cfg['attn_bias'])
        self.wo = nn.Linear(qk, h, bias=cfg['attn_bias'])
        self.mlp = nn.ModuleDict({
            'fc0': nn.Linear(h, cfg['intermediate_size'],
                             bias=cfg['linear_bias']),
            'fc1': nn.Linear(cfg['intermediate_size'], h,
                             bias=cfg['linear_bias'])})

    def forward(self, x, cu_seqlens, freqs):
        hs = self.norm0(x)
        qkv = self.wqkv(hs).view(-1, 3, self.h, self.dh)
        q, k, v = torch.unbind(qkv, dim=-3)
        q, k = apply_rope(q, k, freqs)
        # eager attention with per-image block mask (no flash-attn here)
        L = q.shape[0]
        mask = torch.zeros(L, L, dtype=torch.bool, device=q.device)
        for i in range(1, len(cu_seqlens)):
            a, b = cu_seqlens[i - 1], cu_seqlens[i]
            mask[a:b, a:b] = True
        att = torch.einsum('lhd,shd->hls', q, k) / math.sqrt(self.dh)
        att = att.masked_fill(~mask, float('-inf')).softmax(-1)
        o = torch.einsum('hls,shd->lhd', att, v).reshape(L, -1)
        hs = x + self.wo(o)
        return hs + self.mlp['fc1'](
            F.gelu(self.mlp['fc0'](self.norm1(hs)), approximate='tanh'))


class MoonViTV2(nn.Module):
    """patch_embed -> 27 encoder layers -> final norm -> 2x2 spatial merge
    + temporal pool -> PatchMergerV2 (proj + RMSNorm) -> text_hidden_size."""

    def __init__(self, cfg=None):
        super().__init__()
        cfg = {**K3_VISION, **(cfg or {})}
        self.cfg_v = cfg
        self.patch_size = cfg['patch_size']
        self.merge_kernel_size = cfg['merge_kernel_size']
        self.patch_embed = PatchEmbed(cfg)
        head_dim = cfg['qkv_hidden_size'] // cfg['num_attention_heads']
        self.rope_2d = Rope2D(head_dim)
        self.blocks = nn.ModuleList(
            EncoderLayer(cfg) for _ in range(cfg['num_hidden_layers']))
        norm = nn.RMSNorm if cfg['norm_type'] == 'rmsnorm' else nn.LayerNorm
        self.final_layernorm = norm(cfg['hidden_size'])
        hs = cfg['mm_hidden_size'] * math.prod(cfg['merge_kernel_size'])
        self.proj = nn.Sequential(
            nn.Linear(hs, hs, bias=False), nn.GELU(),
            nn.Linear(hs, cfg['text_hidden_size'], bias=False))
        self.post_norm = nn.RMSNorm(cfg['text_hidden_size'],
                                    eps=cfg['projector_ln_eps'])

    def merge(self, x, grid_thws):
        d, out, pre = x.size(-1), [], 0
        kh, kw = self.merge_kernel_size
        for t, h, w in grid_thws.tolist():
            seq = x[pre:pre + t * h * w]
            r = seq.view(t, h // kh, kh, w // kw, kw, d)
            r = r.permute(0, 1, 3, 2, 4, 5).contiguous().mean(0)
            out.append(r.view(-1, kh * kw * d))
            pre += t * h * w
        return out

    def forward(self, pixel_values, grid_thws):
        x = self.patch_embed(pixel_values, grid_thws)
        lengths = torch.cat([grid_thws.new_zeros(1),
                             grid_thws.prod(-1)])
        cu = lengths.to(x.device).cumsum(0, dtype=torch.int32)
        freqs = self.rope_2d.get_freqs(grid_thws, x.device)
        for b in self.blocks:
            x = b(x, cu, freqs)
        x = self.final_layernorm(x)
        merged = torch.cat(self.merge(x, grid_thws))
        return self.post_norm(self.proj(merged))     # (sum N_i, 7168)


def load_moonvit(path: str, out_dim: int | None = None,
                 map_location: str = 'cpu') -> nn.Module:
    """Load real K3 vision weights from a filtered safetensors file (as
    produced by scripts/download_moonvit.py). Returns a wrapper that maps
    the 7168-dim projector output into the backbone token space: if
    out_dim != 7168 an UNTRAINED Linear adapter is appended -- pretrained
    features in, random projection out."""
    from safetensors.torch import load_file
    sd = load_file(path, device=map_location)
    model = MoonViTV2()
    prefix_map = {'vision_tower.': '', 'mm_projector.': ''}
    own = {}
    for k, v in sd.items():
        k2 = k.replace('vision_tower.', '').replace('mm_projector.', '') \
              .replace('encoder.', '')
        own[k2] = v
    missing, unexpected = model.load_state_dict(own, strict=False)
    if unexpected:
        raise ValueError(f'unexpected keys: {unexpected[:5]}')
    if missing:
        raise ValueError(f'missing required weights (would stay '
                         f'randomly initialized): {missing[:5]}')
    if out_dim and out_dim != K3_VISION['text_hidden_size']:
        model.out_adapter = nn.Linear(K3_VISION['text_hidden_size'],
                                      out_dim, bias=False)
        model.forward = (lambda orig: lambda *a, **k:
                         model.out_adapter(orig(*a, **k)))(model.forward)
    return model


def load_moonvit_int8(path: str, out_dim: int | None = None) -> nn.Module:
    """Low-RAM load of the weight-only int8 copy produced by
    scripts/moonvit_int8_convert.py. Builds the skeleton on meta device
    (no allocation), swaps every nn.Linear with a file entry for
    Int8Linear, then fills tensors lazily from disk -- resident
    footprint ~0.45GB instead of ~0.9GB bf16."""
    from safetensors import safe_open
    with torch.device('meta'):
        model = MoonViTV2()
    with safe_open(path, 'pt') as f:
        keys = set(f.keys())
        # swap Linears whose int8 entries exist
        for name, mod in list(model.named_modules()):
            if isinstance(mod, nn.Linear) and \
                    f'{name}.weight.int8' in keys:
                q = Int8Linear(mod.in_features, mod.out_features,
                               bias=mod.bias is not None)
                parent = model
                parts = name.split('.')
                for p in parts[:-1]:
                    parent = getattr(parent, p) if not p.isdigit() \
                        else parent[int(p)]
                if parts[-1].isdigit():
                    parent[int(parts[-1])] = q
                else:
                    setattr(parent, parts[-1], q)
        # materialize the remaining meta params before filling
        model.to_empty(device='cpu')
        # fill tensors one at a time (lazy reads -- no full copy)
        for name, mod in model.named_modules():
            if isinstance(mod, Int8Linear):
                mod.weight_int8.copy_(
                    f.get_tensor(f'{name}.weight.int8'))
                mod.weight_scale.copy_(
                    f.get_tensor(f'{name}.weight.scale').float())
                if mod.bias is not None and f'{name}.bias' in keys:
                    mod.bias.data = f.get_tensor(
                        f'{name}.bias').to(mod.bias.dtype)
            else:
                for pname, p in mod.named_parameters(recurse=False):
                    key = f'{name}.{pname}' if name else pname
                    if key in keys:
                        p.data = f.get_tensor(key).to(p.dtype)
    if out_dim and out_dim != K3_VISION['text_hidden_size']:
        model.out_adapter = nn.Linear(K3_VISION['text_hidden_size'],
                                      out_dim, bias=False)
        model.forward = (lambda orig: lambda *a, **k:
                         model.out_adapter(orig(*a, **k)))(model.forward)
    return model
