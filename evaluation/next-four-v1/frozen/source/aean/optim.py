"""MuonClip optimizer: Muon for matrix params, AdamW for the rest, plus
QK-clip to bound attention logits.

Muon orthogonalizes the momentum update via Newton-Schulz iteration --
Moonshot's token-efficiency win, and the binding constraint at 3B is
compute, so this is the highest-leverage component to copy. QK-clip
rescales q/k projections per head when their spectral product exceeds the
logit bound, which is what let K2 train 15.5T tokens with zero loss spikes.
"""

import torch
from torch.optim.optimizer import Optimizer


def _ns5(G: torch.Tensor, steps: int = 5) -> torch.Tensor:
    """Newton-Schulz iteration -> approximate orthogonalization of G."""
    a, b, c = 3.4445, -4.7750, 2.0315
    X = G.float()
    transposed = X.size(-2) > X.size(-1)
    if transposed:
        X = X.mT
    X = X / (X.norm(dim=(-2, -1), keepdim=True) + 1e-7)
    for _ in range(steps):
        A = X @ X.mT
        B = b * A + c * (A @ A)
        X = a * X + B @ X
    if transposed:
        X = X.mT
    return X.to(G.dtype)


class MuonClip(Optimizer):
    """Combined optimizer. Params are routed automatically:
    ndim>=2 -> Muon; everything else (biases, norms, embeddings tagged
    'no_muon') -> AdamW.
    """

    def __init__(self, params, lr=3e-4, momentum=0.95, nesterov=True,
                 ns_steps=5, adam_lr=None, adam_betas=(0.9, 0.95),
                 weight_decay=0.0):
        defaults = dict(lr=lr, momentum=momentum, nesterov=nesterov,
                        ns_steps=ns_steps, adam_lr=adam_lr or lr,
                        adam_betas=adam_betas, weight_decay=weight_decay)
        super().__init__(params, defaults)

    @torch.no_grad()
    def step(self, closure=None):
        for group in self.param_groups:
            for p in group["params"]:
                if p.grad is None:
                    continue
                g = p.grad
                state = self.state[p]
                if p.ndim >= 2 and not getattr(p, "no_muon", False):
                    if "mom" not in state:
                        state["mom"] = torch.zeros_like(g)
                    buf = state["mom"]
                    buf.mul_(group["momentum"]).add_(g)
                    u = g.add(buf, alpha=group["momentum"]) if group["nesterov"] else buf
                    heads = getattr(p, "muon_per_head", 0)
                    if heads:
                        # K3 Per-Head Muon: orthogonalize each head's block
                        # separately so large-scale heads don't dominate.
                        rph = u.size(0) // heads
                        u = _ns5(u.view(heads, rph, -1),
                                 group["ns_steps"]).view_as(p)
                    else:
                        u = _ns5(u.view(u.size(0), -1),
                                 group["ns_steps"]).view_as(p)
                    scale = max(1.0, p.size(-2) / p.size(-1)) ** 0.5
                    p.mul_(1 - group["lr"] * group["weight_decay"])
                    p.add_(u, alpha=-group["lr"] * scale)
                else:
                    if "exp_avg" not in state:
                        state["exp_avg"] = torch.zeros_like(g)
                        state["exp_avg_sq"] = torch.zeros_like(g)
                        state["t"] = 0
                    state["t"] += 1
                    b1, b2 = group["adam_betas"]
                    state["exp_avg"].mul_(b1).add_(g, alpha=1 - b1)
                    state["exp_avg_sq"].mul_(b2).addcmul_(g, g, value=1 - b2)
                    m = state["exp_avg"] / (1 - b1 ** state["t"])
                    v = state["exp_avg_sq"] / (1 - b2 ** state["t"])
                    p.mul_(1 - group["adam_lr"] * group["weight_decay"])
                    p.addcdiv_(m, v.sqrt().add_(1e-8), value=-group["adam_lr"])


def _spectral_norm_est(W: torch.Tensor, iters: int = 8) -> float:
    """Power iteration -> sigma_max(W)."""
    u = torch.randn(W.size(0), device=W.device)
    for _ in range(iters):
        v = W.T @ u
        v = v / (v.norm() + 1e-9)
        u = W @ v
        u = u / (u.norm() + 1e-9)
    return (u @ W @ v).abs().item()


@torch.no_grad()
def qk_clip(model, tau: float = 50.0) -> int:
    """Bound per-head attention logit scale: if sigma_max(Wq_h) *
    sigma_max(Wk_h) > tau / sqrt(dh), rescale both by sqrt of the excess.
    Returns number of heads clipped."""
    n_clipped = 0
    for blk in getattr(model, "blocks", []):
        attn = getattr(blk, "attn", None)
        if attn is None or not hasattr(attn, "q"):
            continue
        h, dh = attn.h, getattr(attn, "dk", getattr(attn, "dh", None))
        Wk = getattr(attn, "k", getattr(attn, "k_up", None))
        if Wk is None:
            continue
        Wq, Wk = attn.q.weight, Wk.weight
        for i in range(h):
            wq = Wq[i * dh:(i + 1) * dh]
            wk = Wk[i * dh:(i + 1) * dh]
            sigma = _spectral_norm_est(wq) * _spectral_norm_est(wk)
            bound = tau / (dh ** 0.5)
            if sigma > bound:
                scale = (bound / sigma) ** 0.5
                wq.mul_(scale)
                wk.mul_(scale)
                n_clipped += 1
    return n_clipped
