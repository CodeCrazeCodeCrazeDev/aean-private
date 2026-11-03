"""Cross-request prefix cache: shared KV entries keyed by prompt
hash, LRU-bounded, thread-locked — the local stand-in for a serving
prefix cache. One process, many requests sharing state."""
import hashlib, threading, time
from collections import OrderedDict


class PrefixCache:
    def __init__(self, max_entries: int = 64):
        self._cache = OrderedDict()
        self._lock = threading.Lock()
        self.max_entries = max_entries
        self.hits = self.misses = 0

    def _key(self, tokens: list[int]) -> str:
        return hashlib.sha256(
            ",".join(str(t) for t in tokens).encode()).hexdigest()[:16]

    def get(self, tokens: list[int]):
        k = self._key(tokens)
        with self._lock:
            if k in self._cache:
                self._cache.move_to_end(k)
                self.hits += 1
                return self._cache[k]
            self.misses += 1
            return None

    def put(self, tokens: list[int], value) -> None:
        k = self._key(tokens)
        with self._lock:
            self._cache[k] = value
            self._cache.move_to_end(k)
            if len(self._cache) > self.max_entries:
                self._cache.popitem(last=False)  # LRU evict
