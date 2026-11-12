"""onboarding-status-v1 — per-expert marketplace onboarding rollup.

Spec: docs/37_ONBOARDING_STATUS_V1.md. Derives, never records: for
every `expert_id` present in the package catalog (optionally joined
with the org directory), reports which lifecycle stage each expert's
packages have reached and what blocks progression. Read-only,
advisory-only — onboarding itself stays the operator's job.
"""
from __future__ import annotations

import time
from typing import Any

CONTRACT = "onboarding-status-v1"

# furthest-reached ordering for "best stage" per expert
_STAGE_ORDER = ("draft", "structurally_valid", "evidence_qualified",
                "operator_review", "listed")
_TERMINAL_BAD = ("rejected", "suspended", "retired")


def _stage_rank(state: str) -> int:
    if state in _STAGE_ORDER:
        return _STAGE_ORDER.index(state)
    return -1  # terminal/unknown states rank below draft


def onboarding_status(packages=None, orgs=None) -> dict[str, Any]:
    """Per-expert onboarding rollup across bound registries.

    packages: PackageRegistry (entries carry expert_id + state).
    orgs: OrgDirectory (member aliases joined by exact match to
    expert_id — a hint, never an identity proof).
    """
    experts: dict[str, dict] = {}
    sources = {"packages": packages is not None,
               "orgs": orgs is not None}

    if packages is not None:
        for e in packages.list():
            pkg = e.get("package") or e
            expert = pkg.get("expert_id") or "(unassigned)"
            rec = experts.setdefault(expert, {
                "expert_id": expert, "packages_total": 0,
                "by_state": {}, "listed": 0, "stale_listed": 0,
                "furthest_stage": None, "orgs": []})
            rec["packages_total"] += 1
            st = e["state"]
            rec["by_state"][st] = rec["by_state"].get(st, 0) + 1
            if st == "listed":
                rec["listed"] += 1
                try:
                    sl = packages.staleness(pkg["package_id"],
                                            pkg.get("version", 1))
                    if sl.get("bound") and sl.get("stale"):
                        rec["stale_listed"] += 1
                except Exception:  # noqa: BLE001 — count, don't hide
                    rec["stale_listed"] += 1
            rank = _stage_rank(st)
            cur = _stage_rank(rec["furthest_stage"] or "")
            if rank > cur or rec["furthest_stage"] is None:
                rec["furthest_stage"] = st

    if orgs is not None:
        for org in orgs.list():
            for alias in org["members"]:
                if alias in experts:
                    experts[alias]["orgs"].append(org["org_id"])

    # deterministic ordering: most packages first, then expert_id
    rows = sorted(experts.values(),
                  key=lambda r: (-r["packages_total"],
                                 r["expert_id"]))
    for r in rows:
        r["orgs"] = sorted(set(r["orgs"]))
        # blockers: simple derived hints, not decisions
        blockers = []
        if r["packages_total"] == 0:
            blockers.append("no_packages")
        if r["listed"] == 0 and r["packages_total"] > 0:
            blockers.append("nothing_listed")
        if r["stale_listed"]:
            blockers.append("stale_evidence_on_listed")
        r["blockers"] = blockers

    return {"contract": CONTRACT, "generated_at": time.time(),
            "sources": sources, "experts": rows,
            "experts_total": len(rows),
            "advisory_only": True, "mutates": False,
            "authorizes": False}
