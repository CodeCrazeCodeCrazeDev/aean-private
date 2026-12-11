"""Netlify deploy provider (netlify-api-v1) — kinds 'page_deploy'
and 'page_rollback', plus read-only status/submissions helpers.

The approved payload binds ``site_id``, ``manifest_sha`` and the
deterministic ``zip_sha`` (see ops.landing.deterministic_zip). At
execute time the adapter re-zips the site dir and refuses if the sha
diverges — what was approved is byte-for-byte what ships.

No ``NETLIFY_AUTH_TOKEN`` in the environment -> dry run: the exact zip
is written under the private dir and reported as such, nothing leaves
the machine. Read-only helpers (deploy_status, list_submissions) carry
no authority themselves; waitlist.py checks the forms_pull grant
before calling list_submissions.
"""
from __future__ import annotations

import hashlib
import json
import os
import time

import httpx

from ..landing import deterministic_zip

API = "https://api.netlify.com/api/v1"
TIMEOUT = 30.0


def token_from_env() -> str | None:
    return os.environ.get("NETLIFY_AUTH_TOKEN")


def prepare_deploy_payload(site_dir: str, site_id: str,
                           prev_deploy_id: str | None = None) -> dict:
    """The exact dict to feed Approvals.request(kind='page_deploy')."""
    with open(os.path.join(site_dir, "manifest.json"),
              encoding="utf-8") as f:
        manifest = json.load(f)
    _, zip_sha = deterministic_zip(site_dir)
    return {"site_id": site_id, "site_dir": site_dir,
            "manifest_sha": manifest["content_hash"],
            "zip_sha": zip_sha, "prev_deploy_id": prev_deploy_id}


def _verify_manifest(site_dir: str, want_sha: str):
    with open(os.path.join(site_dir, "manifest.json"),
              encoding="utf-8") as f:
        manifest = json.load(f)
    if manifest.get("content_hash") != want_sha:
        raise PermissionError(
            f"manifest hash diverged from approved payload: "
            f"{manifest.get('content_hash')} != {want_sha}")


def _request(method: str, url: str, token: str, **kw) -> dict:
    headers = kw.pop("headers", {})
    headers["Authorization"] = f"Bearer {token}"
    r = httpx.request(method, url, headers=headers,
                      timeout=TIMEOUT, **kw)
    r.raise_for_status()
    try:
        return r.json()
    except (ValueError, RecursionError):
        return {"raw": r.text}


def deploy(payload: dict, ctx: dict) -> dict:
    """Provider fn for kind 'page_deploy'."""
    site_dir = payload["site_dir"]
    _verify_manifest(site_dir, payload["manifest_sha"])
    data, zip_sha = deterministic_zip(site_dir)
    if zip_sha != payload["zip_sha"]:
        raise PermissionError(
            "zip hash diverged from approved payload — aborting deploy")
    token = token_from_env()
    if not token:
        out = os.path.join(ctx.get("private_dir", "data/private"),
                           "deploys",
                           f"{int(time.time())}-{zip_sha[:12]}.zip")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)
        return {"status": "completed", "dry_run": True, "zip": out,
                "zip_sha": zip_sha, "manifest_sha":
                payload["manifest_sha"]}
    resp = _request(
        "POST", f"{API}/sites/{payload['site_id']}/deploys", token,
        content=data, headers={"Content-Type": "application/zip"})
    return {"status": "completed", "dry_run": False,
            "deploy_id": resp.get("id"),
            "url": resp.get("ssl_url") or resp.get("deploy_url")
            or resp.get("url"), "state": resp.get("state"),
            "zip_sha": zip_sha,
            "manifest_sha": payload["manifest_sha"]}


def rollback(payload: dict, ctx: dict) -> dict:
    """Provider fn for kind 'page_rollback': restore a previous deploy
    (Netlify: PUT /sites/{id}/deploys/{deploy_id}/restore)."""
    token = token_from_env()
    if not token:
        return {"status": "completed", "dry_run": True,
                "would_restore": payload.get("deploy_id")}
    resp = _request(
        "PUT",
        f"{API}/sites/{payload['site_id']}/deploys/"
        f"{payload['deploy_id']}/restore", token)
    return {"status": "completed", "dry_run": False,
            "deploy_id": resp.get("id"), "state": resp.get("state"),
            "url": resp.get("ssl_url") or resp.get("url")}


def deploy_status(site_id: str, deploy_id: str,
                  token: str | None = None) -> dict:
    """Read-only — safe to poll, no authority needed."""
    token = token or token_from_env()
    if not token:
        return {"status": "unavailable", "reason": "no token"}
    resp = _request("GET", f"{API}/sites/{site_id}/deploys/"
                           f"{deploy_id}", token)
    return {"state": resp.get("state"),
            "url": resp.get("ssl_url") or resp.get("deploy_url"),
            "published_at": resp.get("published_at")}


def list_submissions(site_id: str, form_name: str | None = None,
                     token: str | None = None) -> list[dict]:
    """Read-only form submissions. The caller (ops.waitlist) checks the
    forms_pull grant first — this function itself does not authorize."""
    token = token or token_from_env()
    if not token:
        return []
    rows = _request("GET", f"{API}/sites/{site_id}/submissions", token)
    if not isinstance(rows, list):
        return []
    out = []
    for r in rows:
        if form_name and r.get("form_name") != form_name:
            continue
        data = r.get("data") or {}
        out.append({"source_id": f"netlify-form:{r.get('id')}",
                    "submitted_at": r.get("created_at"),
                    "email": data.get("email"),
                    "name": data.get("name"),
                    "consent": data.get("consent"),
                    "fields": {k: v for k, v in data.items()
                               if k not in ("email", "name", "consent")}})
    return out
