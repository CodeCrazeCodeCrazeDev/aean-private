"""Low-rank adapter machinery -- the deferred weight-level path's
architecture (SLEEP_FRAMEWORK_TRANSFER precondition 4).

The rule this encodes: new knowledge is written into NEW low-rank
parameters on a FROZEN base; validated checkpoints are never edited
in place. An adapter delta is `alpha/r * B A` added to a target
Linear's output -- zero-init B means the adapted model starts
bit-identical to the baseline, and `merge()` is an explicit,
separately-saved operation reserved for promotion review, never a
silent write into the validated .pt.
"""
import torch
from torch import nn


class LinearAdapter(nn.Module):
    """Wrap an nn.Linear: y = W x + (alpha/r) B A x. Base weight
    untouched; B zero-init => adapter is a no-op until trained."""

    def __init__(self, base: nn.Linear, rank: int, alpha: float = 1.0):
        super().__init__()
        self.base = base
        self.rank, self.alpha = rank, alpha
        self.A = nn.Parameter(torch.empty(rank, base.in_features))
        self.B = nn.Parameter(torch.zeros(base.out_features, rank))
        nn.init.kaiming_uniform_(self.A, a=5 ** 0.5)

    def forward(self, x):
        return self.base(x) + (x @ self.A.T @ self.B.T) * \
            (self.alpha / self.rank)


def attach(model: nn.Module, targets: dict) -> list:
    """Replace named Linear submodules with LinearAdapter and freeze
    EVERY base parameter. Returns the adapter parameter list (the only
    tensors a caller should hand an optimizer)."""
    for p in model.parameters():
        p.requires_grad_(False)
    params = []
    for name, rank in targets.items():
        mod = model
        parts = name.split(".")
        for part in parts[:-1]:
            mod = getattr(mod, part)
        leaf = getattr(mod, parts[-1])
        if not isinstance(leaf, nn.Linear):
            raise TypeError(f"{name} is {type(leaf).__name__}, "
                            "not nn.Linear")
        spec = targets[name]
        alpha = spec.get("alpha", 1.0) if isinstance(spec, dict) else 1.0
        r = spec["rank"] if isinstance(spec, dict) else spec
        ad = LinearAdapter(leaf, r, alpha)
        setattr(mod, parts[-1], ad)
        params += [ad.A, ad.B]
    return params


def adapter_state(model: nn.Module) -> dict:
    return {n: {"A": m.A.detach(), "B": m.B.detach(),
                "rank": m.rank, "alpha": m.alpha}
            for n, m in model.named_modules()
            if isinstance(m, LinearAdapter)}


def save_adapters(model: nn.Module, path: str, meta: dict | None = None):
    """Adapter weights live in THEIR OWN file -- the base checkpoint
    is never rewritten."""
    import os
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    torch.save({"adapters": adapter_state(model), "meta": meta or {}},
               path)
    return path


def load_adapters(model: nn.Module, path: str):
    d = torch.load(path, weights_only=True)
    params = attach(model, {n: {"rank": s["rank"],
                                "alpha": s.get("alpha", 1.0)}
                            for n, s in d["adapters"].items()})
    for n, m in model.named_modules():
        if isinstance(m, LinearAdapter):
            m.A.data.copy_(d["adapters"][n]["A"])
            m.B.data.copy_(d["adapters"][n]["B"])
    return params, d.get("meta", {})


def merge(model: nn.Module) -> nn.Module:
    """PROMOTION-ONLY: fold adapter deltas into base weights and
    unwrap. Callers must save the result under a NEW checkpoint --
    merging over a validated .pt is exactly the failure this module
    exists to prevent."""
    for n, m in list(model.named_modules()):
        if isinstance(m, LinearAdapter):
            with torch.no_grad():
                m.base.weight += (m.alpha / m.rank) * m.B @ m.A
            if "." in n:
                parent, leaf = n.rsplit(".", 1)
                setattr(model.get_submodule(parent), leaf, m.base)
            else:
                setattr(model, n, m.base)
    for p in model.parameters():
        p.requires_grad_(True)
    return model
