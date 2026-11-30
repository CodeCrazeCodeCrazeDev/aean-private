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
import math
import random
from datetime import date

REQUIRED_STEP_FIELDS = {"month", "obs", "action", "params", "reward"}
REQUIRED_OBS_FIELDS = {"cash", "revenue", "burn", "customers", "share"}
ACTION_BASES = {"inferred", "reported_by_source", "observed", "simulated",
                "counterfactual", "proxy", "missing"}


def _finite_num(value) -> bool:
    return (not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value))


def _date_text(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _json_finite(value) -> bool:
    if value is None or isinstance(value, (str, bool)):
        return True
    if isinstance(value, (int, float)):
        return math.isfinite(value)
    if isinstance(value, (list, tuple)):
        return all(_json_finite(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _json_finite(v)
                   for k, v in value.items())
    return False


def _facts_valid(facts) -> bool:
    if not isinstance(facts, dict) or not _json_finite(facts):
        return False
    for name, fact in facts.items():
        if not isinstance(name, str) or not name:
            return False
        if isinstance(fact, dict):
            if ("filed_at" in fact and fact["filed_at"] is not None
                    and not _date_text(fact["filed_at"])):
                return False
            if ("derived" in fact
                    and not isinstance(fact["derived"], bool)):
                return False
            if ("basis" in fact
                    and not isinstance(fact["basis"], str)):
                return False
    return True


def _params_valid(params) -> bool:
    return (isinstance(params, (list, tuple)) and len(params) == 4
            and all(_finite_num(v) and 0.0 <= v <= 1.0
                    for v in params))


def _customers_valid(value) -> bool:
    if value is None or _finite_num(value):
        return True
    return (isinstance(value, (list, tuple)) and bool(value)
            and all(_finite_num(v) for v in value))


def validate_episode(ep: dict) -> list:
    """Return a list of schema/provenance violations (empty = valid)."""
    errs = []
    if not isinstance(ep, dict):
        return ["episode must be a dict"]
    for k in ("steps", "outcome"):
        if k not in ep:
            errs.append(f"missing episode key: {k}")
            return errs
    if not isinstance(ep["steps"], list):
        return ["steps must be a list"]
    prev_month = None
    for i, s in enumerate(ep["steps"]):
        if not isinstance(s, dict):
            errs.append(f"step {i}: step must be a dict")
            continue
        missing = REQUIRED_STEP_FIELDS - set(s)
        if missing:
            errs.append(f"step {i}: missing {sorted(missing)}")
            continue
        if (isinstance(s["month"], bool)
                or not isinstance(s["month"], int) or s["month"] < 0):
            errs.append(f"step {i}: month must be a nonnegative integer")
        elif prev_month is not None and s["month"] < prev_month:
            errs.append(f"step {i}: month moved backward")
        else:
            prev_month = s["month"]
        obs = s["obs"]
        if not isinstance(obs, dict) or REQUIRED_OBS_FIELDS - set(obs):
            errs.append(f"step {i}: obs missing required fields")
        else:
            for field in ("cash", "revenue", "burn", "share"):
                value = obs[field]
                if value is not None and not _finite_num(value):
                    errs.append(f"step {i}: obs.{field} must be finite or missing")
            if not _customers_valid(obs["customers"]):
                errs.append(f"step {i}: obs.customers must be finite or missing")
        if (isinstance(s["action"], bool)
                or not isinstance(s["action"], int)
                or not 0 <= s["action"] <= 10):
            errs.append(f"step {i}: action must be an integer in [0,10]")
        if not _params_valid(s["params"]):
            errs.append(f"step {i}: params must be four finite values in [0,1]")
        if not _finite_num(s["reward"]):
            errs.append(f"step {i}: reward must be finite")
        basis = s.get("action_basis")
        if basis is not None:
            if basis not in ACTION_BASES:
                errs.append(f"step {i}: unsupported action_basis")
            elif _params_valid(s["params"]):
                inferred = s["params"][3] > 0.0
                if basis == "inferred" and not inferred:
                    errs.append(f"step {i}: inferred action lacks inferred flag")
                if basis == "reported_by_source" and inferred:
                    errs.append(f"step {i}: reported action carries inferred flag")
        if s.get("known_at") is not None and not _date_text(s["known_at"]):
            errs.append(f"step {i}: known_at must be an ISO date")
        if "facts" in s and not _facts_valid(s["facts"]):
            errs.append(f"step {i}: facts must contain JSON-finite provenance")
        if ("axes" in s and (not isinstance(s["axes"], dict)
                             or not _json_finite(s["axes"]))):
            errs.append(f"step {i}: axes must be a JSON-finite dict")
        if ("hidden" in s and (not isinstance(s["hidden"], dict)
                               or not _json_finite(s["hidden"]))):
            errs.append(f"step {i}: hidden must be a JSON-finite dict")
    if not isinstance(ep["outcome"], dict):
        errs.append("outcome must be a dict")
    else:
        outcome = ep["outcome"]
        if ("months" in outcome
                and (isinstance(outcome["months"], bool)
                     or not isinstance(outcome["months"], int)
                     or outcome["months"] < 0)):
            errs.append("outcome.months must be a nonnegative integer")
        for field in ("final_cash", "valuation"):
            if (field in outcome and outcome[field] is not None
                    and not _finite_num(outcome[field])):
                errs.append(f"outcome.{field} must be finite or missing")
        if "died" in outcome and outcome["died"] is not None \
                and not isinstance(outcome["died"], bool):
            errs.append("outcome.died must be boolean or unknown")
    return errs


def validate_corpus(path: str) -> dict:
    n, bad = 0, []
    with open(path, encoding="utf-8") as f:
        for ln, line in enumerate(f):
            if not line.strip():
                continue
            n += 1
            try:
                ep = json.loads(line)
            except json.JSONDecodeError:
                bad.append({"line": ln, "errors": ["invalid JSON"]})
                continue
            errs = validate_episode(ep)
            if errs:
                bad.append({"line": ln, "errors": errs})
    return {"episodes": n, "invalid": len(bad), "errors": bad[:10]}


_EVENT_ACTION = {"seed_raise": 5, "series_a": 5, "series_b": 5, "raise": 5,
                 "hire_spree": 3, "layoffs": 4, "pivot": 8,
                 "partnership": 7, "shutdown": 9, "price_change": 0,
                 "product_launch": 1, "acquisition": 2, "marketing_push": 6}


def record_to_episode(rec: dict, prev_cash: float = None) -> dict:
    """Convert an external company record into the trajectory schema.

    Action labels: explicit mapped events may be reported or inferred;
    uneventful months are heuristic labels and flagged params[3]=1. The
    importer rejects malformed values instead of letting NaN, bools or an
    unknown event masquerade as a trajectory."""
    if (not isinstance(rec, dict)
            or not isinstance(rec.get("months"), list)
            or not rec["months"]):
        raise ValueError("record requires a nonempty months list")
    if prev_cash is not None and not _finite_num(prev_cash):
        raise ValueError("prev_cash must be finite")
    if ("axes" in rec and (not isinstance(rec["axes"], dict)
                           or not _json_finite(rec["axes"]))):
        raise ValueError("axes must be a JSON-finite dict")
    if ("hidden" in rec and (not isinstance(rec["hidden"], dict)
                             or not _json_finite(rec["hidden"]))):
        raise ValueError("hidden must be a JSON-finite dict")
    for key in ("company", "sector", "provenance"):
        if key in rec and (not isinstance(rec[key], str) or not rec[key]):
            raise ValueError(f"{key} must be a nonempty string")
    if "approx" in rec and not isinstance(rec["approx"], bool):
        raise ValueError("approx must be boolean")
    if ("outcome" in rec and rec["outcome"] not in
            ("ipo", "acquired", "dead", "operating", "unknown")):
        raise ValueError("unsupported outcome")
    if ("exit_valuation" in rec and rec["exit_valuation"] is not None
            and not _finite_num(rec["exit_valuation"])):
        raise ValueError("exit valuation must be finite")

    def optional_num(m, key, default):
        if key not in m:
            return default
        value = m[key]
        if value is None and sec:
            return None
        if not _finite_num(value):
            raise ValueError(f"month {i}: {key} must be finite"
                             + (" or missing" if sec else ""))
        return float(value)

    def customers_value(m):
        if "customers" not in m:
            return None if sec else [0.0]
        value = m["customers"]
        if value is None and sec:
            return None
        if _finite_num(value):
            return [float(value)]
        if (isinstance(value, (list, tuple)) and value
                and all(_finite_num(v) for v in value)):
            return [float(v) for v in value]
        raise ValueError(f"month {i}: customers must be finite or missing")

    steps, prev, prev_month = [], None, None
    sec = rec.get("provenance") == "sec-edgar"
    cash_before = prev_cash
    for i, m in enumerate(rec["months"]):
        if not isinstance(m, dict):
            raise ValueError(f"month {i}: month must be a dict")
        month = m.get("month")
        if (isinstance(month, bool) or not isinstance(month, int)
                or month < 0 or (prev_month is not None
                                 and month <= prev_month)):
            raise ValueError(f"month {i}: month must increase from zero")
        prev_month = month
        if not _finite_num(m.get("cash")):
            raise ValueError(f"month {i}: cash must be finite")
        obs = {"cash": float(m["cash"]),
               "revenue": optional_num(m, "revenue", None if sec else 0.0),
               "burn": optional_num(m, "burn", None if sec else 0.0),
               "customers": customers_value(m),
               "share": optional_num(m, "share", None if sec else 0.0)}
        for key in ("valuation", "regime"):
            if key in m and m[key] is not None \
                    and not _finite_num(m[key]):
                raise ValueError(f"month {i}: {key} must be finite")
        for key in ("date", "known_at"):
            if m.get(key) is not None and not _date_text(m[key]):
                raise ValueError(f"month {i}: {key} must be an ISO date")
        if "facts" in m and not _facts_valid(m["facts"]):
            raise ValueError(f"month {i}: facts must contain JSON-finite provenance")
        if ("missing" in m
                and (not isinstance(m["missing"], list)
                     or not all(isinstance(x, str) and x
                                for x in m["missing"]))):
            raise ValueError(f"month {i}: missing must be a list of names")
        if ("event_inferred" in m
                and not isinstance(m["event_inferred"], bool)):
            raise ValueError(f"month {i}: event_inferred must be boolean")
        if "amount" in m:
            amount = m["amount"]
            if not _finite_num(amount) or amount < 0:
                raise ValueError(f"month {i}: amount must be finite and nonnegative")

        ev = m.get("event")
        if ev is not None:
            if not isinstance(ev, str) or ev not in _EVENT_ACTION:
                raise ValueError(f"month {i}: unsupported event")
            inferred = float(m.get("event_inferred", False))
            action = _EVENT_ACTION[ev]
            params = [min(1.0, float(m.get("amount", 0.3))), 0.2, 0,
                      inferred]
        else:
            action = 10                                   # WAIT default
            if not sec and prev and m.get("burn", 0) > prev.get("burn", 0) * 1.3:
                action = 3                                # HIRE guess
            elif not sec and prev and m.get("cash", 0) < prev.get("cash", 0) - \
                    prev.get("burn", 1) * 1.5:
                action = 6                                # SPEND guess
            params = [0.1, 0, 0, 1.0]                     # inferred flag
        reward = (obs["cash"] - cash_before) if cash_before is not None else 0.0
        if not math.isfinite(reward):
            raise ValueError(f"month {i}: reward must be finite")
        steps.append({"month": month, "obs": obs, "action": action,
                      "action_basis": "inferred" if params[3] else "reported_by_source",
                      "params": params, "reward": reward,
                      "gated": False, "val": m.get("valuation", None if sec else 0.0),
                      "regime": m.get("regime", None if sec else 1),
                      "death": None, "known_at": m.get("known_at"),
                      "facts": m.get("facts", {}),
                      "missing": m.get("missing", []),
                      "axes": rec.get("axes", {}),
                      "hidden": {}})
        prev, cash_before = m, obs["cash"]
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
    and at or before index t; outcomes are hidden. Steps lacking valid
    `known_at` provenance are dropped and counted, never silently kept."""
    import copy
    if isinstance(t, bool) or not isinstance(t, int) or t < 0:
        raise ValueError("t must be a nonnegative integer")
    if as_of is not None and not _date_text(as_of):
        raise ValueError("as_of must be an ISO date")
    if not isinstance(ep, dict) or not isinstance(ep.get("steps"), list):
        raise ValueError("episode requires a steps list")
    e = copy.deepcopy(ep)
    before = e["steps"][:t + 1]
    kept, malformed = [], 0
    for s in before:
        if as_of is None:
            kept.append(s)
            continue
        known_at = s.get("known_at") if isinstance(s, dict) else None
        if _date_text(known_at) and known_at <= as_of:
            kept.append(s)
        elif known_at is not None:
            malformed += 1
    e["steps"] = kept
    dropped = len(before) - len(kept)
    e["outcome"] = {"months": len(kept), "hidden": True}
    if dropped:
        e["outcome"]["dropped_no_provenance"] = dropped
    if malformed:
        e["outcome"]["malformed_known_at"] = malformed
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
