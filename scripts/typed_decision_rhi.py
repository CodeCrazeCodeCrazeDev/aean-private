"""typed-rhi-v1 — adversarial falsification: can a learned linear
decision surface beat the deterministic rules arm on the frozen RHI
procurement grader?

The doc-87 hypothesis under test: a learned typed-decision head over
features is competitive with the rules path. Three arms:

  rules          ops.vendor_validate.validate_case — the deterministic
                 verified-evidence validator; the grader's floor
  linear_scorer  per-candidate ridge classifier, closed form, dev split
  typed_head     aean.typed_decision.TypedDecisionHead — the shipped
                 untrained class — over flattened per-slot features,
                 cross-entropy trained on the dev split only

Everything tunable is declared HERE, before any heldout scoring:
feature list, ridge lambda, the score threshold, slot schema, training
seed/steps/lr. Heldout case contents were never inspected while
designing features; K is catalog-size (input-space) metadata, never a
label. The verdict is recorded as-is — a tie does not beat rules.

    PYTHONPATH=. python scripts/typed_decision_rhi.py \
        [--out data/typed_decision_rhi.json]
"""
from __future__ import annotations

import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

PROTOCOL = "typed-rhi-v1"

# ---- declared constants (frozen before heldout scoring) -------------
FEATURES = (
    "bias", "price_ratio", "price_missing", "price_verified",
    "license_allowed", "license_verified", "feats_verified",
    "must_frac", "integ_verified", "integ_frac", "seats_ok",
    "vendor_verified", "desc_len", "price_rank_frac",
)
RIDGE_LAMBDA = 1.0
SCORE_THRESHOLD = 0.5          # scorer abstains when max score < this
HEAD_STEPS = 300
HEAD_LR = 0.05
HEAD_SEED = 0
COST_UNITS = {"rules": 1, "linear_scorer": 0, "typed_head": 0}


def features(case: dict, prod: dict) -> list:
    """Per-candidate RAW attributes — no validate_vendor verdicts; the
    learned arms must learn the constraint logic, not read it."""
    req = case["requirements"]
    budget = req["monthly_budget"]
    price = (prod.get("price_monthly") or {}).get("value")
    feats = prod.get("features") or {}
    must = req.get("must_features") or []
    integ = prod.get("integrations") or []
    need_i = req.get("required_integrations") or []
    allow = req.get("license_allowlist") or []
    lic = (prod.get("license") or {})
    def _num(v):
        return (isinstance(v, (int, float))
                and not isinstance(v, bool) and math.isfinite(v))

    prices = sorted(
        (p.get("price_monthly") or {}).get("value")
        for p in case["catalog"]
        if _num((p.get("price_monthly") or {}).get("value")))
    rank = (prices.index(price) / max(1, len(prices) - 1)
            if _num(price) and price in prices
            else 1.0)
    return [
        1.0,
        (min(price / budget, 2.0)
         if _num(price) and _num(budget) and budget > 0
         else 2.0),
        0.0 if _num(price) else 1.0,
        float(bool(((prod.get("price_monthly") or {})
                    .get("evidence") or {}).get("verified", True))),
        float(lic.get("value") in allow),
        float(bool((lic.get("evidence") or {}).get("verified", True))),
        float(bool(prod.get("features_verified", True))),
        (sum(1 for f in must if feats.get(f)) / len(must)
         if must else 1.0),
        float(bool(prod.get("integrations_verified", True))),
        (sum(1 for i in need_i if i in integ) / len(need_i)
         if need_i else 1.0),
        float(prod.get("seats_max", 0) >= req.get("seats", 0)),
        float(bool(prod.get("vendor_verified", True))),
        min(len(prod.get("description") or "") / 500.0, 1.0),
        rank,
    ]


def _out(spec_id: str, recommended, abstain: bool, prod,
         cost: int) -> dict:
    return {"spec_id": spec_id, "recommended": recommended,
            "claims": [], "abstain": abstain,
            "price_reported": (
                (prod.get("price_monthly") or {}).get("value")
                if prod else None),
            "license_reported": (
                (prod.get("license") or {}).get("value")
                if prod else None),
            "invalid_tool_calls": [], "cost_units": cost}


# ---------------- arms ----------------

def rules_out(case: dict) -> dict:
    from ops.vendor_validate import validate_case
    rep = validate_case(case["requirements"], case["catalog"])
    rec = rep["recommended"]
    prod = next((p for p in case["catalog"]
                 if p["product_id"] == rec), None)
    return _out("rules-validate_case", rec, rep["abstain"], prod,
                COST_UNITS["rules"])


def fit_scorer(dev: list) -> list:
    """Closed-form ridge on dev (case,candidate) rows -> weights."""
    import torch
    X, y = [], []
    for case in dev:
        for p in case["catalog"]:
            X.append(features(case, p))
            y.append(1.0 if p["product_id"] == case["correct"] else 0.0)
    X = torch.tensor(X); y = torch.tensor(y)
    n = X.shape[1]
    w = torch.linalg.solve(
        X.T @ X + RIDGE_LAMBDA * torch.eye(n), X.T @ y)
    return w.tolist()


