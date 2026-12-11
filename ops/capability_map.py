"""Multidimensional capability map — measured layer over the declared
entrepreneur-capability catalog.

The catalog (ops/entrepreneur_capabilities.py) declares 20 founder
capabilities and a coverage class per capability, but every entry's
real_ability is 'unmeasured': nothing was computing the measured
evidence layer. This module closes that gap:

- scan(): read-only. For each catalog capability, attribute REAL rows
  from the venture JSONL ledgers and kernel tables via a frozen,
  declared EVIDENCE_MAP, then place the capability on an evidence
  ladder:

      0 no_evidence      no attributable rows at all
      1 draft_activity   attributable rows exist but all draft basis
      2 real_evidence    >=1 attributable real-basis row
      3 real_reviewed    + an approved review exists in a venture that
                         produced attributable rows
      4 outcome_measured + an attributable result/outcomes row with
                         real basis

  A level is an EVIDENCE state, not an ability claim — level 4 still
  does not establish real_ability (that needs the declared
  required_field_evidence plus independent assessment).

- file_intake(): the self-taught intake. For every capability below
  TARGET_LEVEL it opens a capability_gaps row (mechanism diagnosed),
  and drafts improvement_candidates (status 'proposed') for the top
  gaps. Candidates are DRAFTS — SelfImproveLoop still requires a
  locked eval contract, an experiment, a delta report, a decide(),
  and promotion; this module cannot execute or promote anything.

Evidence basis: only REAL_BASIS rows count as evidence. Draft,
simulated, synthetic, proxy and counterfactual rows are counted
separately as produced_n (activity, not evidence) — per the brief's
observed/reported/inferred/simulated/proxy/missing discipline.
"""
from __future__ import annotations

import ast
import sqlite3
import time
from pathlib import Path

from . import ledger_read

PROTOCOL = "capability-map-v1"

# Basis values that count as real recorded evidence. Everything else
# (draft/simulated/synthetic/proxy/counterfactual) is activity, not
# evidence — declared here, not inferred at call sites.
REAL_BASIS = frozenset(
    {"observed", "reported_by_source", "operator_input", "measured"})

# Rows the system produced but has not validated. Anything not in
# REAL_BASIS or DRAFT_BASIS (simulated/proxy/counterfactual/etc.) is
# ignored entirely — it is neither evidence nor activity.
DRAFT_BASIS = frozenset({"draft"})

# Evidence ladder names by level. TARGET_LEVEL: every capability must
# reach outcome_measured before any real_ability claim — declared
# target, uniform across the catalog.
LEVELS = ("no_evidence", "draft_activity", "real_evidence",
          "real_reviewed", "outcome_measured")
TARGET_LEVEL = len(LEVELS) - 1  # 4

