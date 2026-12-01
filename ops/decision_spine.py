"""decision-spine-v1 — one venture, one decision currency.

The repo grew two decision universes that never shared a seam:

  * the operator universe — venture JSONL ledgers, kernel tables,
    BeliefSummary statistics, founder_tick cards, outcome-loop
    reopen recommendations, decision-corpus gate counting; and
  * the learned/simulator universe — env EconomyEnv policies, the
    world model, rankers, awi transitions — which consume env obs
    tokens and produce survival metrics, a state/action space no
    venture ever inhabits.

This module unifies them at the only honest seam: the PROPOSAL. Every
arm reads the SAME venture context assembled once by ``build_context``
and emits the SAME card schema with per-arm provenance. Realized
outcomes attribute back through the existing proposal->result pairing
— which is also the raw material any future venture-native learned arm
must train on. Learned arms register through ``register_model_scorer``
and stay abstained until ``decision-corpus-v1``'s gate is met; env
policies are NOT venture arms and cannot register here.

Read-only by construction: nothing here files proposals, executes
actions, or grants authority. ``mutates``/``files_proposals``/
``executes``/``authorizes`` are structurally false.
"""
from __future__ import annotations

import math
import os
import time
from datetime import date
from pathlib import Path

PROTOCOL = "decision-spine-v1"

AUTHORITY = {"mutates": False, "files_proposals": False,
             "executes": False, "authorizes": False,
             "external_actions": 0}

_CORE_CARD_KEYS = {"kind", "priority", "title", "detail",
                   "sources", "arm_payloads", "basis", "_arm"}

# name -> fn(ctx) -> iterable of raw card dicts. In-process registry
# for experiments; the corpus gate — not registration — decides
# whether a scorer may speak.
_MODEL_SCORERS: dict = {}


def register_model_scorer(name: str, fn) -> None:
    """Register a venture-native scorer. fn receives the spine ctx
    (ledger, beliefs, founder_ctx, corpus, ws) and yields raw card
    dicts; outputs are relabeled basis='model_output' and
    sources=['model:<name>']. Registration grants nothing: the arm
    still abstains until the decision-corpus gate is met, and cards
    remain recommendations for operator review."""
    if not name or not callable(fn):
        raise ValueError("scorer needs a name and a callable")
    _MODEL_SCORERS[name] = fn


def unregister_model_scorer(name: str) -> None:
    _MODEL_SCORERS.pop(name, None)


def _today_date(today: str | None) -> date:
    return date.fromisoformat(today) if today else date.today()


def collect_beliefs(events: list, today: str | None = None,
                    metric_names: set[str] | None = None):
    """belief.summary over VentureWorkspace events -> {field:
    BeliefSummary}. Returns ({}, warning) instead of raising on
    non-numeric evidence fields — the spine reports, never crashes."""
    from belief.summary import metric_stream, summarize
    try:
        as_of = _today_date(today)
        return summarize(metric_stream(events, metric_names, known_by=as_of),
                         today=as_of), None
    except Exception as e:  # noqa: BLE001
        return {}, f"belief stream failed: {str(e)[:160]}"


def declared_metrics(events: list, registry: list) -> set[str]:
    """Field names a venture has declared as metrics: registry ids +
    metric fields on proposal/result/outcome events. Non-numeric values
    under any other evidence-field name are payload, not observations."""
    names = {str(s.get("id")) for s in registry if s.get("id")}
    for e in events:
        for key in ("metric",):
            if e.get(key):
                names.add(str(e[key]))
        for name in (e.get("metrics") or {}):
            names.add(str(name))
    return names


