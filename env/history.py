"""Real-data corpus tooling.

The schema the whole pipeline speaks is the trace JSONL record. This
module is the importer: it validates episodes, converts external company
records (monthly financials + events) into that schema, applies
time-indexed information hiding, and produces held-out splits.

A 'company record' is the shape real historical data arrives in:

  {"company": "acme", "sector": "saas",
   "months": [{"month": 0, "cash": 1.2, "revenue": 0.01, "burn": 0.08,
               "customers": 30, "event": "seed_raise", "amount": 1.0}, ...],
   "outcome": "ipo" | "acquired" | "dead" | "operating",
   "exit_valuation": 4.2}                    # normalized units

Months without an event get the best-effort action inferred (wait/spend/
build from burn+quality deltas); the record is honest that action labels
on real data are partially inferred, not observed.
"""

import json
import random

REQUIRED_STEP_FIELDS = {"month", "obs", "action", "params", "reward"}
REQUIRED_OBS_FIELDS = {"cash", "revenue", "burn", "customers", "share"}


def validate_episode(ep: dict) -> list:
    """Return a list of schema violations (empty = valid)."""
    errs = []
    for k in ("steps", "outcome"):
        if k not in ep:
            errs.append(f"missing episode key: {k}")
            return errs
    for i, s in enumerate(ep["steps"]):
        missing = REQUIRED_STEP_FIELDS - set(s)
        if missing:
            errs.append(f"step {i}: missing {sorted(missing)}")
        elif not isinstance(s["obs"], dict) or \
                REQUIRED_OBS_FIELDS - set(s["obs"]):
            errs.append(f"step {i}: obs missing "
                        f"{sorted(REQUIRED_OBS_FIELDS - set(s['obs']))}")
        if not (0 <= s.get("action", -1) <= 10):
            errs.append(f"step {i}: action {s.get('action')} out of range")
    if not isinstance(ep["outcome"], dict):
        errs.append("outcome must be a dict")
    return errs


def validate_corpus(path: str) -> dict:
    n, bad = 0, []
    with open(path, encoding="utf-8") as f:
        for ln, line in enumerate(f):
            if not line.strip():
                continue
            ep = json.loads(line)
            errs = validate_episode(ep)
            n += 1
            if errs:
                bad.append({"line": ln, "errors": errs})
    return {"episodes": n, "invalid": len(bad), "errors": bad[:10]}


_EVENT_ACTION = {"seed_raise": 5, "series_a": 5, "series_b": 5, "raise": 5,
                 "hire_spree": 3, "layoffs": 4, "pivot": 8,
                 "partnership": 7, "shutdown": 9, "price_change": 0,
                 "product_launch": 1, "acquisition": 2, "marketing_push": 6}


def record_to_episode(rec: dict, prev_cash: float = None) -> dict:
    """Convert an external company record into the trajectory schema.

    Action labels: explicit events map to action types; uneventful months
    are labeled by heuristic (higher-than-baseline spend -> SPEND, burn
    growth -> HIRE, else WAIT) and flagged params[3]=1 (inferred)."""
    steps, prev = [], None
    sec = rec.get("provenance") == "sec-edgar"
    for m in rec["months"]:
        obs = {"cash": m["cash"], "revenue": m.get("revenue", None if sec else 0.0),
               "burn": m.get("burn", None if sec else 0.0),
               "customers": ([m["customers"]] if isinstance(
                   m.get("customers"), (int, float)) else
                   m.get("customers", None if sec else [0.0])),
               "share": m.get("share", None if sec else 0.0)}
        ev = m.get("event")
        if ev in _EVENT_ACTION:
            inferred = float(m.get("event_inferred", False))
            action = _EVENT_ACTION[ev]
            params = [min(1.0, m.get("amount", 0.3)), 0.2, 0, inferred]
        else:
            action = 10                                   # WAIT default
            if not sec and prev and m.get("burn", 0) > prev.get("burn", 0) * 1.3:
                action = 3                                # HIRE guess
            elif not sec and prev and m.get("cash", 0) < prev.get("cash", 0) - \
                    prev.get("burn", 1) * 1.5:
                action = 6                                # SPEND guess
            params = [0.1, 0, 0, 1.0]                     # inferred flag
        reward = (obs["cash"] - prev["cash"]) if prev else 0.0
        steps.append({"month": m["month"], "obs": obs, "action": action,
                      "action_basis": "inferred" if params[3] else "reported_by_source",
                      "params": params, "reward": reward,
                      "gated": False, "val": m.get("valuation", None if sec else 0.0),
                      "regime": m.get("regime", None if sec else 1),
                      "death": None, "known_at": m.get("known_at"),
                      "facts": m.get("facts", {}),
                      "missing": m.get("missing", []),
                      "axes": rec.get("axes", {}),
                      "hidden": {}})
        prev = m
    dead = (None if rec.get("outcome") == "unknown"
            else rec.get("outcome") == "dead")
    if steps and dead:
        steps[-1]["death"] = rec.get("death_mode", "bankrupt")
    return {"meta": {"source": rec.get("provenance", "real"),
                     "company": rec.get("company", "?"),
                     "sector": rec.get("sector", "?"),
                     "approx": rec.get("approx", True)},
            "axes": rec.get("axes", {}),
            "hidden": rec.get("hidden", {}),
            "steps": steps,
            "outcome": {"months": len(steps),
                        "final_cash": rec["months"][-1]["cash"],
                        "valuation": rec.get("exit_valuation", 0.0),
                        "died": dead}}


