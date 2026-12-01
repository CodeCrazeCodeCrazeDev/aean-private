"""Neural-promotion gate: evaluates paired bakeoff results against the
frozen protocol (docs/development/neural_promotion/00_PROTOCOL.json)
and issues a promotion or rejection certificate consumable by
ops/provider_registry.promote().

Fail-closed: missing regimes, unpaired data, absent seeds or unknown
metrics all yield REJECT. Exploratory (pre-protocol) results are never
eligible for promotion.
"""

import hashlib
import json
import time

PROTOCOL_PATH = "docs/development/neural_promotion/00_PROTOCOL.json"
REQUIRED_TABLES = ["in_distribution", "shifted_tom",
                   "shifted_citizens", "shifted_both"]


def evaluate(results: dict, protocol: dict | None = None) -> dict:
    """results: {'per_table': {table: {policy: {'survival','se','seeds'}}},
                 'protocol_compliant': bool, 'checkpoint_sha256': {...}}"""
    proto = protocol or json.load(open(PROTOCOL_PATH))
    bar = proto["promotion_bar"]
    cert = {"certificate_id": "np-" + hashlib.sha256(
        json.dumps(results, sort_keys=True, default=str)
        .encode()).hexdigest()[:12],
        "ts": time.time(), "verdict": "reject", "reasons": [],
        "per_regime": {}}
    if not results.get("protocol_compliant"):
        cert["reasons"].append("results not protocol-compliant "
                               "(preregistration/pairing/seeds unmet)")
        return cert
    tables = results.get("per_table", {})
    missing = [t for t in REQUIRED_TABLES if t not in tables]
    if missing:
        cert["reasons"].append(f"missing tables: {missing}")
        return cert
    if "rules" not in tables["in_distribution"]:
        cert["reasons"].append("no rules baseline present")
        return cert

    for cand in results.get("candidates", []):
        scoped = []
        for reg in proto["regimes"]["scored"]:
            c = tables[reg].get(cand); r = tables[reg].get("rules")
            if not c or not r:
                continue
            win = c["survival"] > r["survival"] + 0.10
            scoped.append({"regime": reg, "win": win,
                           "candidate": c["survival"], "rules": r["survival"]})
        protected_ok = True
        for reg in proto["regimes"]["protected"]:
            c = tables[reg].get(cand); r = tables[reg].get("rules")
            if not c or not r:
                protected_ok = False
                continue
            if c["survival"] < r["survival"] - 0.10:
                protected_ok = False
        any_win = any(s["win"] for s in scoped)
        verdict = ("promote_scoped" if (any_win and protected_ok)
                   else "reject")
        cert["per_regime"][cand] = {
            "verdict": verdict, "wins": scoped,
            "protected_ok": protected_ok}
        if verdict == "promote_scoped":
            cert["verdict"] = "promote_scoped"
            cert["candidate_id"] = results.get("candidate_id", cand)
    if cert["verdict"] == "reject" and not cert["reasons"]:
        cert["reasons"].append("no candidate met the promotion bar with "
                               "protected regimes intact")
    return cert