def build_context(ventures_dir: str, venture: str, *,
                  today: str | None = None,
                  kernel_db: str | None = None,
                  private_dir: str = "data/private",
                  marketplace_dir: str | None = None,
                  registry_path: str | None = None,
                  attributed_proposal: str | None = None) -> dict:
    """Assemble the shared venture decision context once. Read-only:
    ledger parse + verifies the hash chain; VentureWorkspace is opened
    only when a real genesis event exists (constructing it on an empty
    file would append a venture record — never done here)."""
    from .ledger_read import load_venture, workspace_for
    from .metrics import load_registry

    current_day = time.strftime("%Y-%m-%d", time.gmtime())
    today = today or current_day
    historical_replay = _today_date(today) < _today_date(current_day)
    ledger = load_venture(ventures_dir, venture)
    ctx = {"venture": venture, "ventures_dir": ventures_dir,
           "today": today, "ledger": ledger, "registry": [],
           "beliefs": {}, "ws": None, "corpus": None,
           "warnings": list(ledger.warnings)}

    rpath = registry_path or os.path.join(
        ventures_dir, f"{venture}-metrics.json")
    if os.path.exists(rpath):
        ctx["registry"] = load_registry(rpath)

    if ledger.events and ledger.events[0].get("kind") == "venture":
        try:
            from aean.memory import VentureWorkspace
            ws = VentureWorkspace(
                workspace_for(ventures_dir, venture), venture)
            ctx["ws"] = ws
            beliefs, berr = collect_beliefs(
                ws.events, today,
                declared_metrics(ws.events, ctx["registry"]))
            ctx["beliefs"] = beliefs
            if berr:
                ctx["warnings"].append(berr)
        except Exception as e:  # noqa: BLE001
            ctx["warnings"].append(f"workspace unavailable: {e}")

    if historical_replay:
        ctx["historical_replay"] = True
        ctx["warnings"].append("historical replay omits live operational and corpus state")
        if attributed_proposal is not None:
            ctx["warnings"].append("attributed result unavailable for the requested date")
        return ctx

    if attributed_proposal is not None:
        from .decision_trace import resume_checkpoint

        checkpoint = (resume_checkpoint(ventures_dir, kernel_db, venture,
                                        attributed_proposal)
                      if kernel_db else {})
        projection = checkpoint.get("belief_update", {})
        if (checkpoint.get("state") == "outcome_attributed"
                and projection.get("status") == "projected"
                and date.fromisoformat(projection["known_at"]) <= _today_date(today)):
            ctx["attributed_belief"] = {"proposal_id": attributed_proposal, **projection}
        else:
            ctx["warnings"].append("attributed result unavailable for the requested date")

    # founder_tick ctx — same assembly scripts/founder_tick.py performs
    fctx = {"ledger": ledger, "registry": ctx["registry"],
            "today": today}
    op = vid = None
    if kernel_db and os.path.exists(kernel_db):
        try:
            from .approvals import Approvals
            from .kernel import Operator
            op = Operator(kernel_db)
            row = op.db.execute(
                "SELECT id FROM ventures WHERE name=?",
                (venture,)).fetchone()
            if row:
                vid = row["id"]
                fctx["pending"] = Approvals(op).pending(
                    vid, principal_id="operator")
        except Exception as e:  # noqa: BLE001
            ctx["warnings"].append(f"kernel context failed: {e}")
    contacts_db = os.path.join(private_dir, "contacts.sqlite")
    if os.path.exists(contacts_db):
        try:
            from .contacts import ContactBook
            from .tenant_contacts import TenantContactBridge
            raw_book = ContactBook(contacts_db)
            book = (TenantContactBridge(op, raw_book).scoped_or_legacy(
                        vid if vid is not None else -1, "operator",
                        expected_label=venture)
                    if op is not None else raw_book)
            clist = book.list(venture)
            fctx["contacts"] = {"eligible": sum(
                1 for c in clist if not c.get("suppressed"))}
            raw_book.close()
        except Exception as e:  # noqa: BLE001
            ctx["warnings"].append(f"contacts context failed: {e}")
    if op is not None:
        try:
            if vid is not None:
                from .selection_closeout import followups_due
                fctx["selection_followups"] = followups_due(op, vid)
        except Exception as e:  # noqa: BLE001
            ctx["warnings"].append(f"followups context failed: {e}")
        finally:
            op.db.close()
    try:
        from .providers.send_guard import cap_status
        fctx["send_state"] = cap_status(private_dir)
    except Exception as e:  # noqa: BLE001
        ctx["warnings"].append(f"send_state unavailable: {e}")
    if marketplace_dir and os.path.isdir(marketplace_dir):
        try:
            from . import venture_lifecycle as vl
            from .self_development import scan as _self_dev
            fctx["lifecycle"] = vl.project_venture(
                ventures_dir, venture, kernel_db=kernel_db,
                marketplace_dir=marketplace_dir)
            fctx["self_development"] = _self_dev(
                ventures_dir, kernel_db=kernel_db,
                marketplace_dir=marketplace_dir)
        except Exception as e:  # noqa: BLE001
            ctx["warnings"].append(f"lifecycle context failed: {e}")
    ctx["founder_ctx"] = fctx

    try:
        from . import decision_corpus
        ctx["corpus"] = decision_corpus.collect(ventures_dir)
    except Exception as e:  # noqa: BLE001
        ctx["warnings"].append(f"corpus scan failed: {e}")
    return ctx


