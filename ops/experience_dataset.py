"""EECLA Phase 3 — time-safe experience replay dataset + hashed manifest.

Builds train/holdout splits from EconomicExperience records with:
- time-safety: records with known_at > cutoff are invisible to training
- holdout isolation: split at experience level (episode), never row-level
- provenance: every record digest + manifest hash chained
- access restrictions: records carrying data_use_restrictions are
  segregated into restricted_holdout unless explicitly allowed
"""

import hashlib
import json
import time


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True,
                                   default=str).encode()).hexdigest()


def build_dataset(experiences: list, *, known_at_cutoff: float,
                  holdout_venture_ids: set | None = None,
                  holdout_frac: float = 0.25,
                  allow_restricted: bool = False,
                  seed: int = 0) -> dict:
    """Time-safe, holdout-isolated dataset with provenance manifest."""
    import random
    train, holdout, restricted, excluded = [], [], [], []
    for e in experiences:
        d = e.digest() if hasattr(e, "digest") else _digest(e)
        rec = {"digest": d, "venture_id": e.venture_id,
               "env_mode": e.env_mode, "evidence_class": e.evidence_class,
               "known_at": e.known_at,
               "restricted": bool(e.data_use_restrictions)}
        if e.known_at > known_at_cutoff:
            excluded.append({**rec, "reason": "future_of_cutoff"})
            continue
        if rec["restricted"] and not allow_restricted:
            restricted.append(rec)
            continue
        (holdout if e.venture_id in (holdout_venture_ids or set())
         else train).append(rec)
    # deterministic experience-level split inside the train pool when no
    # venture holdout was declared
    if not holdout_venture_ids:
        rng = random.Random(seed)
        pool = list(train)
        rng.shuffle(pool)
        k = max(1, int(len(pool) * holdout_frac)) if pool else 0
        holdout, train = pool[:k], pool[k:]
    manifest = {
        "version": 1, "built_at": time.time(),
        "known_at_cutoff": known_at_cutoff,
        "counts": {"train": len(train), "holdout": len(holdout),
                   "restricted": len(restricted),
                   "excluded_future": len(excluded)},
        "train_digests": sorted(r["digest"] for r in train),
        "holdout_digests": sorted(r["digest"] for r in holdout),
        "restricted_digests": sorted(r["digest"] for r in restricted),
        "temporal_check": "all train+holdout known_at <= cutoff",
        "isolation_check": "experience-level split; no digest may appear "
                           "in both train and holdout",
    }
    manifest["manifest_sha256"] = _digest(manifest)
    return {"train": train, "holdout": holdout, "restricted": restricted,
            "excluded": excluded, "manifest": manifest}


def verify_isolation(dataset: dict) -> bool:
    t = set(dataset["manifest"]["train_digests"])
    h = set(dataset["manifest"]["holdout_digests"])
    return not (t & h)