def hide_future(ep: dict, t: int, as_of: str | None = None) -> dict:
    """Time-indexed information hiding: only steps available by as_of
    and at or before index t; outcomes are hidden. Steps lacking
    `known_at` provenance are dropped -- the count is reported on
    `dropped_no_provenance` so an episode silently reducing to an
    empty history (e.g. non-EDGAR traces) is visible, not silent."""
    import copy
    e = copy.deepcopy(ep)
    before = e["steps"][:t + 1]
    e["steps"] = [s for s in before
                  if as_of is None or (s.get("known_at") is not None
                                       and s["known_at"] <= as_of)]
    dropped = len(before) - len(e["steps"])
    e["outcome"] = {"months": len(e["steps"]), "hidden": True}
    if dropped:
        e["outcome"]["dropped_no_provenance"] = dropped
    e["hidden"] = {}                                      # truths not knowable
    return e


def split_corpus(episodes: list, val_frac: float = 0.2,
                 seed: int = 0) -> tuple:
    """Deterministic held-out split at the *episode* level (never mid-
    episode -- leakage across the boundary would corrupt Tier-2)."""
    rng = random.Random(seed)
    idx = list(range(len(episodes)))
    rng.shuffle(idx)
    n_val = max(1, int(len(episodes) * val_frac))
    return ([episodes[i] for i in idx[n_val:]],
            [episodes[i] for i in idx[:n_val]])


def write_corpus(episodes: list, path: str):
    with open(path, "w", encoding="utf-8") as f:
        for ep in episodes:
            f.write(json.dumps(ep) + "\n")


# ---------------- seeded public trajectories ----------------
# Approximate, hand-encoded from widely reported public figures; flagged
# meta.approx=True. These exist to exercise the real-data path with real
# shapes -- they are NOT calibration-grade data. Roughly monthly records
# compressed to the schema's normalized units (cash in ~$10M, revenue in
# ~$10M/mo).