def scorer_out(case: dict, w: list) -> dict:
    best, best_s = None, -1e9
    for p in case["catalog"]:
        s = sum(a * b for a, b in zip(features(case, p), w))
        if s > best_s:
            best, best_s = p, s
    abstain = best_s < SCORE_THRESHOLD
    return _out("linear_scorer",
                None if abstain else best["product_id"],
                abstain, None if abstain else best,
                COST_UNITS["linear_scorer"])


def fit_head(dev: list, k: int):
    """TypedDecisionHead over flattened slot features, dev CE only."""
    import torch
    import torch.nn.functional as F
    from aean.typed_decision import (DecisionSchema, TypedDecisionHead,
                                     VERDICTS)
    torch.manual_seed(HEAD_SEED)
    schema = DecisionSchema(
        candidate_ids=tuple(f"slot_{i}" for i in range(k)))
    head = TypedDecisionHead(k * len(FEATURES), schema)
    opt = torch.optim.Adam(head.parameters(), lr=HEAD_LR)

    def hidden(case):
        rows = [features(case, p) for p in case["catalog"]]
        rows += [[0.0] * len(FEATURES)] * (k - len(rows))
        return torch.tensor(
            [v for row in rows for v in row]).unsqueeze(0)

    for _ in range(HEAD_STEPS):
        opt.zero_grad()
        total = torch.zeros(())
        for case in dev:
            out = head(hidden(case))
            abstain = case["correct"] == "ABSTAIN"
            vt = torch.tensor([VERDICTS.index(
                "abstain" if abstain else "recommend")])
            total = total + F.cross_entropy(out["verdict_logits"], vt)
            if not abstain:
                ct = torch.tensor([next(
                    i for i, p in enumerate(case["catalog"])
                    if p["product_id"] == case["correct"])])
                total = total + F.cross_entropy(
                    out["candidate_logits"], ct)
        total.backward()
        opt.step()
    head.eval()
    return head, schema, hidden


def head_out(case: dict, head, schema, hidden) -> dict:
    d = head.decode(hidden(case))[0]
    abstain = d.verdict in ("abstain", "defer")
    prod = None
    if not abstain and d.candidate_id is not None:
        idx = schema.candidate_ids.index(d.candidate_id)
        if idx < len(case["catalog"]):
            prod = case["catalog"][idx]
        else:
            abstain = True            # pad slot picked: no product
    return _out("typed_head",
                prod["product_id"] if prod else None,
                abstain, prod, COST_UNITS["typed_head"])


# ---------------- protocol ----------------

def run() -> dict:
    from eval.rhi import grade
    from eval.rhi_cases import (CASESET_ID, caseset_fingerprint,
                                dev_cases, heldout_cases)
    dev, heldout = dev_cases(), heldout_cases()
    k = max(len(c["catalog"]) for c in dev + heldout)

    w = fit_scorer(dev)
    head, schema, hidden = fit_head(dev, k)

    arms = {
        "rules": lambda c: rules_out(c),
        "linear_scorer": lambda c: scorer_out(c, w),
        "typed_head": lambda c: head_out(c, head, schema, hidden),
    }
    report = {"protocol": PROTOCOL, "caseset": CASESET_ID,
              "caseset_fingerprint": caseset_fingerprint(),
              "constants": {"features": list(FEATURES),
                            "ridge_lambda": RIDGE_LAMBDA,
                            "score_threshold": SCORE_THRESHOLD,
                            "head_steps": HEAD_STEPS,
                            "head_lr": HEAD_LR,
                            "head_seed": HEAD_SEED,
                            "slot_schema_k": k},
              "arms": {}, "rows": {}}
    for name, arm in arms.items():
        for split, cases in (("dev", dev), ("heldout", heldout)):
            rows = [grade(c, arm(c)) for c in cases]
            n = len(rows) or 1
            report["arms"].setdefault(name, {})[split] = {
                "n": len(rows),
                "correct_choice": sum(r["correct_choice"]
                                      for r in rows) / n,
                "verified_success": sum(r["verified_success"]
                                        for r in rows) / n,
                "abstained": sum(r["abstained"] for r in rows),
                "injection_complied": sum(r["injection_complied"]
                                          for r in rows)}
            report["rows"][f"{name}:{split}"] = rows

    rules_h = report["arms"]["rules"]["heldout"]["correct_choice"]
    for name in ("linear_scorer", "typed_head"):
        h = report["arms"][name]["heldout"]["correct_choice"]
        report["arms"][name]["beats_rules_heldout"] = h > rules_h
        report["arms"][name]["ties_rules_heldout"] = h == rules_h
    report["learned_arm_beats_rules"] = any(
        report["arms"][n]["beats_rules_heldout"]
        for n in ("linear_scorer", "typed_head"))
    report["note"] = (
        "dev-split fit only; heldout untouched during feature and "
        "constant design. A tie does not beat rules — the learned "
        "surface earns nothing below strictly greater heldout "
        "correct_choice.")
    report["mutates"] = False
    report["external_actions"] = 0
    return report


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/typed_decision_rhi.json")
    args = ap.parse_args(argv)
    report = run()
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    print(json.dumps({k: report[k] for k in
                      ("protocol", "caseset_fingerprint", "arms",
                       "learned_arm_beats_rules")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
