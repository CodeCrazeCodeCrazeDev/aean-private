"""go-live-preflight-v1: one-shot Gate-B readiness check.

Read-only; performs NO network call and mutates nothing. Reuses
`scripts/program_status.build_status` for env/contacts/approvals/
ledger state, then adds the site-manifest and copy-lint checks the
release gate needs before any live send/deploy is queued.

Output: {"go": bool, "checks": [...], "reasons": [...]}.
"""
from __future__ import annotations

import argparse
import json
import os

from scripts.program_status import build_status


def _site_checks(site_dir: str) -> list[dict]:
    """Landing manifest + copy lint. Missing dir -> fail closed."""
    checks = []
    manifest = os.path.join(site_dir, "manifest.json")
    checks.append({
        "id": "landing_manifest",
        "done": os.path.isfile(manifest),
        "detail": manifest if os.path.isfile(manifest)
        else "site/manifest.json absent — run build_landing.py"})
    try:
        from ops.copylint import lint
        findings = []
        for name in ("index.html", "thanks.html", "privacy.html"):
            p = os.path.join(site_dir, name)
            if os.path.isfile(p):
                with open(p, encoding="utf-8") as f:
                    findings += lint(f.read())
        checks.append({
            "id": "copy_lint",
            "done": not findings,
            "detail": f"{len(findings)} lint finding(s)" if findings
            else "landing copy clean"})
    except Exception as exc:
        checks.append({"id": "copy_lint", "done": False,
                       "detail": f"lint unavailable: {type(exc).__name__}"})
    return checks


def preflight(ventures_dir="data/ventures", private_dir="data/private",
              kernel_db="data/kernel-beta.sqlite", repo_root=".",
              site_dir="site", venture="aean-beta") -> dict:
    doc = build_status(ventures_dir, private_dir, kernel_db,
                       repo_root, venture)
    checks = list(doc["gate_b"]["checklist"])
    checks.append({
        "id": "not_paused",
        "done": not os.path.exists(
            os.path.join(private_dir, "PAUSED")),
        "detail": "data/private/PAUSED absent"
        if not os.path.exists(os.path.join(private_dir, "PAUSED"))
        else "PAUSED flag present — emergency stop active"})
    checks += _site_checks(site_dir)
    # go-live needs the inputs, not the full send loop: env creds,
    # >=1 contact, experiments reviewed, landing built+linted,
    # not paused. Sends/deploy/result are Gate-B exit items, not
    # preflight items.
    required = {"env_credentials", "contacts", "experiments_reviewed",
                "landing_manifest", "copy_lint", "not_paused"}
    by_id = {c["id"]: c for c in checks}
    go = all(by_id.get(k, {}).get("done") for k in required)
    reasons = [f"{k}: {by_id[k]['detail']}" for k in sorted(required)
               if not by_id.get(k, {}).get("done")]
    return {
        "protocol_id": "go-live-preflight-v1",
        "go": go,
        "checks": checks,
        "reasons": reasons,
        "mutates": False,
        "authorizes": False,
        "note": "preflight reports readiness only — every live send/"
                "deploy still needs a discrete operator approval",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--private-dir", default="data/private")
    ap.add_argument("--kernel-db", default="data/kernel-beta.sqlite")
    ap.add_argument("--repo-root", default=".")
    ap.add_argument("--site-dir", default="site")
    ap.add_argument("--venture", default="aean-beta")
    args = ap.parse_args(argv)
    from ops.ledger_read import VID_RE
    if not VID_RE.match(args.venture or ""):
        ap.error(f"invalid venture id: {args.venture!r}")
    print(json.dumps(preflight(
        args.ventures_dir, args.private_dir, args.kernel_db,
        args.repo_root, args.site_dir, args.venture),
        indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
