"""Startup verification for the AEAN restricted release.

Performs the exact cold-start probe required by the mandatory release
inventory: import chain, runtime construction and cockpit application
construction. Exits non-zero on any failure. Read-only: constructs objects
in memory only, opens no external connections and writes nothing.

Usage: PYTHONPATH=. python scripts/startup_verification.py
"""
import sys


def main() -> int:
    # 1. Import chain — every mandatory runtime module must import cleanly.
    from scripts.runtime_module_closure import closure  # noqa: PLC0415
    import json  # noqa: PLC0415
    inventory = json.load(open("release/mandatory_release_inventory_v1.json",
                               encoding="utf-8"))
    modules = inventory["required_runtime_modules"]["static_import_closure"]
    import importlib  # noqa: PLC0415
    failures = []
    for path in modules:
        if not path.endswith(".py") or path.startswith("scripts/"):
            continue
        mod = path[:-3].replace("/", ".")
        if mod.endswith(".__init__"):
            mod = mod[:-9]
        try:
            importlib.import_module(mod)
        except Exception as exc:  # noqa: BLE001 — report, never swallow
            failures.append((mod, str(exc)))
    if failures:
        for mod, exc in failures:
            print(f"import chain: FAIL {mod}: {exc}")
        return 1
    print("import chain: OK")

    # 2. Runtime construction — the restricted operator runtime constructs.
    import tempfile  # noqa: PLC0415
    import os  # noqa: PLC0415
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    with tempfile.TemporaryDirectory() as ws:
        from ops.kernel import Operator  # noqa: PLC0415
        from ops.tool_registry import TrustedToolRegistry  # noqa: PLC0415
        from ops.cognitive_runtime import UnifiedCognitiveRuntime  # noqa: PLC0415
        op = Operator(os.path.join(ws, "startup.sqlite"))
        vid = op.create_venture("startup-verification")
        reg = TrustedToolRegistry(op)
        UnifiedCognitiveRuntime(op, os.path.join(ws, "ws.jsonl"), vid, reg)
        op.db.close()
    print("runtime construction: OK")

    # 3. Cockpit application construction.
    from cockpit import CockpitSettings, create_app  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as ws:
        create_app(CockpitSettings(ventures_dir=os.path.join(ws, "ventures"),
                                   private_dir=os.path.join(ws, "private"),
                                   kernel_db=os.path.join(ws, "kernel.sqlite"),
                                   marketplace_dir=os.path.join(ws, "marketplace")))
    print("cockpit app construction: OK")

    # 4. Localhost response — serve on 127.0.0.1 and answer a real request.
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415
    import uvicorn  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as ws:
        app = create_app(CockpitSettings(
            ventures_dir=os.path.join(ws, "ventures"),
            private_dir=os.path.join(ws, "private"),
            kernel_db=os.path.join(ws, "kernel.sqlite"),
            marketplace_dir=os.path.join(ws, "marketplace")))
        import socket  # noqa: PLC0415
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        config = uvicorn.Config(app, host="127.0.0.1", port=port,
                                log_level="error")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.time() + 15
        answered = False
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/", timeout=2) as resp:
                    answered = resp.status in (200, 302, 307)
                    break
            except Exception:  # noqa: BLE001 — server still starting
                time.sleep(0.3)
        server.should_exit = True
        thread.join(timeout=5)
    if not answered:
        print("localhost response: FAIL — no answer from 127.0.0.1 server")
        return 1
    print("localhost response: OK")

    # 5. Public-bind refusal — the serving entrypoint must refuse public hosts.
    import subprocess  # noqa: PLC0415
    refusal = subprocess.run(
        [sys.executable, "scripts/serve_cockpit.py", "--host", "0.0.0.0"],
        capture_output=True, text=True, timeout=30)
    if refusal.returncode == 0 or "refusing to bind" not in (
            refusal.stderr + refusal.stdout):
        print("public-bind refusal: FAIL — public bind was not refused")
        return 1
    print("public-bind refusal: OK")

    # 6. Restricted operating mode — the frozen manifest declares it and no
    #    live-provider credentials are present in this environment.
    manifest = json.load(open("release/release_manifest_v1.json",
                              encoding="utf-8"))
    mode = manifest.get("operating_mode", {})
    restrictions = [
        mode.get("neural_planning", "").startswith("SUSPENDED"),
        "L1" in mode.get("autonomy_ceiling", ""),
    ]
    provider_keys = [k for k in os.environ
                     if k.startswith(("OPENAI", "ANTHROPIC", "NANBEIGE"))
                     and os.environ[k]]
    if not all(restrictions):
        print("restricted operating mode: FAIL — manifest operating_mode does "
              "not declare the restricted profile")
        return 1
    if provider_keys:
        print(f"restricted operating mode: FAIL — live provider keys present: "
              f"{provider_keys}")
        return 1
    print("restricted operating mode: OK")

    print("STARTUP VERIFIED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
