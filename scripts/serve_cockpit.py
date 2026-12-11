"""Serve the founder cockpit on 127.0.0.1 — localhost only, never public.

    PYTHONPATH=. python scripts/serve_cockpit.py [--port 8765] \
        [--ventures data/ventures] [--private data/private]

First visit with no passphrase configured is the setup flow; the
hash lives in <private>/console.json (gitignored). The app is a
read-only viewer in Phase A — approvals arrive in Phase B.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default=DEFAULT_HOST,
                    help="bind address — keep this 127.0.0.1")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--ventures", default="data/ventures")
    ap.add_argument("--private", default="data/private")
    ap.add_argument("--principal", default="operator",
                    help="session principal id — must be a tenant "
                         "member when the kernel has owned ventures")
    a = ap.parse_args()
    if a.host not in ("127.0.0.1", "localhost", "::1"):
        ap.error("refusing to bind a public interface — the cockpit "
                 "is a local operator console")
    import uvicorn
    from cockpit import CockpitSettings, create_app
    app = create_app(CockpitSettings(ventures_dir=a.ventures,
                                     private_dir=a.private,
                                     principal_id=a.principal))
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
