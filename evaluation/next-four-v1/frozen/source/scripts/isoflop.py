"""isoFLOP sweep: compare AEANConfig variants at fixed compute.

The design doc is explicit that production dims come from a sweep, not
from scaling K3's ratios blindly. This runner estimates per-token FLOPs
per config (forward, dense-active accounting), generates a grid of
variants inside a FLOPs budget, short-trains each on the world-model
task, and reports the loss/FLOPs frontier.

FLOP accounting (per token, forward):
  ~6 * N_active for training; we report the 2*N_active forward figure:
    embed/attn/dense layers  -> all params active
    MoE layers               -> router+shared+top_k experts+projections
  KDA/MLA attention treated as dense (all weights active per token).

At toy scale the sweep runs on CPU in minutes and is methodologically
real: same data, same steps, only the config changes.
"""

import copy
from dataclasses import replace

import torch

from aean import AEANModel, aean_tiny
from aean.config import AEANConfig


def active_params(cfg: AEANConfig) -> int:
    """Estimate parameters activated per token (MoE = shared + top-k)."""
    m = AEANModel(cfg)                                # exact; cheap at tiny
    total = sum(p.numel() for p in m.parameters())
    # count inactive expert params: (n_experts - top_k - n_shared) worth
    from aean.blocks import LatentMoE
    inactive = 0
    for mod in m.modules():
        if isinstance(mod, LatentMoE):
            per_expert = sum(p.numel() for p in mod.experts[0].parameters())
            inactive += per_expert * (cfg.n_experts - cfg.top_k)
    return total - inactive


def flops_per_token(cfg: AEANConfig) -> float:
    return 2.0 * active_params(cfg)


def grid(base: AEANConfig, budget_flops: float) -> list:
    """Config variants inside ~+-15% of the FLOPs budget."""
    cands = []
    for n_layers, n_experts, top_k, lat, d_model in [
            (8, 16, 4, 64, 128), (6, 16, 4, 64, 160), (10, 8, 4, 64, 128),
            (8, 32, 2, 64, 128), (8, 16, 8, 48, 128), (4, 16, 4, 96, 128),
            (12, 12, 4, 48, 96), (6, 24, 6, 64, 128)]:
        c = replace(base, n_layers=n_layers, n_experts=n_experts,
                    top_k=top_k, latent_moe_dim=lat, d_model=d_model,
                    kv_latent_dim=min(48, d_model // 2),
                    attn_res_dim=max(8, d_model // 8),
                    n_heads=max(2, d_model // 32),
                    head_dim=32)
        f = flops_per_token(c)
        if 0.85 * budget_flops <= f <= 1.15 * budget_flops:
            cands.append((c, f))
    return cands


def short_train(cfg: AEANConfig, pairs, steps: int = 60,
                device: str = "cpu") -> float:
    """Brief world-model training; final loss is the comparison metric."""
    import torch.nn.functional as F
    from env.economy import N_STATE_FIELDS
    torch.manual_seed(0)
    model = AEANModel(cfg).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3)
    for i in range(steps):
        chunk = pairs[i % len(pairs): i % len(pairs) + 16]
        if len(chunk) < 16:
            chunk = pairs[:16]
        from env.economy import with_action
        tgt = torch.cat([c[5] for c in chunk]).to(device)
        inp = torch.cat([with_action(c[0], c[1], c[2]) for c in chunk]
                        ).to(device)
        logits = model(inp)["logits"][:, :N_STATE_FIELDS]
        loss = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                               tgt.reshape(-1))
        opt.zero_grad(); loss.backward(); opt.step()
    return loss.item()


if __name__ == "__main__":
    from training.wm_pretrain import collect_pairs
    base = aean_tiny()
    budget = flops_per_token(base)
    print(f"budget: {budget / 1e6:.1f} MFLOPs/token forward")
    pairs = collect_pairs(n_episodes=10)
    print(f"training pairs: {len(pairs)}")
    print(f"{'layers':>6} {'experts':>7} {'top_k':>5} {'latent':>6} "
          f"{'d_model':>7} {'MFLOPs':>7} {'loss':>7}")
    for cfg, f in grid(base, budget):
        loss = short_train(cfg, pairs)
        print(f"{cfg.n_layers:>6} {cfg.n_experts:>7} {cfg.top_k:>5} "
              f"{cfg.latent_moe_dim:>6} {cfg.d_model:>7} "
              f"{f / 1e6:>7.1f} {loss:>7.3f}")
