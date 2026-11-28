"""marketplace-bridge-v1 — the entrepreneur's path into the approval
queue.

founder_tick / agent_loop PROPOSE; the operator APPROVES; approval_exec
EXECUTES. This module is the seam:

- propose_quote / propose_quote_accept  — file approval requests
  (cognition side; nothing mutates a registry here)
- quote_issue_exec / quote_accept_exec  — provider functions dispatched
  by scripts/approval_exec.py after approval (execution side)
- scan_for_proposals                    — deterministic opportunity
  scan emitting founder_tick-shaped cards (listed package x known
  customer with no live quote)

Nothing in this module executes a registry mutation without an
approved pending item — proposals are requests, not actions. The
executors re-validate at execute time: a package whose claims went
stale between proposal and approval fails closed inside
QuoteRegistry.issue, exactly like a direct call.
"""
from __future__ import annotations

import os

from .approvals import Approvals  # noqa: F401  (type clarity)
from .authorization import AuthorizationLedger
from .claim_graph import ClaimStore
from .disputes import DisputeRegistry  # noqa: F401
from .manual_outcome import ManualOutcomeStore  # noqa: F401
from .package_registry import PackageRegistry
from .quotes import QuoteRegistry
from .work_orders import WorkOrderRegistry

_MARKETPLACE_FILES = ("claims.json", "packages.json", "quotes.json",
                      "work_orders.json", "disputes.json",
                      "manual_outcomes.json", "settlements.json")

_QUOTE_FIELDS = ("package_id", "customer", "goal",
                 "acceptance_criteria", "deadline", "idempotency_key")
_QUOTE_OPTIONAL = ("version", "valid_days", "tenant", "venture_id")


def _world(marketplace_dir: str, db_path: str | None = None):
    """Load (or create path-bound) the marketplace registries, claims
    first so package freshness is enforced. Returns
    (op, claims, packages, work_orders, quotes, disputes,
    manual, settlements)."""
    from ops import Operator
    from ops.disputes import DisputeRegistry
    from ops.manual_outcome import ManualOutcomeStore
    from ops.settlement import SettlementLedger

    os.makedirs(marketplace_dir, exist_ok=True)
    op = Operator(db_path) if db_path else None
    auth = AuthorizationLedger(op) if op is not None else None

    def _j(name):
        return os.path.join(marketplace_dir, name)

    claims = (ClaimStore.load(_j("claims.json"), op=op)
              if os.path.exists(_j("claims.json"))
              else ClaimStore(_j("claims.json"), op=op))
    pkgs = (PackageRegistry.load(_j("packages.json"), claims=claims,
                                 op=op)
            if os.path.exists(_j("packages.json"))
            else PackageRegistry(_j("packages.json"), claims=claims,
                                 op=op))
    wos = (WorkOrderRegistry.load(_j("work_orders.json"), op=op,
                                  packages=pkgs, auth=auth)
           if os.path.exists(_j("work_orders.json"))
           else WorkOrderRegistry(_j("work_orders.json"), op=op,
                                  packages=pkgs, auth=auth))
    quotes = (QuoteRegistry.load(_j("quotes.json"), packages=pkgs,
                                 work_orders=wos, op=op)
              if os.path.exists(_j("quotes.json"))
              else QuoteRegistry(_j("quotes.json"), packages=pkgs,
                                 work_orders=wos, op=op))
    disp = (DisputeRegistry.load(_j("disputes.json"),
                                 work_orders=wos, op=op)
            if os.path.exists(_j("disputes.json"))
            else DisputeRegistry(_j("disputes.json"),
                                 work_orders=wos, op=op))
    mo = (ManualOutcomeStore.load(_j("manual_outcomes.json"),
                                  work_orders=wos, op=op)
          if os.path.exists(_j("manual_outcomes.json"))
          else ManualOutcomeStore(_j("manual_outcomes.json"),
                                  work_orders=wos, op=op))
    stl = (SettlementLedger.load(_j("settlements.json"),
                                 work_orders=wos, op=op)
           if os.path.exists(_j("settlements.json"))
           else SettlementLedger(_j("settlements.json"),
                                 work_orders=wos, op=op))
    return op, claims, pkgs, wos, quotes, disp, mo, stl


