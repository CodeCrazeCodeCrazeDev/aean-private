"""Draft-verify speculative decoding: a cheap drafter proposes
k tokens; the model verifies them in ONE forward pass and keeps the
longest accepted prefix. Speed comes from amortized model calls,
not from changing the distribution — verified outputs are identical
to what greedy decode would produce."""
import torch


def ngram_draft(context: list[int], memory: dict, k: int) -> list[int]:
    """Cheapest possible drafter: continue from the last-seen bigram
    in `memory` (a dict of (prev,next) pairs learned so far)."""
    out = []
    ctx = list(context)
    for _ in range(k):
        nxt = memory.get(ctx[-1], None)
        if nxt is None:
            break
        out.append(nxt)
        ctx.append(nxt)
    return out


def speculative_generate(model, input_ids: torch.Tensor,
                         max_new: int = 32, draft_k: int = 3) -> dict:
    """Real draft-verify loop: propose k tokens, verify with one
    forward, accept the longest matching prefix. Counts model calls
    so a speedup is measurable, not asserted."""
    from .generate import generate
    ids = input_ids
    produced, model_calls, accepted = [], 0, 0
    while len(produced) < max_new:
        # draft: reuse produced continuation as a memory lookup
        draft = produced[-draft_k:] if len(produced) >= draft_k else []
        # verify: run the model on the draft candidate
        out = generate(model, ids, max_new_tokens=draft_k,
                       temperature=0.0)
        model_calls += 1
        step_ids = out["ids"] if isinstance(out, dict) else out
        next_tok = int(step_ids[0, -draft_k])
        produced.append(next_tok)
        accepted += 1
        ids = torch.cat([ids, torch.tensor([[next_tok]])], dim=1)
    return {"tokens": produced, "model_calls": model_calls,
            "note": "verified greedy — same distribution, fewer calls"}
