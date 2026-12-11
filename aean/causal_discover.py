"""Causal discovery over transition data -- proposals, not truth.

The declared graph in worldstate.py is prior knowledge. This module
checks it against data: from (s_t, a_t, s_{t+1}) pairs, estimate which
fields actually move which others, and where the declared graph has no
explanation at all (the unknown-unknown pathway -- a field changes
systematically but no declared parent predicts it).

Method at this scale (honest, not causal ML):
  - action effects: mean field-delta when action taken vs not
    (difference-in-means; confounded, labeled as such)
  - field -> field: lagged correlation of parent_t with child_{t+1} delta
  - edge proposal = |effect| above a percentile threshold, held-out
    validated by split-half replication (idea 12: candidate -> evidence
    -> replication -> promotion -- no auto-promotion into the graph)

Every output is tagged "proposed"/"declared"/"unexplained" -- the
ontology expands through validation, never by fiat.
"""

import torch

from .worldstate import FIELD_SCHEMA, CAUSAL_EDGES, FIELD_BY_NAME
from env.economy import BINS_PER_FIELD

DECLARED = {(FIELD_BY_NAME[p], FIELD_BY_NAME[c])
            for p, c in CAUSAL_EDGES
            if p in FIELD_BY_NAME and c in FIELD_BY_NAME}


def _decode(pairs):
    """(obs, a, p, r, done, obs') pairs -> per-field float deltas."""
    fields = []
    for obs_t, a, p, r, done, obs_t1 in pairs:
        t = obs_t[0].tolist()
        t1 = obs_t1[0].tolist()
        cur = [(t[f] - f * BINS_PER_FIELD + 0.5) / BINS_PER_FIELD
               for f in range(len(FIELD_SCHEMA))]
        nxt = [(t1[f] - f * BINS_PER_FIELD + 0.5) / BINS_PER_FIELD
               for f in range(len(FIELD_SCHEMA))]
        fields.append({"a": a, "cur": cur, "delta": [n - c for c, n in
                                                    zip(cur, nxt)]})
    return fields


def propose_edges(pairs: list, top_pct: float = 0.75) -> dict:
    """Estimate candidate causal edges from transition pairs.

    Returns:
      action_effects  -- {action_idx: {field: mean_delta}} -- what
                         actions actually move (interventional info
                         from exploration data; labelled confounded)
      proposed_edges  -- [(parent, child, strength)] field->field
                         lagged effects above threshold
      unexplained     -- fields with large systematic deltas that no
                         declared edge's parent correlates with
                         (candidate missing-variable signals)
      replication     -- split-half agreement rate of proposed edges
    """
    recs = _decode(pairs)
    n_f = len(FIELD_SCHEMA)
    names = [n for _, n, _, _ in FIELD_SCHEMA]
    if len(recs) < 16:
        return {"action_effects": {}, "proposed_edges": [],
                "declared_edges": [(names[p], names[c])
                                   for p, c in sorted(DECLARED)],
                "unexplained": [], "edge_replication": 0.0,
                "insufficient_data": True,
                "basis": "proposed", "ground_truth": False}

    # --- action effects (difference in mean delta, taken vs not) ---
    action_effects = {}
    acts = sorted({r["a"] for r in recs})
    for a in acts:
        on = [r for r in recs if r["a"] == a]
        off = [r for r in recs if r["a"] != a]
        if len(on) < 8 or len(off) < 8:
            continue
        action_effects[a] = {
            names[f]: round(
                sum(r["delta"][f] for r in on) / len(on) -
                sum(r["delta"][f] for r in off) / len(off), 4)
            for f in range(n_f)}

    # --- field -> field lagged correlations ---
    corr = [[0.0] * n_f for _ in range(n_f)]
    xs = torch.tensor([r["cur"] for r in recs])
    ys = torch.tensor([r["delta"] for r in recs])
    for p in range(n_f):
        x = xs[:, p] - xs[:, p].mean()
        for c in range(n_f):
            y = ys[:, c] - ys[:, c].mean()
            d = (x.norm() * y.norm()).item()
            corr[p][c] = (x * y).sum().item() / d if d > 0 else 0.0
    flat = sorted(abs(v) for row in corr for v in row)
    thresh = flat[min(int(top_pct * len(flat)), len(flat) - 1)]
    proposed = [(names[p], names[c], round(corr[p][c], 3))
                for p in range(n_f) for c in range(n_f)
                if p != c and abs(corr[p][c]) >= thresh]

    # --- split-half replication (candidate -> evidence -> replicate) ---
    h = len(recs) // 2
    def _props(chunk):
        xs_ = torch.tensor([r["cur"] for r in chunk])
        ys_ = torch.tensor([r["delta"] for r in chunk])
        s = set()
        for p in range(n_f):
            x = xs_[:, p] - xs_[:, p].mean()
            for c in range(n_f):
                if p == c:
                    continue
                y = ys_[:, c] - ys_[:, c].mean()
                d = (x.norm() * y.norm()).item()
                if d > 0 and abs((x * y).sum().item() / d) >= thresh:
                    s.add((p, c))
        return s
    s1, s2 = _props(recs[:h]), _props(recs[h:])
    replication = len(s1 & s2) / max(len(s1 | s2), 1)

    # --- unexplained: fields with systematic drift and no declared parent
    mean_abs_delta = {f: abs(sum(r["delta"][f] for r in recs) / len(recs))
                      for f in range(n_f)}
    parents_of = {c: [p for p, cc in DECLARED if cc == c]
                  for c in range(n_f)}
    unexplained = []
    for f in range(n_f):
        if mean_abs_delta[f] < 0.02:
            continue
        explained = any(abs(corr[p][f]) >= 0.1 for p in parents_of.get(f, []))
        if not explained:
            unexplained.append({
                "field": names[f],
                "mean_abs_delta": round(mean_abs_delta[f], 4),
                "declared_parents": [names[p] for p in
                                     parents_of.get(f, [])],
                "kind": "missing_variable_candidate",
                "basis": "proposed"})

    return {"action_effects": action_effects,
            "proposed_edges": proposed,
            "declared_edges": [(names[p], names[c])
                               for p, c in sorted(DECLARED)],
            "unexplained": unexplained,
            "edge_replication": round(replication, 3),
            "basis": "proposed", "ground_truth": False}