# ---------------- arms: ctx -> {"cards": [...], "status", "detail"} --

def _arm_founder_tick(ctx: dict) -> dict:
    from . import founder_tick as ft
    out = ft.tick(ctx["founder_ctx"])
    return {"cards": out.get("cards", []), "status": "ok",
            "detail": f"{len(out.get('cards', []))} incumbent cards"}


def _arm_belief_alerts(ctx: dict) -> dict:
    cards = []
    for name, b in (ctx.get("beliefs") or {}).items():
        if b.shifted:
            cards.append({
                "kind": "belief_shift", "priority": 1,
                "title": f"Belief shift: {name}",
                "detail": (f"{name}: persist={b.persist}, "
                           f"ewma={b.ewma}, delta/day={b.delta_per_day}, "
                           f"n={b.n}. The persistence-residual CUSUM "
                           "fired — this metric's dynamics changed; "
                           "re-check premise evidence before acting."),
                "metric": name})
        if b.stale:
            cards.append({
                "kind": "belief_stale", "priority": 2,
                "title": f"Stale metric: {name}",
                "detail": (f"{name} last observed {b.last_observed_at} "
                           f"({b.stale_days}d ago, n={b.n}). The evidence "
                           "is aging — refresh it before relying on "
                           "the belief."),
                "metric": name})
    return {"cards": cards, "status": "ok",
            "detail": f"{len(cards)} belief alert(s)"}


def _arm_outcome_loop(ctx: dict) -> dict:
    ws = ctx.get("ws")
    if ws is None:
        return {"cards": [], "status": "abstained",
                "detail": "no venture workspace"}
    review = ws.outcome_review(today=_today_date(ctx["today"]))
    cards = []
    for rec in review["reopen_recommendations"]:
        cards.append({
            "kind": "reopen_" + rec["trigger"].replace(":", "_"),
            "priority": 1,
            "title": f"Reopen {rec['proposal_id']}: {rec['trigger']}",
            "detail": rec["reason"],
            "proposal_id": rec["proposal_id"],
            "outcome_id": rec.get("outcome_id"),
            "trigger": rec["trigger"]})
    for p in review["awaiting_outcome"]:
        if p["overdue"]:
            cards.append({
                "kind": "outcome_overdue", "priority": 2,
                "title": f"Outcome overdue: {p['metric']}",
                "detail": (f"Approved {p['days_open']}d ago, past the "
                           f"{review['constants']['pending_window_days']}d "
                           "window with no recorded result — the "
                           "prediction is unverifiable until closed."),
                "proposal_id": p["proposal_id"], "metric": p["metric"],
                "days_open": p["days_open"]})
    return {"cards": cards, "status": "ok",
            "detail": f"{len(cards)} outcome-loop item(s)"}


