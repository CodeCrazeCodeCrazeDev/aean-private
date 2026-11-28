"""batched-sft — padding-aware batched supervised fine-tuning step.

Motivation [MEASURED in PLAN_STATUS 2026-11-28]: train_sft trains batch=1;
every forward pays full small-op dispatch overhead for one ~150-token
example. Batching amortizes that overhead across examples at identical
FLOPs-per-example.

Correctness design:
- sequences padded at the END with eos_id; causal attention (softmax AND
  the chunked delta rule — both lower-triangular) means real positions
  never attend to padding; padding positions contribute no loss
- loss mask per sequence: supervise positions in [len(p_ids)-1, len(ids)-2]
  exactly as serial sft_step — positions beyond a sequence's real end masked
- aggregation matches serial semantics: per-example masked mean, then mean
  over examples (example-weighted, not token-weighted)
- MUST pass tests/test_batched_sft.py gradient-equivalence before any
  training use: batched gradients on identical data must match serial
  accumulated gradients within fp tolerance
"""
import torch

from training.evidence_sft import EOS_ID, _subseq_positions


def sft_step_batched(model, tok, pairs, opt, device="cpu", eos_id=EOS_ID,
                     first_token_weight=1.0, key_weight=1.0):
    """One optimizer step over a batch of pairs. Returns mean loss or None
    if no pair is usable. Mirrors sft_step semantics per example."""
    seqs = []
    for pair in pairs:
        p_ids = tok.encode(pair["prompt"])
        a_ids = tok.encode(pair["target"]) + [eos_id]
        ids = (p_ids + a_ids)[:model.cfg.max_seq_len]
        if len(ids) < 6 or len(p_ids) >= model.cfg.max_seq_len:
            continue
        seqs.append((pair, p_ids, ids))
    if not seqs:
        return None
    maxlen = max(len(ids) for _, _, ids in seqs)
    if maxlen < 2:
        return None
    batch = torch.full((len(seqs), maxlen), eos_id, dtype=torch.long,
                       device=device)
    for i, (_, _, ids) in enumerate(seqs):
        batch[i, :len(ids)] = torch.tensor(ids, dtype=torch.long,
                                           device=device)
    inp = batch[:, :-1]
    logits = model(inp)["logits"][:, :inp.shape[1]]
    labels = batch[:, 1:]

    per_example = []
    for i, (pair, p_ids, ids) in enumerate(seqs):
        real_len = len(ids)
        n_pos = real_len - 1  # supervised input positions: 0..real_len-2
        start = max(len(p_ids) - 1, 0)
        if start >= n_pos:
            continue
        pos = torch.arange(start, n_pos, device=device)
        lg = logits[i, pos]                       # (n, V)
        lb = labels[i, pos]
        losses = torch.nn.functional.cross_entropy(lg, lb, reduction="none")
        if first_token_weight != 1.0 or key_weight != 1.0:
            w = torch.ones_like(losses)
            if first_token_weight != 1.0:
                w[0] = first_token_weight
            if key_weight != 1.0 and pair.get("weight_strings"):
                a_ids_ = tok.encode(pair["target"])
                for s in pair["weight_strings"]:
                    n_ids = tok.encode(s)
                    for pos0 in _subseq_positions(a_ids_, n_ids):
                        base = len(p_ids) - 1
                        for j in range(pos0, pos0 + len(n_ids)):
                            li = base + j
                            if start <= li < start + len(w):
                                w[li - start] = key_weight
            losses = losses * w
        per_example.append(losses.mean())
    if not per_example:
        return None
    loss = torch.stack(per_example).mean()
    opt.zero_grad()
    loss.backward()
    opt.step()
    return loss.item()


def train_sft_batched(model, tokenizer, train_pairs, epochs=2, lr=5e-4,
                      device="cpu", seed=0, eos_id=EOS_ID, batch_size=8,
                      first_token_weight=1.0, key_weight=1.0):
    """Batched counterpart of train_sft: same shuffling/loop structure,
    chunked into batches. Note: batching changes gradient noise — same
    expectation as serial example-averaged accumulation, less noise."""
    import random as _r
    rng = _r.Random(seed)
    opt = torch.optim.AdamW(model.parameters(), lr=lr)
    model.to(device).train()
    hist = []
    for _ in range(epochs):
        rng.shuffle(train_pairs)
        tot, n = 0.0, 0
        for b0 in range(0, len(train_pairs), batch_size):
            chunk = train_pairs[b0:b0 + batch_size]
            l = sft_step_batched(model, tokenizer, chunk, opt, device,
                                 eos_id, first_token_weight, key_weight)
            if l is not None:
                tot += l
                n += 1
        hist.append(tot / max(n, 1))
    return {"sft_loss_history": hist, "steps": n * epochs}
