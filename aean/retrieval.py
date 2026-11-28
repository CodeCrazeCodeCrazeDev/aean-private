"""Retrieval interface: hashed bag-of-words similarity over a local corpus,
plus the escalation hook to a larger sibling / frontier model.

Knowledge lives here, not in weights -- the model asks rather than knows.
In production the corpus is market data, filings, regulatory text; the
escalate callable is AEAN-Scale or a frontier API.
"""

import hashlib
import math
import re
from collections import Counter


def _tokens(text: str) -> list:
    return re.findall(r"[a-z0-9]+", text.lower())


def _hash_vec(text: str, dim: int = 2048) -> dict:
    v = Counter()
    for w in _tokens(text):
        # hash() is salted per process (PYTHONHASHSEED): vectors built
        # in one run are incomparable with a corpus hashed in another.
        # A stable digest keeps buckets reproducible across restarts.
        h = int.from_bytes(hashlib.sha256(w.encode()).digest()[:8],
                           "little")
        v[h % dim] += 1.0
    return v


def _cos(a: dict, b: dict) -> float:
    dot = sum(a[k] * b.get(k, 0.0) for k in a)
    na = math.sqrt(sum(x * x for x in a.values()))
    nb = math.sqrt(sum(x * x for x in b.values()))
    return dot / (na * nb + 1e-9)


class LocalCorpus:
    """Minimal retrieval corpus. Swap internals for embeddings + ANN at
    scale; the interface is what the model trains against."""

    def __init__(self):
        self.docs = []            # list of {"text": str, "meta": dict}
        self.vecs = []

    def add(self, text: str, meta: dict | None = None):
        self.docs.append({"text": text, "meta": meta or {}})
        self.vecs.append(_hash_vec(text))

    def _encode(self, text: str):
        return _hash_vec(text)

    def retrieve(self, query: str, k: int = 3) -> list:
        qv = self._encode(query)
        scored = sorted(((_cos(qv, v), i) for i, v in enumerate(self.vecs)),
                        reverse=True)
        return [self.docs[i] | {"score": s} for s, i in scored[:k]]


class EmbeddingCorpus(LocalCorpus):
    """Dense retrieval: documents encoded by the model's own backbone
    (mean-pooled final hidden state over the ByteBPE-encoded text). The
    model literally retrieves in its own representation space -- the
    intended design, since the same encoder is trained end-to-end."""

    def __init__(self, model, tokenizer, device: str = "cpu"):
        super().__init__()
        self.model = model.to(device).eval()
        self.tok = tokenizer
        self.device = device

    def _encode(self, text: str):
        import torch
        ids = torch.tensor([self.tok.encode(text)], dtype=torch.long,
                           device=self.device)
        if ids.shape[1] == 0:
            ids = torch.zeros(1, 1, dtype=torch.long, device=self.device)
        with torch.no_grad():
            h = self.model.backbone(ids)                  # (1,T,D)
        v = h.mean(1).squeeze(0)                          # (D,)
        return {i: x for i, x in enumerate(v.tolist()) if x != 0.0}

    def add(self, text: str, meta: dict | None = None):
        self.docs.append({"text": text, "meta": meta or {}})
        self.vecs.append(self._encode(text))


def escalate(prompt: str, reason: str, frontier_fn=None) -> dict:
    """Escalation path. In production frontier_fn calls AEAN-Scale or an
    external model; without it, returns a marked deferral."""
    if frontier_fn is not None:
        return {"escalated": True, "reason": reason,
                "response": frontier_fn(prompt)}
    return {"escalated": True, "reason": reason,
            "response": None,
            "note": "no frontier_fn configured -- decision deferred"}