# Frozen declared attribution map. Matchers, per capability:
#   kinds          ledger row kinds counted (any row of that kind)
#   artifact_types artifact rows with artifact_type in the set
#   metric_subs    result/outcomes rows whose metric/metrics keys
#                  contain any substring
#   proposal_field proposal rows whose named field parses non-empty
#   kernel_events  kernel events rows of these kinds
#   kernel_tables  kernel tables counted by row total
#   commercial_kinds  commercial_events rows with kind in the set
#                     (CommercialCycle tables only exist once a real
#                     case runs — absent table counts as zero, so the
#                     falsifier stays open until real business records
#                     land)
# Under-attribution is deliberate: a capability with no declared
# matcher reports no_evidence, which the intake turns into a gap.
EVIDENCE_MAP = {
    "opportunity_discovery":
        {"kinds": {"venture"}, "kernel_events": {"venture_created"}},
    "customer_understanding":
        {"artifact_types": {"crm_note"},
         "metric_subs": ("responsiveness", "review_unanswered"),
         "kernel_tables": {"customer_events"}},
    "market_and_competitor_research":
        {"kinds": {"evidence"},
         "kernel_tables": {"reports", "verifications"}},
    "experimentation":
        {"kinds": {"proposal", "review"},
         "kernel_events": {"experiment_recorded"}},
    "pricing_and_economics":
        {"artifact_types": {"finance_plan"},
         "kernel_tables": {"commercial_offers", "unit_economics",
                          "spend_ledger", "spend_caps"}},
    "negotiation":
        {"kernel_tables": {"commercial_offers"}},
    "sales":
        {"artifact_types": {"outreach"},
         "commercial_kinds": {"acceptance"}},
    "payment_reconciliation":
        {"commercial_kinds": {"payment", "refund"}},
    "delivery_and_quality":
        {"artifact_types": {"product_spec"},
         "commercial_kinds": {"delivery"}},
    "customer_support":
        {"metric_subs": ("review_unanswered",),
         "commercial_kinds": {"support"},
         "kernel_tables": {"customer_events"}},
    "retention":
        {"commercial_kinds": {"followup"}},
    "cash_and_cost_control":
        {"artifact_types": {"finance_plan"},
         "kernel_tables": {"cashflow_checks", "spend_ledger",
                          "spend_caps"}},
    "resource_allocation":
        {"proposal_field": "alternatives"},
    "strategy_and_pivot":
        {"proposal_field": "alternatives"},
    "learning_from_outcomes":
        {"kinds": {"result", "outcomes"}},
    "leadership_and_team_building": {},
    "partnerships_and_fundraising": {},
    "judgment_under_novel_uncertainty":
        {"kernel_tables": {"attacks"}},
    "ethical_and_operational_risk":
        {"kernel_events": {"approval_requested", "approval_expired",
                           "approval_granted", "approval_denied"},
         "kernel_tables": {"pending_items", "permissions"}},
    "relationships_and_trust": {},
}

_KERNEL_TABLES = {t for s in EVIDENCE_MAP.values()
                  for t in s.get("kernel_tables", ())}
_KERNEL_EVENTS = {k for s in EVIDENCE_MAP.values()
                  for k in s.get("kernel_events", ())}
_COMMERCIAL_KINDS = {k for s in EVIDENCE_MAP.values()
                     for k in s.get("commercial_kinds", ())}


def _parse(text):
    """Ledger rows store dict/list fields either as repr strings or
    as already-decoded JSON values — normalise both."""
    if not isinstance(text, str):
        return text
    if not text.strip():
        return None
    try:
        return ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return None


def _is_real(row) -> bool:
    return str(row.get("basis", "")) in REAL_BASIS


def _untrusted(path: Path, view=None,
               error: str | None = None) -> dict:
    chain = getattr(view, "chain", None) or {}
    return {"venture": getattr(view, "venture_id", None) or path.stem,
            "path": str(path),
            "chain_ok": bool(chain.get("ok")),
            "semantic_ok": bool(getattr(view, "semantic_verified", False)),
            "verification_error":
                error or getattr(view, "verification_error", None) or
                "ledger could not be verified"}


def _ledger_rows(ventures_dir: Path) -> tuple[dict, dict]:
    """Return trusted venture rows plus per-ledger trust diagnostics.

    Capability evidence is a trusted-history projection: malformed,
    chain-broken, lifecycle-invalid, or unreadable ledgers remain
    inspectable but cannot contribute attributable rows.
    """
    out = {}
    info = {"ledgers_seen": 0, "ledgers_scanned": 0,
            "untrusted_ledgers": []}
    if not ventures_dir.is_dir():
        return out, info
    from . import decision_corpus
    for path in sorted(ventures_dir.glob("*.jsonl")):
        try:
            view = ledger_read.load(str(path))
        except (OSError, UnicodeError) as exc:
            info["ledgers_seen"] += 1
            info["untrusted_ledgers"].append(
                _untrusted(path, error=f"ledger unreadable: {exc}"))
            continue
        if view.venture is None:
            continue
        info["ledgers_seen"] += 1
        name = view.venture_id or path.stem
        if any(name == ex or name.startswith(ex + "-")
               for ex in decision_corpus.EXCLUDE_VENTURES):
            continue
        if not view.ok:
            info["untrusted_ledgers"].append(_untrusted(path, view))
            continue
        info["ledgers_scanned"] += 1
        out[name] = view.events
    return out, info


