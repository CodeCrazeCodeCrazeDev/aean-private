"""Physical/economic rules the world model's predictions must obey.

The world model can learn correlations; the RULES are the structure
it must not violate. Each rule is a named invariant over
(prev, action, next) triples in env obs space:

- month_counter: time advances by exactly +1, never skips/reverses
- nonnegativity: cash, price, demand, customers, product, morale >= 0
- price_bounds: price stays inside [0.1, 50.0] — the env clamps it
- cash_conservation: cash' ~= cash + revenue - expense; no money
  appears from nowhere except an explicit funding action
- death_absorbing: dead stays dead — no resurrection transitions
- demand_sanity: demand >= 0 and doesn't spike by orders in one step
  without a cause field

A prediction that violates a rule is wrong regardless of how well it
matched its neighbors — this is the 'underlying rules' layer, not a
learned preference.
"""

# obs field indices -- LEGACY private layout, NOT the env obs order.
# The live 19-field obs layout is aean/worldstate.py FIELD_SCHEMA
# (month=9, price=10, no 'alive' field); this map predates it and no
# production caller feeds env obs here (only tests/test_operator.py
# with synthetic vectors in this same private layout). Retained under
# the no-deletion rule pending operator disposition.
FIELD = {"cash": 0, "price": 1, "demand": 2, "demand_prev": 3,
         "customers": 4, "product": 5, "morale": 6, "runway": 7,
         "burn": 8, "revenue": 9, "expense": 10, "month": 11,
         "val": 12, "competitors": 13, "macro": 14,
         "c_pop": 15, "c_income": 16, "c_demand": 17, "alive": 18}

FUNDING_ACTIONS = {7, 8}   # raise / bridge style actions that inject cash


def _g(obs, field, default=0.0):
    try:
        return float(obs[FIELD[field]])
    except (IndexError, KeyError):
        return default


def check_rules(prev, action_idx: int, nxt) -> list[dict]:
    """Return the list of violated rules for one transition.
    prev/next: obs vectors (list/tensor) with FIELD indices."""
    violations = []

    # 1. month must advance by exactly 1
    dm = _g(nxt, "month") - _g(prev, "month")
    if abs(dm - 1.0) > 1e-6:
        violations.append({"rule": "month_counter",
                           "detail": f"month delta {dm}, expected +1"})

    # 2. non-negativity on physical quantities
    for f in ("cash", "price", "demand", "customers", "product",
              "morale", "revenue", "expense"):
        v = _g(nxt, f)
        if v < -1e-6:
            violations.append({"rule": "nonnegativity",
                               "detail": f"{f}={v} < 0"})

    # 3. price bounds — env clamps to [0.1, 50]
    p = _g(nxt, "price")
    if p < 0.1 - 1e-4 or p > 50.0 + 1e-4:
        violations.append({"rule": "price_bounds",
                           "detail": f"price={p} outside [0.1,50]"})

    # 4. cash conservation (unless funding action)
    if action_idx not in FUNDING_ACTIONS:
        delta = (_g(nxt, "cash") - _g(prev, "cash"))
        expect = _g(nxt, "revenue") - _g(nxt, "expense")
        if abs(delta - expect) > max(0.05, 0.2 * abs(expect)):
            violations.append({
                "rule": "cash_conservation",
                "detail": f"cash delta {delta:.3f} vs rev-exp "
                          f"{expect:.3f}"})

    # 5. death absorbing — once cash<=0 & dead, no resurrection
    if _g(prev, "alive", 1.0) <= 0.0 and _g(nxt, "alive", 1.0) > 0.0:
        violations.append({"rule": "death_absorbing",
                           "detail": "dead venture came back to life"})

    # 6. demand sanity — no >3x single-step spike without a cause
    d0, d1 = _g(prev, "demand"), _g(nxt, "demand")
    if d0 > 0 and d1 > 3.5 * d0 + 0.5:
        violations.append({"rule": "demand_sanity",
                           "detail": f"demand {d0}->{d1} unexplained "
                                     f"spike"})

    return violations


def rule_consistency(transitions: list[dict]) -> dict:
    """Score a batch of transitions: fraction satisfying all rules
    + per-rule violation counts. A model with good Spearman but
    frequent violations is not a world model — it's a curve fit."""
    if not transitions:
        return {"score": None, "violations": {}, "n": 0}
    counts = {}
    clean = 0
    for t in transitions:
        v = check_rules(t["prev"], t.get("action_idx", 0), t["next"])
        for vi in v:
            counts[vi["rule"]] = counts.get(vi["rule"], 0) + 1
        if not v:
            clean += 1
    return {"score": clean / len(transitions), "violations": counts,
            "n": len(transitions)}