def _arm_model(ctx: dict) -> dict:
    corpus = ctx.get("corpus") or {}
    gate = corpus.get("gate") or {}
    if not _MODEL_SCORERS:
        return {"cards": [], "status": "abstained",
                "detail": "no venture-native scorer registered; env "
                          "policies are not venture arms"}
    if not gate.get("met"):
        return {"cards": [], "status": "abstained",
                "detail": (f"corpus gate unmet: "
                           f"{corpus.get('decisions_with_outcomes')}/"
                           f"{gate.get('required_decisions_with_outcomes')} "
                           f"outcomes, {corpus.get('ventures')}/"
                           f"{gate.get('required_ventures')} ventures")}
    cards, errors = [], []
    for name, fn in _MODEL_SCORERS.items():
        provider_cards = []
        try:
            for raw in fn(ctx) or []:
                raw = dict(raw)
                if any(not isinstance(raw.get(key), str)
                       for key in ("kind", "title", "detail")):
                    raise ValueError("invalid scorer card text")
                if any(raw.get(key) is not None and not isinstance(raw[key], str)
                       for key in ("proposal_id", "metric")):
                    raise ValueError("invalid scorer card reference")
                raw["priority"] = int(raw["priority"])
                raw["_arm"] = f"model:{name}"
                raw["basis"] = "model_output"
                provider_cards.append(raw)
        except Exception:  # noqa: BLE001
            errors.append(name)
        else:
            cards.extend(provider_cards)
    detail = f"{len(cards)} model card(s)"
    status = "ok"
    if errors:
        detail += " | failed scorers: " + "; ".join(errors)
        status = "partial" if cards else "error"
    return {"cards": cards, "status": status, "detail": detail}


def _arm_corpus_gate(ctx: dict) -> dict:
    corpus = ctx.get("corpus")
    if corpus is None:
        return {"cards": [{
            "kind": "corpus_gate", "priority": 3,
            "title": "Decision corpus unavailable",
            "detail": "venture ledger scan failed — see warnings"}],
            "status": "abstained", "detail": "corpus scan failed"}
    g = corpus["gate"]
    return {"cards": [{
        "kind": "corpus_gate", "priority": 3,
        "title": (f"Decision corpus: "
                  f"{corpus['decisions_with_outcomes']}/"
                  f"{g['required_decisions_with_outcomes']} outcomes "
                  f"across {corpus['ventures']}/"
                  f"{g['required_ventures']} ventures"),
        "detail": ("Every closed proposal->result pair is one dated "
                   "decision with an outcome — the dataset any "
                   "venture-native learned arm must train on. Learned "
                   "arms stay abstained until this gate is met.")}],
        "status": "ok",
        "detail": f"gate met={g['met']}"}


ARMS = (("founder_tick", _arm_founder_tick),
        ("belief_alerts", _arm_belief_alerts),
        ("outcome_loop", _arm_outcome_loop),
        ("model", _arm_model),
        ("corpus_gate", _arm_corpus_gate))


# ---------------- card normalization / merge ----------------