PUBLIC_SEED = [
    {"company": "airbnb_like", "sector": "marketplace", "approx": True,
     "axes": {"capital_intensity": 0.2, "cycle_time": 0.4,
              "regulatory_load": 0.6, "network_effects": 0.8},
     "months": [
         {"month": 0, "cash": 0.02, "revenue": 0.0, "burn": 0.005,
          "customers": 100},
         {"month": 3, "cash": 0.05, "revenue": 0.001, "burn": 0.008,
          "customers": 800, "event": "seed_raise", "amount": 0.06},
         {"month": 6, "cash": 0.04, "revenue": 0.004, "burn": 0.012,
          "customers": 3000},
         {"month": 12, "cash": 0.6, "revenue": 0.01, "burn": 0.02,
          "customers": 12000, "event": "series_a", "amount": 0.7},
         {"month": 24, "cash": 0.5, "revenue": 0.05, "burn": 0.04,
          "customers": 60000},
         {"month": 36, "cash": 1.8, "revenue": 0.15, "burn": 0.08,
          "customers": 200000, "event": "series_b", "amount": 1.5},
         {"month": 48, "cash": 1.5, "revenue": 0.4, "burn": 0.15,
          "customers": 500000},
     ],
     "outcome": "ipo", "exit_valuation": 30.0},
    {"company": "juicero_like", "sector": "hardware", "approx": True,
     "axes": {"capital_intensity": 0.9, "cycle_time": 0.8,
              "regulatory_load": 0.3, "network_effects": 0.1},
     "months": [
         {"month": 0, "cash": 0.4, "revenue": 0.0, "burn": 0.03,
          "customers": 0, "event": "seed_raise", "amount": 0.4},
         {"month": 6, "cash": 0.3, "revenue": 0.005, "burn": 0.05,
          "customers": 2000, "event": "product_launch"},
         {"month": 12, "cash": 0.9, "revenue": 0.01, "burn": 0.08,
          "customers": 5000, "event": "series_b", "amount": 0.7},
         {"month": 18, "cash": 0.6, "revenue": 0.008, "burn": 0.09,
          "customers": 4000},
         {"month": 24, "cash": 0.3, "revenue": 0.004, "burn": 0.08,
          "customers": 2000, "event": "price_change"},
         {"month": 30, "cash": 0.05, "revenue": 0.002, "burn": 0.07,
          "customers": 500},
         {"month": 33, "cash": -0.02, "revenue": 0.0, "burn": 0.07,
          "customers": 0, "event": "shutdown"},
     ],
     "outcome": "dead", "death_mode": "no_demand", "exit_valuation": 0.0},
    {"company": "quibi_like", "sector": "media", "approx": True,
     "axes": {"capital_intensity": 0.8, "cycle_time": 0.5,
              "regulatory_load": 0.2, "network_effects": 0.4},
     "months": [
         {"month": 0, "cash": 10.0, "revenue": 0.0, "burn": 0.5,
          "customers": 0, "event": "series_b", "amount": 10.0},
         {"month": 3, "cash": 9.0, "revenue": 0.02, "burn": 0.6,
          "customers": 1500000, "event": "product_launch"},
         {"month": 6, "cash": 7.5, "revenue": 0.03, "burn": 0.8,
          "customers": 500000, "event": "marketing_push"},
         {"month": 9, "cash": 5.5, "revenue": 0.02, "burn": 0.8,
          "customers": 300000},
         {"month": 12, "cash": 3.5, "revenue": 0.01, "burn": 0.7,
          "customers": 100000, "event": "shutdown"},
     ],
     "outcome": "dead", "death_mode": "no_demand", "exit_valuation": 0.0},
    {"company": "basecamp_like", "sector": "saas", "approx": True,
     "axes": {"capital_intensity": 0.1, "cycle_time": 0.3,
              "regulatory_load": 0.1, "network_effects": 0.2},
     "months": [
         {"month": 0, "cash": 0.005, "revenue": 0.0, "burn": 0.002,
          "customers": 0},
         {"month": 6, "cash": 0.01, "revenue": 0.003, "burn": 0.003,
          "customers": 2000, "event": "product_launch"},
         {"month": 12, "cash": 0.03, "revenue": 0.008, "burn": 0.005,
          "customers": 8000},
         {"month": 24, "cash": 0.12, "revenue": 0.02, "burn": 0.01,
          "customers": 40000},
         {"month": 36, "cash": 0.3, "revenue": 0.04, "burn": 0.015,
          "customers": 100000},
         {"month": 48, "cash": 0.6, "revenue": 0.06, "burn": 0.02,
          "customers": 200000},
     ],
     "outcome": "operating", "exit_valuation": 3.0},
    {"company": "sprig_like", "sector": "delivery", "approx": True,
     "axes": {"capital_intensity": 0.7, "cycle_time": 0.3,
              "regulatory_load": 0.5, "network_effects": 0.3},
     "months": [
         {"month": 0, "cash": 0.5, "revenue": 0.01, "burn": 0.04,
          "customers": 5000, "event": "seed_raise", "amount": 0.5},
         {"month": 6, "cash": 0.4, "revenue": 0.03, "burn": 0.06,
          "customers": 15000},
         {"month": 12, "cash": 0.8, "revenue": 0.05, "burn": 0.08,
          "customers": 30000, "event": "series_b", "amount": 0.6},
         {"month": 18, "cash": 0.5, "revenue": 0.05, "burn": 0.09,
          "customers": 32000, "event": "layoffs"},
         {"month": 24, "cash": 0.25, "revenue": 0.04, "burn": 0.07,
          "customers": 25000},
         {"month": 30, "cash": 0.08, "revenue": 0.03, "burn": 0.06,
          "customers": 15000},
         {"month": 36, "cash": -0.01, "revenue": 0.0, "burn": 0.05,
          "customers": 0, "event": "shutdown"},
     ],
     "outcome": "dead", "death_mode": "burn_bloat", "exit_valuation": 0.0},
    {"company": "instacart_like", "sector": "marketplace", "approx": True,
     "axes": {"capital_intensity": 0.5, "cycle_time": 0.3,
              "regulatory_load": 0.4, "network_effects": 0.6},
     "months": [
         {"month": 0, "cash": 0.1, "revenue": 0.0, "burn": 0.01,
          "customers": 500, "event": "seed_raise", "amount": 0.1},
         {"month": 6, "cash": 0.08, "revenue": 0.02, "burn": 0.03,
          "customers": 8000},
         {"month": 12, "cash": 0.5, "revenue": 0.05, "burn": 0.05,
          "customers": 40000, "event": "series_a", "amount": 0.4},
         {"month": 24, "cash": 1.2, "revenue": 0.15, "burn": 0.1,
          "customers": 200000, "event": "series_b", "amount": 1.0},
         {"month": 36, "cash": 0.9, "revenue": 0.25, "burn": 0.15,
          "customers": 500000},
         {"month": 60, "cash": 2.0, "revenue": 0.6, "burn": 0.25,
          "customers": 1500000, "event": "series_b", "amount": 1.0},
     ],
     "outcome": "ipo", "exit_valuation": 10.0},
]


def public_seed_corpus() -> list:
    return [record_to_episode(r) for r in PUBLIC_SEED]


if __name__ == "__main__":
    eps = public_seed_corpus()
    write_corpus(eps, "data_public_seed.jsonl")
    for ep in eps:
        errs = validate_episode(ep)
        print(ep["meta"]["company"], "steps:", len(ep["steps"]),
              "valid:", not errs, errs[:1])
    train, val = split_corpus(eps, val_frac=0.34)
    print(f"split: {len(train)} train / {len(val)} val")
    h = hide_future(eps[0], t=2)
    print("hidden view months:", len(h["steps"]),
          "| outcome keys:", sorted(h["outcome"]))
