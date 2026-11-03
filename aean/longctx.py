"""Windowed processing for documents longer than the configured context.

This is NOT long-context attention: each window is encoded independently
through the backbone and the per-window representations are pooled. It is
the honest local stand-in for K3's 1M-token window -- real long-range
attention stays bounded by cfg.max_seq_len.
"""

import torch


def chunk_ids(token_ids: torch.Tensor, window: int, stride: int) -> list:
    """Split (1,L) ids into overlapping windows of `window` tokens."""
    if window < 1 or stride < 1 or stride > window:
        raise ValueError('need 0 < stride <= window')
    L = token_ids.shape[1]
    if L <= window:
        return [token_ids]
    return [token_ids[:, i:i + window]
            for i in range(0, L - window + 1, stride)] \
        + ([token_ids[:, -window:]]
           if (L - window) % stride else [])


@torch.no_grad()
def encode_windows(model, token_ids: torch.Tensor, window: int | None = None,
                   stride: int | None = None,
                   pool: str = "mean") -> dict:
    """Slide over a long document; return per-window last-token reps and a
    pooled document vector (B, n_windows, D) and (B, D)."""
    cfg = model.cfg
    window = window or cfg.max_seq_len
    stride = stride or window
    reps = []
    for w in chunk_ids(token_ids, window, stride):
        reps.append(model.backbone(w)[:, -1])              # (B,D)
    stacked = torch.stack(reps, dim=1)                     # (B,nW,D)
    if pool == "mean":
        doc = stacked.mean(1)
    elif pool == "last":
        doc = stacked[:, -1]
    else:
        raise ValueError("pool must be 'mean' or 'last'")
    return {"window_reps": stacked, "doc": doc,
            "n_windows": len(reps), "window": window, "stride": stride}
