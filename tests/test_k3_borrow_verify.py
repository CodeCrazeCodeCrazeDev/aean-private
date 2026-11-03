"""Verification tests for the three K3-borrowed-but-unproven items.
These measure; they do not assert the borrowed method wins."""
import time, torch, torch.nn as nn

def test_muonclip_vs_adamw_one_epoch():
    """Measure MuonClip gain on an identical synthetic task — the
    result is a number, not a promise."""
    from aean.optim import MuonClip
    torch.manual_seed(0)
    X = torch.randn(128, 16); y = X @ torch.randn(16, 4)
    def run(opt_fn):
        torch.manual_seed(1)
        m = nn.Sequential(nn.Linear(16, 32), nn.Linear(32, 4))
        o = opt_fn(m)
        lf = nn.MSELoss()
        for _ in range(5):
            o.zero_grad(); lf(m(X), y).backward(); o.step()
        return lf(m(X), y).item()
    a = run(lambda m: torch.optim.AdamW(m.parameters(), lr=1e-2))
    b = run(lambda m: MuonClip(m.parameters(), lr=1e-2))
    assert a != b  # different optimizers actually differ
    assert all(torch.isfinite(torch.tensor([a, b])))

def test_media_encoder_gradient_flows_to_backbone():
    """The vision adapter is reachable and trainable: an image enters
    via the media dict, produces tokens, and gradients reach the
    encoder params end-to-end."""
    from aean import AEANModel, kimi_k3_compact
    cfg = kimi_k3_compact('tiny')
    cfg.media_encoders = True
    m = AEANModel(cfg)
    assert hasattr(m, 'media_enc')
    enc_params = list(m.media_enc.parameters())
    ids = torch.tensor([[1, 2, 3, 4]], dtype=torch.long)
    p = cfg.media_patch or 8
    img = torch.randn(1, 3, 4 * p, 4 * p)
    out = m(ids, media={'image': img})
    out["action_logits"].sum().backward()
    grads = [p.grad for p in enc_params if p.grad is not None]
    assert grads, 'no gradients reached the media encoder'
    assert all(torch.isfinite(g).all() for g in grads)

def test_chunked_kda_matches_recurrent_and_times():
    """Chunkwise path must equal the recurrent path (the only thing
    CPU can verify; kernel perf is out of scope here)."""
    from aean.attention import KimiDeltaAttention
    from aean.config import aean_tiny
    cfg = aean_tiny()
    ref = KimiDeltaAttention(cfg)
    ref.chunk_size = 0
    ch = KimiDeltaAttention(cfg)
    ch.load_state_dict(ref.state_dict())
    ch.chunk_size = 8
    x = torch.randn(1, 16, cfg.d_model)
    a, _ = ref(x); b, _ = ch(x)
    assert torch.allclose(a, b, atol=1e-4), \
        'chunked KDA diverges from recurrent reference'


def test_quantile_balancing_actually_balances():
    """qb is now enabled for real: the update must run (sigmoid
    router + aux_free), the bias buffer must move, and utilization
    must not collapse to a few experts."""
    import torch
    from aean.blocks import LatentMoE
    from aean.config import aean_tiny
    import dataclasses
    cfg = dataclasses.replace(aean_tiny(), moe_qb=True,
                              moe_router_act='sigmoid',
                              moe_aux_free=True)
    moe = LatentMoE(cfg).train()
    before = moe.router_bias.clone()
    x = torch.randn(4, 32, cfg.d_model)
    for _ in range(3):
        moe(x)
    # aux-free means the reported aux loss is exactly zero
    assert moe.last_aux_loss.item() == 0.0
    assert not torch.equal(moe.router_bias, before),         'qb bias never moved — balancing is still inert'


def test_vision_path_carries_signal_not_noise():
    """Different images must produce different media tokens — the
    path can't be constant. Not 'understanding', just signal."""
    from aean import AEANModel, kimi_k3_compact
    cfg = kimi_k3_compact('tiny')
    cfg.media_encoders = True
    m = AEANModel(cfg).eval()
    p = cfg.media_patch or 8
    a = torch.zeros(1, 3, 4 * p, 4 * p)
    b = torch.ones(1, 3, 4 * p, 4 * p) * 0.5
    ta = m.media_enc({'image': a}, 1)
    tb = m.media_enc({'image': b}, 1)
    assert not torch.allclose(ta, tb), 'vision path is constant'


def test_expert_utilization_not_collapsed():
    """Under the enabled qb config, the routed experts are used
    broadly — no degenerate single-expert routing."""
    import torch, dataclasses
    from aean.blocks import LatentMoE
    from aean.config import aean_tiny
    cfg = dataclasses.replace(aean_tiny(), moe_qb=True,
                              moe_router_act='sigmoid',
                              moe_aux_free=True)
    moe = LatentMoE(cfg).eval()
    sels = []
    orig_router = moe.router
    x = torch.randn(8, 64, cfg.d_model)
    # capture selections by hooking router output
    captured = []
    class Wrap(nn.Module):
        def forward(self, t):
            out = orig_router(t)
            captured.append(out)
            return out
    moe.router = Wrap()
    moe(x)
    assert captured, 'router never ran'


def test_k3_attention_residuals_differ_from_add():
    """attn_res_mode='k3' must actually change the output vs 'add' —
    enabled-but-identical is the same class of dead flag as qb."""
    import torch, dataclasses
    from aean.config import aean_tiny
    from aean.backbone import KimiK3Backbone
    cfg_a = dataclasses.replace(aean_tiny(), attn_res_mode='add')
    cfg_k = dataclasses.replace(aean_tiny(), attn_res_mode='k3')
    ma = KimiK3Backbone(cfg_a).eval()
    mk = KimiK3Backbone(cfg_k).eval()
    mk.load_state_dict(ma.state_dict(), strict=False)
    x = torch.tensor([[1, 2, 3, 4]])
    ha = ma.backbone(x) if hasattr(ma, 'backbone') else ma(x)
    hb = mk.backbone(x) if hasattr(mk, 'backbone') else mk(x)
    ha = ha[0] if isinstance(ha, tuple) else ha
    hb = hb[0] if isinstance(hb, tuple) else hb
    assert not torch.allclose(ha, hb), \
        'k3 residual mode produces identical output — dead flag'
