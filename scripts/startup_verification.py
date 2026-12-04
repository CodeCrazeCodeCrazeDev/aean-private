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

    print("STARTUP VERIFIED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
