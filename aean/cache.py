"""Incremental-decoding caches for the K3-style backbone.

KDA layers cache the recurrent memory matrix S (and the short-conv tail when
kda_conv_size>0). Gated-MLA layers cache the compressed KV latent c_kv -- that
latent is exactly what K3 stores at inference, so the cache stays small.

Caches are plain dicts per layer inside a BackboneCache. The backbone fills
and returns entry dicts; BackboneCache.update() merges them in place.
"""

import torch


class BackboneCache:
    """Per-layer KV/state cache plus the absolute position offset."""

    def __init__(self, batch: int, n_layers: int, cfg, device=None):
        self.pos = 0                      # absolute position of next token
        self.layers = [dict() for _ in range(n_layers)]
        self.batch = batch
        self.cfg = cfg
        self.device = torch.device(device) if device is not None else None

    def update(self, entries: list):
        for slot, entry in zip(self.layers, entries):
            slot.update(entry)


def kda_entry(conv_tail: torch.Tensor | None, S: torch.Tensor) -> dict:
    return {"S": S, "conv_tail": conv_tail}


def mla_entry(c_kv: torch.Tensor, k_rope: torch.Tensor | None) -> dict:
    return {"c_kv": c_kv, "k_rope": k_rope}