# ---------- proposal side (cognition proposes) ----------

def propose_quote(appr: Approvals, venture_id: int, fields: dict,
                  *, requested_by: str = "founder_tick",
                  marketplace_dir: str = "data/marketplace",
                  db_path: str | None = None) -> int:
    """File a quote_issue approval request. Preflights that the package
    is purchasable right now (listed + claim-fresh) so obviously dead
    proposals never reach the operator's queue; the executor
    re-validates at execute time regardless."""
    missing = [k for k in _QUOTE_FIELDS if not fields.get(k)]
    if missing:
        raise ValueError(f"quote fields missing: {missing}")
    op, _, pkgs, _, _, _, _, _ = _world(marketplace_dir, db_path)
    try:
        if pkgs.purchasable(fields["package_id"],
                            fields.get("version")) is None:
            raise ValueError(
                f"package {fields['package_id']!r} is not purchasable "
                "(not listed or evidence invalidated)")
        payload = {k: fields[k] for k in _QUOTE_FIELDS
                   if k in fields}
        payload.update({k: fields[k] for k in _QUOTE_OPTIONAL
                        if k in fields})
        return appr.request(venture_id, "quote_issue", payload,
                            requested_by)
    finally:
        _close(op)


def propose_quote_accept(appr: Approvals, venture_id: int,
                         quote_id: str, *,
                         requested_by: str = "founder_tick",
                         marketplace_dir: str = "data/marketplace",
                         db_path: str | None = None) -> int:
    """File a quote_accept approval request — approval creates the
    pinned work order via QuoteRegistry.accept."""
    op, _, _, _, quotes, _, _, _ = _world(marketplace_dir, db_path)
    try:
        q = quotes.get(quote_id)
        if q is None or q["status"] != "issued":
            raise ValueError(
                f"quote {quote_id!r} missing or not issued "
                f"(status={q and q['status']})")
        return appr.request(venture_id, "quote_accept",
                            {"quote_id": quote_id}, requested_by)
    finally:
        _close(op)


def pending_marketplace(appr: Approvals,
                        venture_id: int | None = None) -> list[dict]:
    """Pending approval items of the marketplace kinds — the queue
    view agent_loop / the cockpit can poll."""
    return [i for i in appr.pending(venture_id)
            if i["kind"] in ("quote_issue", "quote_accept")]


def scan_for_proposals(packages: PackageRegistry,
                       quotes: QuoteRegistry,
                       customers: list[str]) -> list[dict]:
    """Deterministic opportunity scan: every listed package x every
    known customer alias with no live (issued/accepted) quote yields a
    founder_tick-shaped proposal card. Pure function — filing is
    propose_quote's job, deciding is the operator's."""
    live = set()
    for st in ("issued", "accepted"):
        for q in quotes.list(st):
            live.add((q["package_id"], q["customer"]))
    cards = []
    for pkg in packages.list("listed"):
        for cust in customers:
            if (pkg["package_id"], cust) in live:
                continue
            cards.append({
                "kind": "marketplace_proposal", "priority": 2,
                "title": f"quote {pkg['package_id']} -> {cust}",
                "detail": (f"listed package v{pkg['version']} has no "
                           f"live quote for {cust}; price "
                           f"{pkg.get('price')} {pkg.get('currency')}"),
                "package_id": pkg["package_id"],
                "package_version": pkg["version"],
                "customer": cust,
                "proposed_kind": "quote_issue"})
    return cards


def _quote_fields(pkgs, card: dict) -> dict:
    """Map a proposal card to quote_issue payload fields — package
    terms become goal/criteria/deadline; the idempotency key is
    deterministic so retries collapse."""
    pkg = pkgs.get(card["package_id"],
                   card.get("package_version")) or {}
    return {
        "package_id": card["package_id"],
        "version": card.get("package_version"),
        "customer": card["customer"],
        "goal": pkg.get("promised_outcome")
                or f"deliver {card['package_id']}",
        "acceptance_criteria": pkg.get("target")
                               or pkg.get("promised_outcome")
                               or "delivered per package terms",
        "deadline": pkg.get("deadline") or "14 days",
        "idempotency_key":
            f"mktq-{card['package_id']}-v{card.get('package_version')}"
            f"-{card['customer']}",
    }


