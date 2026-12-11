"""Cached autoregressive generation.

Prefill fills a BackboneCache (KDA recurrent S + MLA c_kv latents); each
decode step runs one token through the backbone. temperature<=0 means
greedy argmax. Generation quality depends entirely on the loaded weights --
the local reference starts randomly initialized.
"""

import torch


def _sample(logits: torch.Tensor, temperature: float) -> torch.Tensor:
    if temperature <= 0:
        return logits.argmax(-1, keepdim=True)
    probs = torch.softmax(logits / temperature, dim=-1)
    return torch.multinomial(probs, 1)


def generate(model, input_ids: torch.Tensor, max_new_tokens: int = 16,
             temperature: float = 1.0, eos_id: int | None = None,
             state: torch.Tensor | None = None,
             media: dict | None = None) -> torch.Tensor:
    """Append up to max_new_tokens sampled tokens. Returns the full ids."""
    was_training = model.training
    model.eval()
    cache = model.new_cache(input_ids.shape[0], input_ids.device)
    ids = input_ids
    with torch.no_grad():
        out = model(ids, state=state, media=media, cache=cache,
                    use_cache=True)
        logits = out["logits"][:, -1]
        for _ in range(max_new_tokens):
            # cache-less stub models (new_cache -> None) have no pos
            # counter to bound — the check applies to real caches only
            if cache is not None and cache.pos >= model.cfg.max_seq_len:
                break                       # bound reached -- stop, don't raise
            if not logits.isfinite().all():
                break   # unmeasurable logits: stop, never fabricate
                        # index-0 tokens into the output stream
            nxt = _sample(logits, temperature)
            ids = torch.cat([ids, nxt], dim=1)
            if eos_id is not None and (nxt == eos_id).all():
                break
            out = model(nxt, cache=cache, use_cache=True)
            logits = out["logits"][:, -1]
    if was_training:
        model.train()
    return ids