def _norm(arm: str, raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    raw = dict(raw)
    if any(k not in raw for k in ("kind", "priority", "title", "detail")):
        return None
    try:
        priority = int(raw["priority"])
    except (TypeError, ValueError):
        priority = 3
    label = raw.pop("_arm", arm)
    extras = {k: v for k, v in raw.items() if k not in _CORE_CARD_KEYS}
    card = dict(extras)
    card.update(kind=raw["kind"], priority=priority,
                title=raw["title"], detail=raw["detail"],
                sources=[label],
                arm_payloads={label: extras},
                basis=raw.get("basis", PROTOCOL))
    return card


def merge_cards(cards: list) -> list:
    """Dedup by (kind, proposal_id-or-title): agreeing arms union
    their sources; earliest priority wins."""
    by_key: dict = {}
    for c in cards:
        key = (c["kind"], c.get("proposal_id") or c["title"])
        if key in by_key:
            m = by_key[key]
            m["priority"] = min(m["priority"], c["priority"])
            m["sources"] = sorted(set(m["sources"]) | set(c["sources"]))
            m["arm_payloads"].update(c["arm_payloads"])
        else:
            by_key[key] = c
    return sorted(by_key.values(),
                  key=lambda c: (c["priority"], c["kind"], c["title"]))


def _attach_scenarios(cards: list, ctx: dict) -> None:
    """For cards tied to a metric with a BeliefSummary stream, attach
    the persist/EWMA/delta projections — the same statistical layer
    that learns from outcomes frames the decision. Labeled
    statistical_estimate, never a guarantee."""
    beliefs = ctx.get("beliefs") or {}
    attributed = ctx.get("attributed_belief")
    metric_by_pid = {}
    ws = ctx.get("ws")
    if ws is not None:
        for e in ws.events:
            if e.get("kind") == "proposal":
                metric_by_pid[e["id"]] = e.get("metric")
    for c in cards:
        metric = c.get("metric")
        if metric is None and c.get("proposal_id"):
            metric = metric_by_pid.get(c["proposal_id"])
        b = beliefs.get(metric) if metric else None
        if b is not None:
            c["scenario"] = {
                "metric": metric, "persist": b.persist, "ewma": b.ewma,
                "delta_per_day": b.delta_per_day, "n": b.n,
                "stale": b.stale, "shifted": b.shifted,
                "basis": "statistical_estimate",
                "note": "persist/EWMA/ridge-delta projections over dated "
                        "observations — a scenario aid, not a forecast "
                        "guarantee"}
        if attributed and metric == attributed["metric"]:
            projection = attributed["after"]
            c["attributed_scenario"] = {
                "metric": metric, "persist": projection["persist"],
                "ewma": projection["ewma"],
                "delta_per_day": projection["delta_per_day"],
                "n": projection["n"], "known_at": attributed["known_at"],
                "proposal_id": attributed["proposal_id"],
                "result_id": attributed["result_id"],
                "basis": "statistical_estimate",
            }


def _review_objective(ctx: dict, cards: list[dict], executive, objective_id: int) -> dict:
    """Run a single bounded, advisory handoff from the existing spine."""
    review = {"objective_id": objective_id, "action_authorized": False}
    ledger = ctx["ledger"]
    if not ledger.ok or ctx.get("historical_replay") or ledger.venture_id != ctx["venture"]:
        return {**review, "status": "abstained", "reason": "current verified ledger required"}
    venture = executive.op.db.execute(
        "SELECT name FROM ventures WHERE id=?", (executive.venture_id,)).fetchone()
    if not venture or venture["name"] != ledger.venture_id:
        return {**review, "status": "abstained", "reason": "owned objective context required"}
    try:
        objective = executive.goal(objective_id)
    except (KeyError, PermissionError):
        return {**review, "status": "abstained", "reason": "objective unavailable in venture"}
    metrics = objective["metrics"]
    if (objective["status"] != "active" or not isinstance(metrics, list) or len(metrics) != 1
            or not isinstance(metrics[0], str)):
        return {**review, "status": "abstained", "reason": "one active metric required"}
    metric = metrics[0]
    forecast = ctx["beliefs"].get(metric)
    if (forecast is None or not forecast.bases
            or not forecast.bases.keys() <= {"observed", "reported_by_source"}
            or not math.isfinite(forecast.persist)):
        return {**review, "status": "abstained", "reason": "empirical forecast required"}

    signals = {"belief_shift", "belief_stale", "outcome_overdue",
               "reopen_prediction_miss", "reopen_falsifier_crossed"}
    signal = next((card for card in cards
                   if card["kind"] in signals
                   and set(card["sources"]) & {"belief_alerts", "outcome_loop"}
                   and card.get("scenario", {}).get("metric") == metric), None)
    prediction = {"metric": metric, "value": forecast.persist, "basis": "persistence"}
    candidates = [{"kind": "wait", "action": "wait", "predictions": [prediction]}]
    if signal:
        candidates.append({
            "kind": "investigate", "action": "investigate",
            "payload": {"objective_id": objective_id, "metric": metric,
                        "signal": signal["kind"], "outcome_id": signal.get("outcome_id")},
            "info_gain": 1.0, "cost": 0.0, "predictions": [prediction],
        })
    decision = executive.tick({"candidates": candidates})
    return {**review, "status": "evaluated", "forecast": prediction, "decision": decision}


def run(ctx: dict, *, executive=None, objective_id: int | None = None) -> dict:
    """Execute every registered arm over the shared context and
    return the unified, provenance-labeled card list."""
    arm_status: dict = {}
    all_cards: list = []
    for name, fn in ARMS:
        if ctx.get("historical_replay") and name not in {"belief_alerts", "outcome_loop"}:
            arm_status[name] = {"status": "abstained", "cards": 0,
                                "detail": "historical state unavailable for this arm"}
            continue
        try:
            res = fn(ctx) or {"cards": []}
            raw_cards = res.get("cards", [])
            for raw in raw_cards:
                c = _norm(name, raw)
                if c is not None:
                    all_cards.append(c)
            arm_status[name] = {
                "status": res.get("status", "ok"),
                "cards": len(raw_cards),
                "detail": res.get("detail", "")[:200]}
        except Exception as e:  # noqa: BLE001
            arm_status[name] = {"status": "error", "cards": 0,
                                "detail": str(e)[:200]}
    merged = merge_cards(all_cards)
    _attach_scenarios(merged, ctx)
    corpus = ctx.get("corpus") or {}
    report = {
        "protocol": PROTOCOL,
        "venture": ctx.get("venture"),
        "today": ctx.get("today"),
        "arms": arm_status,
        "cards": merged,
        "beliefs": {f: {"persist": b.persist, "ewma": b.ewma,
                        "delta_per_day": b.delta_per_day, "n": b.n,
                        "stale": b.stale, "shifted": b.shifted}
                    for f, b in (ctx.get("beliefs") or {}).items()},
        "corpus_counts": {
            "ventures": corpus.get("ventures"),
            "decisions": corpus.get("decisions"),
            "decisions_with_outcomes":
                corpus.get("decisions_with_outcomes")},
        "corpus_gate": corpus.get("gate"),
        "warnings": ctx.get("warnings", []),
        **AUTHORITY}
    if objective_id is not None:
        if executive is None:
            raise ValueError("objective review requires a scoped Executive")
        report["objective_review"] = _review_objective(ctx, merged, executive, objective_id)
    return report


FEATURE_SPEC = {
    "predicted_value": "the preregistered number, or 0 with "
                       "has_predicted=0 — never backfilled",
    "has_predicted": "1 if a predicted_value exists",
    "has_cost_cap": "1 if the proposal carries a cost_cap",
    "stop_rule_len": "len(stop_rule text)/100 capped at 2 — proxy "
                     "for stop-rule specificity",
    "evidence_refs": "len(evidence_ids) capped at 4/4",
    "days_since_genesis": "(created_at - first ledger event)/30 "
                          "capped at 2 — venture age at proposal",
    "n_prior_proposals": "proposals strictly earlier in this ledger, "
                         "capped at 8/8",
    "n_prior_results": "results strictly earlier in this ledger, "
                       "capped at 8/8 — venture outcome maturity",
    "metric_seen_before": "1 if this metric was proposed or resulted "
                          "earlier in the ledger",
    "n_provenance_arms": "len(provenance.sources) capped at 4/4",
}
# All features derive from ledger events strictly before the
# proposal's own sequence position — no information from the future
# enters a feature vector. The outcome columns (realized,
# prediction_error, has_result) are targets, not features.


def _proposal_features(events: list, p: dict, seq: int,
                       genesis_at: str | None) -> dict:
    import datetime as _dt

    def _day(s):
        try:
            return _dt.date.fromisoformat(str(s)[:10])
        except (TypeError, ValueError):
            return None

    created = _day(p.get("created_at"))
    prior = events[:seq]
    n_prop = sum(1 for e in prior if e.get("kind") == "proposal")
    n_res = sum(1 for e in prior if e.get("kind") == "result")
    seen = any(
        (e.get("metric") == p.get("metric") and
         e.get("kind") in ("proposal", "result"))
        or p.get("metric") in (e.get("metrics") or {})
        for e in prior)
    g = _day(genesis_at)
    age = ((created - g).days / 30.0) if (created and g) else 0.0
    prov = p.get("provenance") or {}
    srcs = prov.get("sources") or []
    return {
        "predicted_value": float(p["predicted_value"])
            if isinstance(p.get("predicted_value"), (int, float))
            else 0.0,
        "has_predicted": float(isinstance(
            p.get("predicted_value"), (int, float))),
        "has_cost_cap": float(p.get("cost_cap") is not None),
        "stop_rule_len": min(len(p.get("stop_rule") or "") / 100.0, 2.0),
        "evidence_refs": min(len(p.get("evidence_ids") or []) / 4.0, 1.0),
        "days_since_genesis": min(age, 2.0),
        "n_prior_proposals": min(n_prop / 8.0, 1.0),
        "n_prior_results": min(n_res / 8.0, 1.0),
        "metric_seen_before": float(seen),
        "n_provenance_arms": min(len(srcs) / 4.0, 1.0),
    }


def decision_rows(ventures_dir: str) -> dict:
    """Proposal->result pairs across venture ledgers — the raw
    material for any future venture-native learned arm. Read-only;
    simulated/counterfactual records excluded exactly as
    decision-corpus-v1 excludes them. Training eligibility is a
    separate gate, not implied by row existence."""
    from . import decision_corpus
    rows = []
    for path in sorted(Path(ventures_dir).glob("*.jsonl")):
        name = path.stem
        if decision_corpus._venture_excluded(name):
            continue
        events = decision_corpus._events(path)
        props = {e.get("id"): (i, e) for i, e in enumerate(events)
                 if e.get("kind") == "proposal"}
        results = {e.get("proposal_id"): e for e in events
                   if e.get("kind") == "result"
                   and e.get("proposal_id") in props}
        genesis_at = (events[0].get("created_at")
                      or events[0].get("observed_at")
                      or events[0].get("known_at")) if events else None
        for pid, (seq, p) in props.items():
            if p.get("basis") in decision_corpus.SIMULATED_BASES:
                continue
            r = results.get(pid)
            row = {"venture": name, "proposal_id": pid,
                   "metric": p.get("metric"),
                   "predicted_value": p.get("predicted_value"),
                   "cost_cap": p.get("cost_cap"),
                   "stop_rule": p.get("stop_rule"),
                   "created_at": p.get("created_at"),
                   "provenance": p.get("provenance"),
                   "features": _proposal_features(
                       events, p, seq, genesis_at),
                   "has_result": r is not None}
            if r is not None:
                realized = r.get("metric_value")
                predicted = p.get("predicted_value")
                row.update(
                    realized=realized,
                    prediction_error=(round(realized - predicted, 6)
                                      if isinstance(
                                          realized, (int, float))
                                      and isinstance(
                                          predicted, (int, float))
                                      else None),
                    observed_at=r.get("observed_at"),
                    known_at=r.get("known_at"),
                    result_basis=r.get("basis"))
            rows.append(row)
    return {"protocol": PROTOCOL, "count": len(rows), "rows": rows,
            "feature_spec": FEATURE_SPEC,
            "note": "raw dated decision records; learned-arm training "
                    "eligibility stays gated by decision-corpus-v1",
            "mutates": False}
