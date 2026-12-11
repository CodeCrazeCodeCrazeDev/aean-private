"""package-reputation-v1 — receipt-derived per-package counters.

Spec: docs/31_PACKAGE_REPUTATION_V1.md. Aggregates what the operator
recorded — work orders, verified/unverified outcomes, complaints,
disputes, reopen requests — into per-package counts.

Per docs/23_CAPABILITY_GAP.md this is deliberately a COUNTER, not a
reputation: with no real outcomes at scale it reports observed receipt
counts with `calibrated: false` and no score. It never infers quality,
never ranks, and never touches money or providers. The
`verified_observed_outcomes` field is the same count
`ops/package_search.py` accepts as `outcome_counts`.
"""
from __future__ import annotations

import time
from typing import Any

CONTRACT = "package-reputation-v1"


def _bump(table: dict, key: str, n: int = 1) -> None:
    table[key] = table.get(key, 0) + n


def _empty_stats() -> dict[str, Any]:
    return {
        "listed": None,
        "work_orders_total": None,
        "work_order_states": None,
        "outcomes_total": None,
        "outcomes_by_verification": None,
        "verified_observed_outcomes": None,
        "complaints_total": None,
        "owner_minutes_total": None,
        "latest_outcome_observed_at": None,
        "reopens_total": None,
        "disputes_open": None,
        "disputes_resolved": None,
        "dispute_resolutions": None,
        "distinct_customers": None,
        "distinct_outcome_evidence_ids": None,
        "receipts_seen": False,
    }


def reputation(packages=None, work_orders=None, outcomes=None,
               disputes=None) -> dict[str, Any]:
    """Aggregate recorded receipts per package.

    All arguments optional; a missing store leaves its dimensions
    None ('unmeasured'), never zero — zero means the store was read
    and held no records for that package.
    """
    stats: dict[str, dict[str, Any]] = {}

    def entry(pid: str) -> dict[str, Any]:
        return stats.setdefault(pid, _empty_stats())

    # catalog states (optional context, not a receipt)
    if packages is not None:
        for e in packages.list():
            s = entry(e["package_id"])
            s["listed"] = e["state"] == "listed"
            s["catalog_state"] = e["state"]
            s["latest_version"] = e["version"]

    # work orders -> package map + per-state counts
    wo_package: dict[str, str] = {}
    wo_customer: dict[str, Any] = {}
    if work_orders is not None:
        for wo in work_orders.list():
            pid = wo["package_id"]
            wo_package[wo["work_order_id"]] = pid
            wo_customer[wo["work_order_id"]] = wo.get("customer")
            s = entry(pid)
            s["receipts_seen"] = True
            s["work_orders_total"] = (s["work_orders_total"] or 0) + 1
            states = s["work_order_states"]
            if states is None:
                states = s["work_order_states"] = {}
            _bump(states, wo["state"])

    unmapped = {"disputes": 0, "reopens": 0}
    customers_by_pid: dict[str, set] = {}
    evidence_by_pid: dict[str, set] = {}

    # outcomes carry package_id directly — no work-order join needed
    if outcomes is not None:
        for rec in outcomes.list(kind="outcome"):
            out = rec.get("outcome") or {}
            pid = out.get("package_id")
            if not pid:
                continue
            s = entry(pid)
            s["receipts_seen"] = True
            for eid in (out.get("evidence_ids") or []):
                if eid:
                    evidence_by_pid.setdefault(pid, set()).add(str(eid))
            customer = wo_customer.get(rec.get("work_order_id"))
            if customer:
                customers_by_pid.setdefault(pid, set()).add(str(customer))
            s["outcomes_total"] = (s["outcomes_total"] or 0) + 1
            ver = out.get("verification_status") or "unknown"
            by_ver = s["outcomes_by_verification"]
            if by_ver is None:
                by_ver = s["outcomes_by_verification"] = {}
            _bump(by_ver, ver)
            if ver == "verified_observed":
                s["verified_observed_outcomes"] = \
                    (s["verified_observed_outcomes"] or 0) + 1
            try:
                s["complaints_total"] = \
                    (s["complaints_total"] or 0) + int(
                        out.get("complaints") or 0)
            except (TypeError, ValueError):
                pass
            try:
                s["owner_minutes_total"] = round(
                    (s["owner_minutes_total"] or 0) + float(
                        out.get("owner_minutes") or 0), 4)
            except (TypeError, ValueError):
                pass
            observed = out.get("observed_at")
            if isinstance(observed, str) and (
                    s["latest_outcome_observed_at"] is None
                    or observed > s["latest_outcome_observed_at"]):
                s["latest_outcome_observed_at"] = observed

        for rec in outcomes.list(kind="reopen"):
            pid = wo_package.get(rec.get("work_order_id"))
            if pid is None:
                unmapped["reopens"] += 1
                continue
            s = entry(pid)
            s["receipts_seen"] = True
            s["reopens_total"] = (s["reopens_total"] or 0) + 1

    if disputes is not None:
        for d in disputes.list():
            pid = wo_package.get(d.get("work_order_id"))
            if pid is None:
                unmapped["disputes"] += 1
                continue
            s = entry(pid)
            s["receipts_seen"] = True
            if d["status"] == "open":
                s["disputes_open"] = (s["disputes_open"] or 0) + 1
            else:
                s["disputes_resolved"] = \
                    (s["disputes_resolved"] or 0) + 1
                res = (d.get("resolution") or {}).get("resolution")
                if res:
                    rsl = s["dispute_resolutions"]
                    if rsl is None:
                        rsl = s["dispute_resolutions"] = {}
                    _bump(rsl, res)

    # Normalize: a bound store that held no records for a package is
    # an honest ZERO, not "unmeasured". Unbound stores keep None.
    zero_fill = {
        "work_orders": ("work_orders_total", "work_order_states"),
        "outcomes": ("outcomes_total", "outcomes_by_verification",
                     "verified_observed_outcomes", "complaints_total",
                     "owner_minutes_total", "reopens_total"),
        "disputes": ("disputes_open", "disputes_resolved",
                     "dispute_resolutions"),
    }
    bound = {"work_orders": work_orders is not None,
             "outcomes": outcomes is not None,
             "disputes": disputes is not None}
    for s in stats.values():
        for store, fields in zero_fill.items():
            if not bound[store]:
                continue
            for f in fields:
                if s[f] is None:
                    s[f] = {} if f.endswith(("states",
                                             "verification",
                                             "resolutions")) else 0
    for pid, s in stats.items():
        s["distinct_outcome_evidence_ids"] = (
            len(evidence_by_pid.get(pid, set())) if bound["outcomes"]
            else None)
        s["distinct_customers"] = (
            len(customers_by_pid.get(pid, set()))
            if bound["work_orders"] and bound["outcomes"] else None)

    return {
        "contract": CONTRACT,
        "generated_at": time.time(),
        "packages": {pid: stats[pid] for pid in sorted(stats)},
        "unmapped_records": unmapped,
        "basis": "operator_recorded_receipts",
        "calibrated": False,
        "is_score": False,
        "note": ("receipt counts only — not a calibrated reputation "
                 "score; absent stores report unmeasured (null), "
                 "never zero"),
    }
