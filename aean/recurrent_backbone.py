"""GENESIS-II v0 weight-shared recurrent backbone — OPTIONAL research
component implementing the review's corrected formulation:

  z0 = P(c);  u_k = B(z_k, c, e_k);  z_{k+1} = z_k + alpha * u_k

Same block B applied k passes; pass embedding e_k distinguishes
positions; full recomputation every pass (no cache reuse — cache
correctness is unestablished). Temporal state is EXTERNAL: this module
never advances economic time; pass count k is its only clock.
"""

import torch
import torch.nn as nn


class SharedRecurrentCore(nn.Module):
    """Minimal weight-shared refinement core (dense FFN, standard
    residual — the GENESIS-II v0 defaults, not KDA/MLA/MoE)."""

    def __init__(self, d: int = 64, max_passes: int = 4, alpha: float = 0.5):
        super().__init__()
        self.proj_in = nn.Linear(d, d)
        self.pass_emb = nn.Embedding(max_passes, d)
        self.block = nn.Sequential(
            nn.Linear(d * 2, d * 2), nn.SiLU(),
            nn.Linear(d * 2, d))
        self.alpha = alpha
        self.max_passes = max_passes

    def forward(self, context: torch.Tensor, passes: int = 2) -> dict:
        """context: (batch, d) immutable encoded evidence.
        Returns per-pass representations for stability measurement."""
        if not 1 <= passes <= self.max_passes:
            raise ValueError(f"passes outside [1,{self.max_passes}]")
        z = self.proj_in(context)
        states, drifts = [z], []
        for k in range(passes):
            e = self.pass_emb.weight[k].expand_as(z)
            u = self.block(torch.cat([z, e], dim=-1))
            z = z + self.alpha * u
            drifts.append((z - states[-1]).norm(dim=-1).mean().item())
            states.append(z)
        return {"final": z, "pass_states": states, "drifts": drifts,
                "passes_executed": passes}


def halting_check(drifts: list, eps: float = 1e-3) -> dict:
    """Fixed-depth is the default; this only REPORTS convergence shape.
    A converged representation is not evidence of correctness (finding
    26): the flag is descriptive, never a decision input."""
    conv = bool(drifts) and drifts[-1] < eps
    return {"converged": conv, "final_drift": drifts[-1] if drifts else None,
            "note": "convergence != correctness; fixed depth is default"}