def _ro_connection(kernel_db):
    """Read-only kernel handle — scan() must not create or mutate."""
    if kernel_db is None:
        return None, False
    path = str(kernel_db)
    if not Path(path).is_file():
        return None, False
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con, True


def _kernel_counts(con) -> dict:
    counts = {"tables": {}, "events": {}, "commercial": {}}
    if con is None:
        return counts
    try:
        tables = {r["name"] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        for t in _KERNEL_TABLES & tables:
            counts["tables"][t] = con.execute(
                f"SELECT COUNT(*) c FROM {t}").fetchone()["c"]
        if "events" in tables:
            for k in _KERNEL_EVENTS:
                counts["events"][k] = con.execute(
                    "SELECT COUNT(*) c FROM events WHERE kind=?",
                    (k,)).fetchone()["c"]
        if "commercial_events" in tables:
            for k in _COMMERCIAL_KINDS:
                counts["commercial"][k] = con.execute(
                    "SELECT COUNT(*) c FROM commercial_events WHERE "
                    "kind=?", (k,)).fetchone()["c"]
    except sqlite3.Error:
        pass
    return counts


def _metrics_of(row) -> list:
    """result rows carry `metric`; outcomes rows carry a `metrics`
    dict-string — normalise to a list of metric names."""
    if row.get("metric"):
        return [str(row["metric"])]
    m = _parse(row.get("metrics"))
    return [str(k) for k in m] if isinstance(m, dict) else []


def _attribute(rows: list, spec: dict) -> dict:
    """Count attributable rows for one capability against one
    venture's ledger rows. Returns per-basis split plus flags."""
    real, draft = 0, 0
    has_outcome = False
    for row in rows:
        hit = False
        kind = row.get("kind")
        if kind in spec.get("kinds", ()):
            hit = True
        elif kind == "artifact" and row.get("artifact_type") in \
                spec.get("artifact_types", ()):
            hit = True
        elif kind in ("result", "outcomes"):
            subs = spec.get("metric_subs", ())
            if any(s in m for s in subs for m in _metrics_of(row)):
                hit = True
            elif kind in spec.get("kinds", ()):
                hit = True
        elif kind == "proposal" and spec.get("proposal_field"):
            v = _parse(row.get(spec["proposal_field"]))
            hit = bool(v)
        if not hit:
            continue
        if _is_real(row):
            real += 1
            if kind in ("result", "outcomes"):
                has_outcome = True
        elif str(row.get("basis", "")) in DRAFT_BASIS:
            draft += 1
    return {"real": real, "draft": draft, "has_outcome": has_outcome}


def measure_capability(cap: dict, ledgers: dict,
                       kernel: dict) -> dict:
    """Evidence-layer measurement for one catalog capability."""
    spec = EVIDENCE_MAP.get(cap["capability"], {})
    real = sum(kernel["tables"].get(t, 0)
               for t in spec.get("kernel_tables", ()))
    real += sum(kernel["events"].get(k, 0)
                for k in spec.get("kernel_events", ()))
    real += sum(kernel["commercial"].get(k, 0)
                for k in spec.get("commercial_kinds", ()))
    draft, has_outcome, reviewed = 0, False, False
    for rows in ledgers.values():
        a = _attribute(rows, spec)
        real += a["real"]
        draft += a["draft"]
        has_outcome = has_outcome or a["has_outcome"]
        if a["real"] and any(
                r.get("kind") == "review" and str(
                    r.get("approved")) == "True" and _is_real(r)
                for r in rows):
            reviewed = True
    if real and has_outcome:
        level = 4
    elif real and reviewed:
        level = 3
    elif real:
        level = 2
    elif draft:
        level = 1
    else:
        level = 0
    return {"capability": cap["capability"],
            "implementation": cap["implementation"],
            "declared_coverage": cap["coverage"],
            "required_field_evidence": cap["required_field_evidence"],
            "evidence_n": real, "produced_n": draft,
            "has_review": reviewed, "has_outcome": has_outcome,
            "level": level, "level_name": LEVELS[level],
            "target_level": TARGET_LEVEL,
            "gap_score": round((TARGET_LEVEL - level) / TARGET_LEVEL, 3),
            "real_ability": "unmeasured"}


def _missing(m: dict) -> str:
    if m["level"] == 0:
        return "no attributable rows of any basis"
    if m["level"] == 1:
        return "only draft-basis rows — no real evidence yet"
    if not m["has_review"]:
        return "real rows exist but no approved review covers a venture using them"
    if not m["has_outcome"]:
        return "real+reviewed rows exist but no attributable measured outcome"
    return ""


def scan(ventures_dir, kernel_db=None) -> dict:
    """Read-only measured capability map. Mutates nothing."""
    from .entrepreneur_capabilities import capability_catalog
    root = Path(ventures_dir)
    ledgers, ledger_info = _ledger_rows(root)
    con, owned = _ro_connection(kernel_db)
    try:
        kernel = _kernel_counts(con)
    finally:
        if owned and con is not None:
            con.close()
    caps = [measure_capability(c, ledgers, kernel)
            for c in capability_catalog()]
    hist = {}
    for m in caps:
        hist[m["level_name"]] = hist.get(m["level_name"], 0) + 1
    return {"protocol_id": PROTOCOL,
            "ventures_dir": str(root),
            "kernel_db": "available" if con is not None else "unavailable",
            "capabilities": caps,
            "ledgers_seen": ledger_info["ledgers_seen"],
            "ledgers_scanned": ledger_info["ledgers_scanned"],
            "untrusted_ledgers": ledger_info["untrusted_ledgers"],
            "summary": {"total": len(caps),
                        "by_level": hist,
                        "measured": sum(1 for m in caps if m["level"] >= 2),
                        "outcome_measured":
                            sum(1 for m in caps if m["level"] == 4),
                        "mean_level": round(
                            sum(m["level"] for m in caps) / len(caps), 2)},
            "mutates": False, "authorizes": False,
            "self_promotion": False,
            "basis": "declared EVIDENCE_MAP over real-basis venture/kernel "
                     "records only — level is evidence state, not ability"}


# ---------------- self-taught intake ----------------

def _candidate_draft(m: dict) -> dict:
    """Draft hypothesis+falsifiers for one gap. The hypothesis names
    the cheapest honest path to the missing evidence layer; the
    falsifier is the concrete record that would satisfy it."""
    cap, impl = m["capability"], m["implementation"] or "a human-run path"
    if m["level"] <= 1:
        hyp = (f"Produce the first real-basis record for {cap}: run "
               f"{impl} on one scoped, operator-approved task and log "
               f"an observed/reported_by_source row")
        fals = f"a real-basis ledger row attributable to {cap} is recorded"
    elif not m["has_review"]:
        hyp = (f"Get an approved review covering a venture that produced "
               f"{cap} records — route the next {cap}-relevant proposal "
               f"through operator review")
        fals = f"an approved real-basis review exists in a venture holding {cap} rows"
    else:
        hyp = (f"Produce an attributable measured outcome for {cap}: a "
               f"result/outcomes row with a named metric from one "
               f"preregistered run of {impl}")
        fals = f"a real-basis result/outcomes row attributable to {cap} is recorded"
    return {"hypothesis": hyp, "falsifiers": fals,
            "expected_gain": m["gap_score"],
            "confidence": 0.5, "cost": 1.0, "risk": 0.2,
            "info_gain": 1.0 if m["level"] <= 1 else 0.6}


def file_intake(op, doc: dict, max_candidates: int = 8,
                vid: int | None = None,
                principal_id: str | None = None) -> dict:
    """Self-taught intake: the system files its own measured gaps and
    drafts its own improvement candidates. Draft-only — candidates
    stay 'proposed' and still need the SelfImproveLoop's locked
    contract -> experiment -> decide -> promote path plus operator
    approval. Returns what was filed. Never executes anything."""
    from .self_improve import SelfImproveLoop
    if doc.get("protocol_id") != PROTOCOL:
        raise ValueError("intake requires a capability-map scan doc")
    if vid is not None:
        op.require_tenant_access(vid, principal_id, "improve:intake", 1)
    loop = SelfImproveLoop(op, venture_id=vid,
                           principal_id=principal_id)
    open_gaps = {r["capability"]: dict(r) for r in op.db.execute(
        "SELECT * FROM capability_gaps WHERE status='open'")}
    pending_caps = {r["capability"] for r in op.db.execute(
        "SELECT DISTINCT g.capability FROM improvement_candidates c "
        "JOIN capability_gaps g ON g.id=c.gap_id "
        "WHERE c.status IN ('proposed','contracted','canary')")}
    rejected_hyps = loop.rejected_hypotheses()
    filed, skipped, candidates = [], [], []
    order = sorted(doc["capabilities"], key=lambda m: -m["gap_score"])
    for m in order:
        if m["gap_score"] <= 0:
            continue
        current = m["level"] / TARGET_LEVEL
        prior = open_gaps.get(m["capability"])
        if prior is not None and abs(
                float(prior["observed"] or 0) - current) < 1e-9:
            skipped.append(m["capability"])
            if prior["mechanism"]:
                gid = None
            else:
                gid = prior["id"]
        else:
            gid = loop.record_capability(
                m["capability"], current=current, target=1.0)
            filed.append(m["capability"])
        if gid is not None:
            loop.diagnose(gid, _missing(m))
        if (len(candidates) < max_candidates
                and m["capability"] not in pending_caps
                and m["implementation"] is not None):
            gap_id = gid if gid is not None else (
                prior["id"] if prior is not None else None)
            if gap_id is None:
                continue
            draft = _candidate_draft(m)
            if draft["hypothesis"] in rejected_hyps:
                # SIM anti-repeat: an identical attempt already
                # rejected — re-drafting it unchanged is noise
                continue
            hist = loop.gap_history(m["capability"])
            if hist["n_attempts"]:
                draft["hypothesis"] += (
                    f" (attempt #{hist['n_attempts'] + 1} on this "
                    f"problem; {hist['n_attempts']} prior attempt(s) "
                    f"in record)")
            try:
                cid = loop.propose(gap_id, **draft)
            except PermissionError:
                # pending cap reached — stop proposing but keep filing
                # the remaining gaps; the queue refills on later runs
                max_candidates = len(candidates)
                continue
            candidates.append({"candidate_id": cid,
                               "capability": m["capability"],
                               "status": "proposed"})
    return {"protocol_id": PROTOCOL + "-intake",
            "gaps_filed": filed, "gaps_deduped": skipped,
            "candidates_drafted": candidates,
            "mutates": "capability_gaps/improvement_candidates only",
            "authorizes": False, "executes": False,
            "self_promotion": False,
            "basis": "draft candidates — locked contract + operator "
                     "approval still required before any execution"}


def format_text(doc: dict) -> str:
    lines = [f"CAPABILITY MAP ({doc['protocol_id']}) — "
             f"{doc['summary']['measured']}/{doc['summary']['total']} "
             f"measured, mean level {doc['summary']['mean_level']}",
             f"{'capability':38} {'coverage':32} {'lvl':>3} "
             f"{'evid':>4} {'draft':>5} {'rev':>3} {'out':>3}  gap"]
    for m in doc["capabilities"]:
        lines.append(
            f"{m['capability']:38} {m['declared_coverage']:32} "
            f"{m['level']:>3} {m['evidence_n']:>4} {m['produced_n']:>5} "
            f"{'Y' if m['has_review'] else '-':>3} "
            f"{'Y' if m['has_outcome'] else '-':>3}  {m['gap_score']}")
    return "\n".join(lines)
