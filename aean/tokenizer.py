"""Byte-level BPE tokenizer for the language I/O path.

Real production swaps this for a trained ~80K-vocab BPE; this is a working
implementation (trainable on any text corpus) with reserved ranges for
belief and action tokens so structured decoding shares one vocabulary.
"""

import json
from collections import Counter


# reserved id ranges (added on top of byte ids 0-255)
ACTION_TOKEN_START = 300      # 11 action tokens
BELIEF_TOKEN_START = 320      # belief slot markers


class ByteBPE:
    def __init__(self):
        self.merges = []          # list of (idA, idB) -> new_id
        self.vocab_size = 256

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

    def save(self, path: str):
        json.dump({"merges": self.merges, "vocab_size": self.vocab_size},
                  open(path, "w"))

    @classmethod
    def load(cls, path: str) -> "ByteBPE":
        d = json.load(open(path))
        t = cls()
        t.merges = [tuple(m) for m in d["merges"]]
        t.vocab_size = d["vocab_size"]
        return t