def marketplace_candidates(packages: PackageRegistry,
                           quotes: QuoteRegistry,
                           customers: list[str],
                           **score_overrides) -> list[dict]:
    """agent_loop-ready candidates: each proposal card plus the
    explicit [EST] score fields score_action() consumes. Proposing a
    quote is cheap, reversible (approvals gate everything) and low
    risk; domain='marketplace' lets the self-model's calibration
    penalty apply once real marketplace predictions exist."""
    defaults = {"goal_progress": 0.2, "info_gain": 0.1,
                "option_value": 0.1, "learning_value": 0.1,
                "cost": 0.0, "risk": 0.05, "irreversibility": 0.0}
    defaults.update(score_overrides)
    return [{**c, "domain": "marketplace",
             "action": "file_quote_proposal", **defaults}
            for c in scan_for_proposals(packages, quotes, customers)]


def tick_marketplace(appr: Approvals, venture_id: int,
                     customers: list[str], *,
                     requested_by: str = "founder_tick",
                     marketplace_dir: str = "data/marketplace",
                     db_path: str | None = None,
                     max_new: int = 10) -> dict:
    """One proactive entrepreneur pass: scan listed packages x known
    customers for quote gaps and file quote_issue approval requests.
    Idempotent — approvals.request collapses identical pending requests
    and scan_for_proposals suppresses live quotes, so repeated ticks
    never spam the queue. The only effect is pending_items rows; nothing
    reaches a provider without operator approval + approval_exec."""
    op, _, pkgs, _, quotes, _, _, _ = _world(marketplace_dir, db_path)
    try:
        cards = scan_for_proposals(pkgs, quotes, customers)
        filed, failed = [], []
        for c in cards[:max_new]:
            fields = _quote_fields(pkgs, c)
            try:
                item = propose_quote(appr, venture_id, fields,
                                     requested_by=requested_by,
                                     marketplace_dir=marketplace_dir,
                                     db_path=db_path)
                filed.append({"item": item,
                              "package_id": c["package_id"],
                              "customer": c["customer"]})
            except Exception as e:  # noqa: BLE001 — one bad card must
                # not kill the tick
                failed.append({"card": c, "error": str(e)[:200]})
        return {"scanned": len(cards), "filed": filed,
                "failed": failed,
                "capped": max(0, len(cards) - max_new)}
    finally:
        _close(op)


# ---------- execution side (operator approved -> executor runs) ----------

def _close(op):
    if op is not None:
        try:
            op.db.close()
        except Exception:
            pass


def quote_issue_exec(payload: dict, ctx: dict) -> dict:
    """approval_exec provider for kind 'quote_issue'. Re-loads the
    world fresh — whatever is listed/valid NOW is what gets quoted."""
    mdir = ctx.get("marketplace_dir", "data/marketplace")
    op, _, _, _, quotes, _, _, _ = _world(mdir, ctx.get("kernel_db"))
    try:
        fields = {k: payload[k] for k in _QUOTE_FIELDS if k in payload}
        fields.update({k: payload[k] for k in _QUOTE_OPTIONAL
                       if k in payload})
        res = quotes.issue(fields.pop("package_id"), **fields)
        q = res["quote"]
        return {"quote_id": q["quote_id"], "status": q["status"],
                "amount": q["amount"], "currency": q["currency"],
                "replayed": res["replayed"]}
    finally:
        _close(op)


def quote_accept_exec(payload: dict, ctx: dict) -> dict:
    """approval_exec provider for kind 'quote_accept'. Creates the
    pinned work order — that IS the work-order proposal executed."""
    mdir = ctx.get("marketplace_dir", "data/marketplace")
    op, _, _, _, quotes, _, _, _ = _world(mdir, ctx.get("kernel_db"))
    try:
        q = quotes.accept(payload["quote_id"])
        return {"quote_id": q["quote_id"],
                "work_order_id": q["work_order_id"],
                "status": q["status"]}
    finally:
        _close(op)
