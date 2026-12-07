"""Cockpit app factory + single-operator auth (cockpit-v1).

Auth model: one operator passphrase, PBKDF2-hashed in
``data/private/console.json`` (gitignored). First visit with no
passphrase configured is a setup flow. Sessions are itsdangerous-signed
cookies (12 h); the same signed payload carries the CSRF token every
mutating form must echo back.

Phase-B mutating routes: /approvals POST endpoints call
``Approvals.decide`` — the operator's approve/reject is the only
mutation the console can make, and it can never execute. Execution
stays in ``scripts/approval_exec.py`` (a deliberate second step so a
browser click alone never reaches a provider). Every mutating form
echoes the session CSRF token.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timezone
from dataclasses import dataclass, field

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeTimedSerializer

from aean.memory import file_lock
from ops import venture_lifecycle as vl
from ops.kernel import PermissionDenied
from ops.ledger_read import (load_venture, list_ventures,
                             workspace_for, VID_RE)

SESSION_COOKIE = "aean_session"
SESSION_MAX_AGE = 12 * 3600
_PBKDF2_ROUNDS = 200_000


@dataclass
class CockpitSettings:
    ventures_dir: str = "data/ventures"
    private_dir: str = "data/private"
    kernel_db: str = "data/kernel-beta.sqlite"
    marketplace_dir: str = "data/marketplace"
    cookie_secure: bool = False          # 127.0.0.1 only -> no https
    principal_id: str = "operator"       # session identity — set a real
                                         # tenant member on owned ventures

    @property
    def console_file(self) -> str:
        return os.path.join(self.private_dir, "console.json")


def _console_state(settings: CockpitSettings) -> dict:
    try:
        with open(settings.console_file, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _save_console_state(settings: CockpitSettings, state: dict):
    os.makedirs(settings.private_dir, exist_ok=True)
    tmp = settings.console_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, settings.console_file)


def _mutate_console_state(settings: CockpitSettings, mutator):
    """Read-check-write on console.json under an advisory lock.

    Every request handler shares this file — a lazy session-secret
    mint, a first-run passphrase set, or a rotation racing another
    request would otherwise lose updates. In the worst case a
    rotation's session-revoking secret change could be overwritten by
    a stale read, silently un-revoking every prior session. The
    mutator returns ``(result, changed)``; the state is only
    rewritten when it reports a change."""
    with file_lock(settings.console_file):
        state = _console_state(settings)
        result, changed = mutator(state)
        if changed:
            _save_console_state(settings, state)
        return result


def _hash_passphrase(passphrase: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", passphrase.encode(), bytes.fromhex(salt),
        _PBKDF2_ROUNDS).hex()


def rotate_console_passphrase(
        settings: CockpitSettings, new_passphrase: str) -> str | None:
    """Replace the local operator passphrase and invalidate all sessions.

    The prior console file is copied byte-for-byte to a non-overwriting backup
    in the same private directory.  The plaintext passphrase is never stored.
    Returns the backup path, or ``None`` when this is first-time setup.
    """
    if len(new_passphrase) < 8:
        raise ValueError("passphrase must be at least 8 characters")

    os.makedirs(settings.private_dir, exist_ok=True)

    def rotate(state):
        backup_path = None
        if os.path.isfile(settings.console_file):
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            base = f"{settings.console_file}.backup-{stamp}"
            candidate = base
            suffix = 1
            while True:
                try:
                    with open(settings.console_file, "rb") as source, open(
                            candidate, "xb") as backup:
                        backup.write(source.read())
                    backup_path = candidate
                    break
                except FileExistsError:
                    candidate = f"{base}-{suffix}"
                    suffix += 1
        salt = secrets.token_hex(16)
        state["passphrase_pbkdf2"] = (
            f"{salt}${_hash_passphrase(new_passphrase, salt)}")
        # Rotation must revoke every already-issued signed session.
        state["session_secret"] = secrets.token_hex(32)
        return backup_path, True

    return _mutate_console_state(settings, rotate)


def _serializer(settings: CockpitSettings) -> URLSafeTimedSerializer:
    def ensure(state):
        if state.get("session_secret"):
            return state["session_secret"], False
        state["session_secret"] = secrets.token_hex(32)
        return state["session_secret"], True

    secret = _mutate_console_state(settings, ensure)
    return URLSafeTimedSerializer(secret, salt="aean-cockpit-v1")


def _session(request: Request, settings: CockpitSettings) -> dict | None:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        return None
    try:
        return _serializer(settings).loads(raw, max_age=SESSION_MAX_AGE)
    except BadSignature:
        return None


def create_app(settings: CockpitSettings | None = None) -> FastAPI:
    settings = settings or CockpitSettings()
    here = os.path.dirname(os.path.abspath(__file__))
    app = FastAPI(title="AEAN Founder Cockpit", docs_url=None,
                  redoc_url=None, openapi_url=None)
    templates = Jinja2Templates(
        directory=os.path.join(here, "templates"))
    static_dir = os.path.join(here, "static")
    if os.path.isdir(static_dir):
        app.mount("/static", StaticFiles(directory=static_dir),
                  name="static")

    def ctx(request: Request, **kw):
        base = {"request": request,
                "session": _session(request, settings),
                "breadcrumbs": [("/", "ventures")]}
        base.update(kw)
        return base

    def require(request: Request) -> dict | RedirectResponse:
        sess = _session(request, settings)
        if sess is None:
            return RedirectResponse("/login", status_code=303)
        return sess

    # ---------- auth ----------
    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request):
        state = _console_state(settings)
        setup = "passphrase_pbkdf2" not in state
        return templates.TemplateResponse(request, "login.html", ctx(
            request, setup=setup, error=None))

    @app.post("/login")
    def login(request: Request,
              passphrase: str = Form(...),
              passphrase2: str = Form(default="")):
        def attempt(state):
            if "passphrase_pbkdf2" not in state:
                # first-run setup: require confirm + minimal length
                if len(passphrase) < 8 or passphrase != passphrase2:
                    return "bad-setup", False
                salt = secrets.token_hex(16)
                state["passphrase_pbkdf2"] = (
                    f"{salt}${_hash_passphrase(passphrase, salt)}")
                return "set", True
            salt, want = state["passphrase_pbkdf2"].split("$", 1)
            ok = hmac.compare_digest(
                _hash_passphrase(passphrase, salt), want)
            return ("ok" if ok else "deny"), False

        outcome = _mutate_console_state(settings, attempt)
        if outcome == "bad-setup":
            return templates.TemplateResponse(request, "login.html", ctx(
                request, setup=True,
                error="passphrases must match and be ≥8 chars"),
                status_code=400)
        if outcome == "deny":
            return templates.TemplateResponse(request, "login.html", ctx(
                request, setup=False, error="wrong passphrase"),
                status_code=403)
        token = _serializer(settings).dumps(
            {"u": settings.principal_id, "csrf": secrets.token_hex(16)})
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(SESSION_COOKIE, token, max_age=SESSION_MAX_AGE,
                        httponly=True, samesite="lax",
                        secure=settings.cookie_secure)
        return resp

    @app.post("/logout")
    def logout():
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie(SESSION_COOKIE)
        return resp

    # ---------- read-only views ----------
    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        rows = []
        for vid in list_ventures(settings.ventures_dir):
            view = load_venture(settings.ventures_dir, vid)
            s = view.summary()
            lc = vl.project_venture(settings.ventures_dir, vid,
                                    kernel_db=settings.kernel_db,
                                    marketplace_dir=settings.marketplace_dir)
            rows.append({"id": vid,
                         "business_type": s["business_type"],
                         "events": s["events"], "evidence": s["evidence"],
                         "proposals": s["proposals"],
                         "results": s["results"],
                         "position": lc["position"],
                         "chain_ok": s["chain_ok"]})
        return templates.TemplateResponse(request, "index.html", ctx(
            request, rows=rows, ventures_dir=settings.ventures_dir))

    @app.get("/lifecycle", response_class=HTMLResponse)
    def lifecycle_index(request: Request):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        doc = vl.summarize(settings.ventures_dir,
                           kernel_db=settings.kernel_db,
                           marketplace_dir=settings.marketplace_dir)
        return templates.TemplateResponse(request, "lifecycle.html", ctx(
            request, doc=doc))

    @app.get("/gate-a/intake", response_class=HTMLResponse)
    def gate_a_intake(request: Request):
        """Authenticated, browser-local intake; no answer reaches the server."""
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        from scripts.gate_a_operator_intake import (
            answer_fields, blank_screen_contract)
        config = {
            "fields": answer_fields(),
            "contract": blank_screen_contract(),
        }
        config_json = json.dumps(config, separators=(",", ":")).replace(
            "<", "\\u003c")
        response = templates.TemplateResponse(
            request, "gate_a_intake.html", ctx(
                request, gate_config_json=config_json,
                breadcrumbs=[("/", "ventures"),
                             ("/gate-a/intake", "Gate-A intake")]))
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'none'; script-src 'self'; "
            "style-src 'self'; img-src 'none'; object-src 'none'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        return response

    @app.get("/program", response_class=HTMLResponse)
    def program(request: Request):
        """Read-only program status — current stage + next operator
        action (program-status-v1)."""
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        from scripts.program_status import build_status
        doc = build_status(
            ventures_dir=settings.ventures_dir,
            private_dir=settings.private_dir,
            kernel_db=settings.kernel_db,
            repo_root=os.path.abspath(
                os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "..")))
        return templates.TemplateResponse(
            request, "program.html", ctx(
                request, doc=doc,
                breadcrumbs=[("/", "ventures"),
                             ("/program", "program status")]))

    @app.get("/gate-a/status", response_class=HTMLResponse)
    def gate_a_status(request: Request):
        """Read-only Gate-A readiness matrix — the binding constraint."""
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        from scripts import gate_a_status as gas
        contract = json.loads(gas.DEFAULT.read_text(encoding="utf-8"))
        doc = gas.derive_status(contract)
        return templates.TemplateResponse(
            request, "gate_a_status.html", ctx(
                request, doc=doc,
                breadcrumbs=[("/", "ventures"),
                             ("/gate-a/status", "Gate-A status")]))

    def _load_or_404(vid: str):
        try:
            return load_venture(settings.ventures_dir, vid)
        except ValueError:
            return None

    @app.get("/v/{vid}", response_class=HTMLResponse)
    def venture(request: Request, vid: str):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        view = _load_or_404(vid)
        if view is None or view.venture is None:
            return HTMLResponse("unknown venture", status_code=404)
        return templates.TemplateResponse(request, "venture.html", ctx(
            request, vid=vid, view=view, summary=view.summary(),
            evidence=view.evidence()))

    @app.get("/v/{vid}/decisions", response_class=HTMLResponse)
    def decisions(request: Request, vid: str):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        view = _load_or_404(vid)
        if view is None or view.venture is None:
            return HTMLResponse("unknown venture", status_code=404)
        evidence_by_id = {e.get("id"): e for e in view.evidence()}
        cards = []
        for p in view.proposals():
            premise = [evidence_by_id[eid] for eid in
                       p.event.get("evidence_ids", [])
                       if eid in evidence_by_id]
            cards.append({"p": p, "premise": premise})
        return templates.TemplateResponse(request, "decisions.html", ctx(
            request, vid=vid, view=view, cards=cards,
            artifacts=view.artifacts()))

    @app.get("/v/{vid}/audit", response_class=HTMLResponse)
    def audit(request: Request, vid: str):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        view = _load_or_404(vid)
        if view is None or view.venture is None:
            return HTMLResponse("unknown venture", status_code=404)
        timeline = [{"id": e.get("id"), "kind": e.get("kind"),
                     "created_at": e.get("created_at"),
                     "basis": e.get("basis")} for e in view.events]
        trails = []
        for p in view.proposals():
            trails.append({
                "proposal_id": p.event.get("id"),
                "evidence_ids": p.event.get("evidence_ids", []),
                "review": p.review, "result": p.result,
                "state": p.state})
        return templates.TemplateResponse(request, "audit.html", ctx(
            request, vid=vid, view=view, chain=view.chain,
            timeline=timeline, trails=trails))

    @app.get("/v/{vid}/lifecycle", response_class=HTMLResponse)
    def venture_lifecycle(request: Request, vid: str):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        view = _load_or_404(vid)
        if view is None or view.venture is None:
            return HTMLResponse("unknown venture", status_code=404)
        doc = vl.project_venture(settings.ventures_dir, vid,
                                 kernel_db=settings.kernel_db,
                                 marketplace_dir=settings.marketplace_dir)
        return templates.TemplateResponse(
            request, "venture_lifecycle.html", ctx(
                request, vid=vid, doc=doc,
                breadcrumbs=[("/", "ventures"),
                             (f"/v/{vid}", vid),
                             (f"/v/{vid}/lifecycle", "lifecycle")]))

    # ---------- approvals (decide only — never execute) ----------
    def _approvals():
        if not os.path.exists(settings.kernel_db):
            return None
        from ops.approvals import Approvals
        from ops.kernel import Operator
        op = Operator(settings.kernel_db)
        return Approvals(op)

    def _csrf_ok(sess: dict, token: str) -> bool:
        return bool(token) and hmac.compare_digest(
            str(sess.get("csrf", "")), str(token))

    @app.get("/approvals", response_class=HTMLResponse)
    def approvals_view(request: Request):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        appr = _approvals()
        if appr is None:
            return templates.TemplateResponse(
                request, "approvals.html", ctx(
                    request, no_db=True, pending=[], history=[]))
        try:
            pending = appr.pending(principal_id=sess["u"])
            history = appr.history(limit=50, principal_id=sess["u"])
        except (PermissionDenied, PermissionError):
            return HTMLResponse(
                "session principal is not authorized for this venture",
                status_code=403)
        finally:
            appr.op.db.close()
        for row in pending:
            row["payload"] = json.loads(row["payload_json"])
        return templates.TemplateResponse(
            request, "approvals.html", ctx(
                request, no_db=False, pending=pending,
                history=history, csrf=sess["csrf"]))

    @app.post("/approvals/{item_id}/decide")
    def approvals_decide(request: Request, item_id: int,
                         approve: str = Form(...),
                         csrf: str = Form(default=""),
                         seconds: float = Form(default=0.0)):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        if not _csrf_ok(sess, csrf):
            return HTMLResponse("bad csrf token", status_code=403)
        appr = _approvals()
        if appr is None:
            return HTMLResponse("no kernel db", status_code=404)
        try:
            appr.decide(item_id, approve == "approve",
                        decided_by=sess["u"],
                        seconds=seconds or None)
        except (PermissionDenied, PermissionError):
            return HTMLResponse(
                "session principal is not authorized to decide",
                status_code=403)
        finally:
            appr.op.db.close()
        return RedirectResponse("/approvals", status_code=303)

    @app.get("/v/{vid}/weekly", response_class=HTMLResponse)
    def weekly(request: Request, vid: str):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        view = _load_or_404(vid)
        if view is None or view.venture is None:
            return HTMLResponse("unknown venture", status_code=404)
        import glob
        reports = sorted(glob.glob(os.path.join(
            settings.ventures_dir, f"{vid}-weekly-*.md")))
        latest = None
        if reports:
            with open(reports[-1], encoding="utf-8") as f:
                latest = f.read()
        return templates.TemplateResponse(request, "weekly.html", ctx(
            request, vid=vid, view=view, report=latest,
            reports=[os.path.basename(r) for r in reports]))

    # ---------- marketplace catalog (read-only) ----------
    @app.get("/marketplace", response_class=HTMLResponse)
    def marketplace(request: Request):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        return templates.TemplateResponse(request, "marketplace.html",
            ctx(request, mkt=_marketplace_snapshot(
                    settings, principal_id=sess["u"]),
                breadcrumbs=[("/", "ventures"),
                             ("/marketplace", "marketplace")]))

    @app.get("/software-selection/{venture_id}/{case_id}",
             response_class=HTMLResponse)
    def software_selection(request: Request, venture_id: int, case_id: str):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        if not os.path.exists(settings.kernel_db):
            return HTMLResponse("kernel database not found", status_code=404)
        from ops.kernel import Operator
        from ops.software_selection import SoftwareSelectionService
        from ops.software_selection_screen import build_selection_screen
        operator = Operator(settings.kernel_db)
        try:
            screen = build_selection_screen(
                SoftwareSelectionService(operator), case_id, venture_id,
                principal_id=sess["u"])
        except Exception as exc:  # noqa: BLE001 - fail closed; do not leak rows
            return HTMLResponse(
                f"software-selection case unavailable: {str(exc)[:160]}",
                status_code=404)
        finally:
            operator.db.close()
        return templates.TemplateResponse(
            request, "software_selection.html", ctx(
                request, selection=screen,
                breadcrumbs=[("/", "ventures"),
                             ("/marketplace", "marketplace"),
                             (f"/software-selection/{venture_id}/{case_id}",
                              case_id)]))

    @app.get("/orders/{venture_id}/{order_id}", response_class=HTMLResponse)
    def outcome_order(request: Request, venture_id: int, order_id: str):
        sess = require(request)
        if not isinstance(sess, dict):
            return sess
        if not os.path.exists(settings.kernel_db):
            return HTMLResponse("kernel database not found", status_code=404)
        from ops.kernel import Operator
        from ops.outcome_order_screen import build_order_screen
        from ops.outcome_orders import OutcomeOrderService
        operator = Operator(settings.kernel_db)
        try:
            screen = build_order_screen(
                OutcomeOrderService(operator), order_id, venture_id,
                principal_id=sess["u"])
        except Exception as exc:  # noqa: BLE001 - render denial, never leak a row
            return HTMLResponse(f"order unavailable: {str(exc)[:160]}",
                                status_code=404)
        finally:
            operator.db.close()
        return templates.TemplateResponse(request, "outcome_order.html", ctx(
            request, order=screen,
            breadcrumbs=[("/", "ventures"), ("/marketplace", "marketplace"),
                         (f"/orders/{venture_id}/{order_id}", order_id)]))

    return app


def _marketplace_snapshot(settings, principal_id: str | None = None) -> dict:
    """Read-only view over the marketplace catalogs in
    settings.marketplace_dir. Missing files are skipped; a corrupt
    catalog renders as an error row, never a 500."""
    d = settings.marketplace_dir
    snap = {"dir": d, "exists": os.path.isdir(d), "errors": [],
            "packages": [], "quotes": [], "work_orders": [],
            "outcome_orders": [], "software_selection_cases": [],
            "disputes_open": 0, "claims_invalidating": 0,
            "connectors": [], "manual_by_kind": {}}
    from ops.claim_graph import ClaimStore, INVALIDATING
    from ops.connectors import ConnectorRegistry
    from ops.disputes import DisputeRegistry
    from ops.manual_outcome import ManualOutcomeStore
    from ops.package_registry import PackageRegistry
    from ops.quotes import QuoteRegistry
    from ops.work_orders import WorkOrderRegistry

    visible_ventures = None
    kernel_operator = None
    if os.path.exists(settings.kernel_db):
        from ops.kernel import Operator
        kernel_operator = Operator(settings.kernel_db)
        visible_ventures = kernel_operator.tenant_readable_ventures(
            principal_id, "marketplace_aggregate")
    visible_set = None if visible_ventures is None else set(visible_ventures)

    def _visible(record):
        if visible_set is None:
            return True
        return record.get("venture_id") in visible_set

    claims = None
    cpath = os.path.join(d, "claims.json")
    if os.path.exists(cpath):
        try:
            claims = ClaimStore.load(cpath)
            snap["claims_invalidating"] = sum(
                1 for c in claims._claims.values()
                if c["status"] in INVALIDATING and _visible(c))
        except Exception as e:  # noqa: BLE001 — render, don't crash
            snap["errors"].append({"file": "claims.json",
                                   "error": str(e)[:160]})

    def _load(name, loader, key):
        path = os.path.join(d, name)
        if not os.path.exists(path):
            return None
        try:
            return loader(path)
        except Exception as e:  # noqa: BLE001
            snap["errors"].append({"file": name,
                                   "error": str(e)[:160]})
            return None

    pkgs = _load("packages.json",
                 lambda p: PackageRegistry.load(p, claims=claims),
                 "packages")
    if pkgs is not None:
        snap["packages"] = [
            {"package_id": e["package_id"], "version": e["version"],
             "state": e["state"], "title": e.get("title", "")}
            for e in pkgs.list()]
    quotes = _load("quotes.json",
                   lambda p: QuoteRegistry.load(p), "quotes")
    if quotes is not None:
        snap["quotes"] = [
            {"quote_id": q["quote_id"],
             "package_id": q["package_id"],
             "customer": q["customer"], "amount": q["amount"],
             "currency": q["currency"], "status": q["status"]}
            for q in quotes.list() if _visible(q)]
    wos = _load("work_orders.json",
                lambda p: WorkOrderRegistry.load(p), "work_orders")
    if wos is not None:
        snap["work_orders"] = [
            {"work_order_id": w["work_order_id"],
             "package_id": w["package_id"], "state": w["state"],
             "customer": w["customer"]}
            for w in wos.list() if _visible(w)]
    disp = _load("disputes.json",
                 lambda p: DisputeRegistry.load(p), "disputes")
    if disp is not None:
        snap["disputes_open"] = len([
            row for row in disp.list("open") if _visible(row)])
    conn = _load("connectors.json",
                 lambda p: ConnectorRegistry.load(p), "connectors")
    if conn is not None:
        snap["connectors"] = [
            {"connector_id": e["connector_id"], "version": e["version"],
             "state": e["state"]}
            for e in conn.list()]
    mo = _load("manual_outcomes.json",
               lambda p: ManualOutcomeStore.load(p), "manual")
    if mo is not None:
        for r in mo._records.values():
            if not _visible(r):
                continue
            k = r["kind"]
            snap["manual_by_kind"][k] = \
                snap["manual_by_kind"].get(k, 0) + 1
    if kernel_operator is not None:
        db = kernel_operator.db
        try:
            scope = ""
            scope_args = ()
            if visible_ventures is not None:
                if visible_ventures:
                    scope = "WHERE venture_id IN (" + ",".join(
                        "?" for _ in visible_ventures) + ") "
                    scope_args = tuple(visible_ventures)
                else:
                    scope = "WHERE 1=0 "
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name='outcome_orders'").fetchone()
            if exists:
                snap["outcome_orders"] = [dict(row) for row in db.execute(
                    "SELECT order_id,venture_id,package_id,customer_id,status,"
                    "budget_cap,currency,updated_at FROM outcome_orders "
                    + scope + "ORDER BY updated_at DESC LIMIT 100",
                    scope_args)]
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name='software_selection_cases'").fetchone()
            if exists:
                cases = [dict(row) for row in db.execute(
                    "SELECT case_id,venture_id,customer_alias,status,"
                    "budget_minor,currency,billing_period,consent_status,"
                    "consent_expires_at,updated_at FROM software_selection_cases "
                    + scope + "ORDER BY updated_at DESC LIMIT 100",
                    scope_args)]
                for case in cases:
                    latest = db.execute(
                        "SELECT result_id,decision,status FROM "
                        "software_selection_results WHERE venture_id=? AND "
                        "case_id=? ORDER BY created_at DESC,result_id DESC LIMIT 1",
                        (case["venture_id"], case["case_id"])).fetchone()
                    case["result"] = None if latest is None else dict(latest)
                snap["software_selection_cases"] = cases
        except Exception as e:  # noqa: BLE001
            snap["errors"].append({"file": settings.kernel_db,
                                   "error": str(e)[:160]})
        finally:
            kernel_operator.db.close()
    return snap
