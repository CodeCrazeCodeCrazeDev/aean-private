"""Byte-level BPE tokenizer for the language I/O path.

Real production swaps this for a trained ~80K-vocab BPE; this is a working
implementation (trainable on any text corpus) with reserved ranges for
belief and action tokens so structured decoding shares one vocabulary.
"""

import json
from collections import Counter


# Reserved id ranges. The flat constants below describe the LEGACY
# layout of an untrained tokenizer (vocab_size == 256): merges would
# fill 256..299, action tokens sat at 300, belief markers at 320. Any
# trained vocabulary larger than ~44 merges overruns that layout, so
# reserved ids are allocated per tokenizer ABOVE vocab_size via
# action_token_start / belief_token_start.
ACTION_TOKEN_START = 300      # legacy flat layout, untrained vocab only
BELIEF_TOKEN_START = 320      # legacy flat layout, untrained vocab only
N_ACTION_TOKENS = 11


class ByteBPE:
    def __init__(self):
        self.merges = []          # list of (idA, idB) -> new_id
        self.vocab_size = 256

    @property
    def action_token_start(self) -> int:
        """Reserved ids sit above the learned vocabulary -- a merge id
        can never collide with a structured token for any vocab_size."""
        return self.vocab_size

    @property
    def belief_token_start(self) -> int:
        return self.vocab_size + N_ACTION_TOKENS

    def train(self, corpus: list, target_vocab: int = 1000):
        seqs = [list(s.encode("utf-8")) for s in corpus]
        next_id = 256
        while next_id < target_vocab:
            counts = Counter()
            for s in seqs:
                counts.update(zip(s, s[1:]))
            if not counts:
                break
            (a, b), _ = counts.most_common(1)[0]
            self.merges.append((a, b))
            seqs = [self._merge(s, a, b, next_id) for s in seqs]
            next_id += 1
        self.vocab_size = next_id

    @staticmethod
    def _merge(seq, a, b, new_id):
        out, i = [], 0
        while i < len(seq):
            if i + 1 < len(seq) and seq[i] == a and seq[i + 1] == b:
                out.append(new_id)
                i += 2
            else:
                out.append(seq[i])
                i += 1
        return out

    def encode(self, text: str) -> list:
        seq = list(text.encode("utf-8"))
        for idx, (a, b) in enumerate(self.merges):
            seq = self._merge(seq, a, b, 256 + idx)
        return seq

    def decode(self, ids: list) -> str:
        id2bytes = {i: bytes([i]) for i in range(256)}
        for idx, (a, b) in enumerate(self.merges):
            id2bytes[256 + idx] = id2bytes[a] + id2bytes[b]
        return b"".join(id2bytes[i] for i in ids if i in id2bytes).decode(
            "utf-8", errors="replace")

    def to_dict(self) -> dict:
        """Primitive-dict form: merges as [a, b] lists so the payload is
        json-serializable AND torch.load(weights_only=True) safe -- this
        is what gets bundled inside checkpoints."""
        return {"merges": [[a, b] for a, b in self.merges],
                "vocab_size": self.vocab_size}

    @classmethod
    def from_dict(cls, d: dict) -> "ByteBPE":
        t = cls()
        t.merges = [tuple(m) for m in d["merges"]]
        t.vocab_size = d["vocab_size"]
        return t

    def fingerprint(self) -> str:
        """sha256 over the canonical serialization -- token ids are only
        meaningful against this exact vocabulary."""
        import hashlib
        return hashlib.sha256(json.dumps(
            self.to_dict(), sort_keys=True).encode()).hexdigest()

    def save(self, path: str):
        json.dump(self.to_dict(), open(path, "w"))

    @classmethod
    def load(cls, path: str) -> "ByteBPE":
        return cls.from_dict(json.load(open(path)))
