"""Draft-verify speculative decoding pin tests (aean/specdec.py).

The module is self-declared UNREFERENCED pending operator disposition;
it survives on the no-deletion rule and is pinned in frozen manifests.
Its core claim — verified outputs identical to greedy decode with fewer
model calls — is exactly what a draft-verify loop must guarantee, so it
gets pinned here rather than left unchecked.
"""
from __future__ import annotations

import torch

from aean.specdec import ngram_draft, speculative_generate


class _Scripted:
    """Deterministic stub model: emits the seq successor of the last input
    token as an argmax-logit. Greedy decode of this model is exactly `seq`."""

    def __init__(self, seq, vocab=64, start=1):
        self.next_of = {start: seq[0]}
        self.next_of.update({a: b for a, b in zip(seq, seq[1:])})
        self.next_of[seq[-1]] = seq[-1]          # eos-free tail: repeats
        self.vocab = vocab
        self.training = True

    def eval(self):
        self.training = False

    def train(self, mode=True):
        self.training = mode

    def new_cache(self, batch, device):
        return None

    def __call__(self, ids, **kw):
        tok = self.next_of[int(ids[0, -1])]
        logits = torch.full((ids.shape[0], 1, self.vocab), -1e9)
        logits[0, 0, tok] = 0.0
        return {"logits": logits}


def test_ngram_draft_continues_last_seen_bigram():
    memory = {1: 2, 2: 3, 3: 4}
    assert ngram_draft([1], memory, k=3) == [2, 3, 4]
    assert ngram_draft([1, 3], memory, k=2) == [4]       # stops at chain end
    assert ngram_draft([9], memory, k=3) == []          # unknown bigram


def test_speculative_output_identical_to_greedy_fewer_calls():
    seq = [10, 11, 12, 13, 14, 15, 16, 17]
    ids = torch.tensor([[1]])
    # oracle drafter: proposes the true next tokens via the seq bigram map
    memory = {a: b for a, b in zip(seq, seq[1:])}
    oracle = lambda ctx: ngram_draft(ctx[0].tolist(), memory, k=3)

    spec = speculative_generate(_Scripted(seq), ids.clone(), oracle,
                                max_new=8, draft_k=3)
    # same-token pure-greedy baseline
    from aean.generate import generate
    base = generate(_Scripted(seq), torch.tensor([[1]]),
                    max_new_tokens=8, temperature=0.0)
    greedy_tokens = base[0, 1:].tolist()

    assert spec["tokens"][:len(greedy_tokens)] == greedy_tokens
    assert spec["model_calls"] < len(greedy_tokens)
    assert spec["accepted"] > 0 and spec["acceptance_rate"] is not None


def test_speculative_rejects_wrong_drafts_same_output():
    seq = [10, 11, 12, 13]
    ids = torch.tensor([[1]])
    bad = lambda ctx: [99, 98]  # never matches the model's continuation
    spec = speculative_generate(_Scripted(seq), ids.clone(), bad,
                                max_new=4, draft_k=2)
    assert spec["tokens"][:4] == seq[:4]
    assert spec["accepted"] == 0
