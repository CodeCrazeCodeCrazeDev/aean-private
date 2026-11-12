"""stage2-status-v1 -- where each work order stands against the
Stage-2 runbook. Read-only.

    PYTHONPATH=. python scripts/stage2_status.py \
        --marketplace data/marketplace

For every work order prints its state plus which manual-outcome
records exist (consent / delivery / outcome / reopen), whether the
outcome is settlement-ready, and what step is missing next. The
actual real-world steps remain the operator's — this only reads
the records they filed.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

_RUNBOOK_ORDER = ("consent", "delivery", "outcome")


def _load_json(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def status(mdir: str) -> dict:
    j = lambda n: os.path.join(mdir, n)  # noqa: E731
    wos = (_load_json(j("work_orders.json")).get("orders") or {})
    mos = (_load_json(j("manual_outcomes.json"))
           .get("records") or {})
    stl = (_load_json(j("settlements.json")).get("records") or {})
    out = []
    for wid, wo in sorted(wos.items()):
        kinds = {}
        for r in mos.values():
            if r.get("work_order_id") == wid:
                kinds[r["kind"]] = r
        outcome = kinds.get("outcome")
        settlement_ready = bool(
            outcome and outcome.get("settlement_ready"))
        settled = any(s.get("work_order_id") == wid
                      for s in stl.values())
        missing = [k for k in _RUNBOOK_ORDER if k not in kinds]
        if wo["state"] == "settled" or settled:
            nxt = "closed"
        elif settlement_ready:
            nxt = "settlement_candidate -> settled"
        elif missing:
            nxt = f"record_{missing[0]}"
        else:
            nxt = "awaiting operator outcome review"
        out.append({
            "work_order_id": wid,
            "package_id": wo.get("package_id"),
            "state": wo["state"],
            "records": sorted(kinds),
            "settlement_ready": settlement_ready,
            "settlement_recommended": settled,
            "next_step": nxt,
        })
    return {"marketplace": mdir, "work_orders": out,
            "packages": len(_load_json(j("packages.json"))
                            .get("catalog", {}))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--marketplace", default="data/marketplace")
    args = ap.parse_args(argv)
    print(json.dumps(status(args.marketplace), indent=1,
                     default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
