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
from dataclasses import dataclass, field

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeTimedSerializer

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
    cookie_secure: bool = False          # 127.0.0.1 only -> no https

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


def _hash_passphrase(passphrase: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", passphrase.encode(), bytes.fromhex(salt),
        _PBKDF2_ROUNDS).hex()


def _serializer(settings: CockpitSettings) -> URLSafeTimedSerializer:
    state = _console_state(settings)
    secret = state.get("session_secret")
    if not secret:
        secret = secrets.token_hex(32)
        state["session_secret"] = secret
        _save_console_state(settings, state)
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
        state = _console_state(settings)
        if "passphrase_pbkdf2" not in state:
            # first-run setup: require confirm + minimal length
            if len(passphrase) < 8 or passphrase != passphrase2:
                return templates.TemplateResponse(request, "login.html", ctx(
                    request, setup=True,
                    error="passphrases must match and be ≥8 chars"),
                    status_code=400)
            salt = secrets.token_hex(16)
            state["passphrase_pbkdf2"] = (
                f"{salt}${_hash_passphrase(passphrase, salt)}")
            _save_console_state(settings, state)
        else:
            salt, want = state["passphrase_pbkdf2"].split("$", 1)
            if not hmac.compare_digest(
                    _hash_passphrase(passphrase, salt), want):
                return templates.TemplateResponse(request, "login.html", ctx(
                    request, setup=False, error="wrong passphrase"),
                    status_code=403)
        token = _serializer(settings).dumps(
            {"u": "operator", "csrf": secrets.token_hex(16)})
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
            rows.append({"id": vid,
                         "business_type": s["business_type"],
                         "events": s["events"], "evidence": s["evidence"],
                         "proposals": s["proposals"],
                         "results": s["results"],
                         "chain_ok": s["chain_ok"]})
        return templates.TemplateResponse(request, "index.html", ctx(
            request, rows=rows, ventures_dir=settings.ventures_dir))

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
        evidence_by_id = {e["id"]: e for e in view.evidence()}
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
                "proposal_id": p.event["id"],
                "evidence_ids": p.event.get("evidence_ids", []),
                "review": p.review, "result": p.result,
                "state": p.state})
        return templates.TemplateResponse(request, "audit.html", ctx(
            request, vid=vid, view=view, chain=view.chain,
            timeline=timeline, trails=trails))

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
        pending, history = appr.pending(), appr.history(limit=50)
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
                        decided_by="operator",
                        seconds=seconds or None)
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

    return app
