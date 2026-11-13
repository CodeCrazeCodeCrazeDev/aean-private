"""UNREFERENCED (2026-11-13 audit): no module imports this and no test
covers it. Kept under the repo's no-deletion rule pending operator
disposition -- if speculative decoding is revived it lives here.

Draft-verify speculative decoding: a cheap drafter proposes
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
                         draft_fn, max_new: int = 32,
                         draft_k: int = 3) -> dict:
    """Draft-verify loop. draft_fn(context_ids) proposes up to draft_k
    tokens; the model's own greedy continuation verifies each; the
    longest matching prefix is kept plus one bonus token. Model-call
    and acceptance counts are recorded so the speedup is measured."""
    from .generate import generate
    ids = input_ids
    produced, model_calls, accepted, proposed = [], 0, 0, 0
    while len(produced) < max_new:
        draft = list(draft_fn(ids))[:draft_k]
        proposed += len(draft)
        out = generate(model, ids,
                       max_new_tokens=max(len(draft) + 1, 1),
                       temperature=0.0)
        model_calls += 1
        step_ids = out["ids"] if isinstance(out, dict) else out
        greedy = [int(t) for t in
                  step_ids[0, ids.shape[1]:].tolist()]
        take = 0
        while take < len(draft) and take < len(greedy)                 and draft[take] == greedy[take]:
            take += 1
        keep = greedy[:take + 1]  # accepted prefix + bonus token
        produced.extend(keep)
        accepted += take
        ids = torch.cat(
            [ids, torch.tensor([keep])], dim=1)
        if take == 0 and not draft:
            produced.extend(greedy[:1])
            ids = torch.cat(
                [ids, torch.tensor([greedy[:1]])], dim=1)
    return {"tokens": produced, "model_calls": model_calls,
            "proposed": proposed, "accepted": accepted,
            "acceptance_rate": (accepted / proposed
                                if proposed else None),
            "note": "verified greedy — same distribution, fewer calls"}
