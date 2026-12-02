"""Corrected frozen wrapper for outcome-order-e2e-v2."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from scripts import outcome_order_e2e as base


ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "evaluation" / "outcome_order_e2e_v2"
PINNED = (
    "evaluation/outcome_order_e2e_v2/cases.json",
    "evaluation/outcome_order_e2e_v2/protocol.json",
    "ops/outcome_orders.py",
    "ops/outcome_order_screen.py",
    "scripts/outcome_order.py",
    "scripts/outcome_order_e2e.py",
    "scripts/outcome_order_e2e_v2.py",
)
FIXED_CONSENT_EXPIRY = 1893456000


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def freeze(suite: Path) -> dict:
    path = suite / "manifest.json"
    if path.exists():
        raise FileExistsError("suite is already frozen")
    manifest = {
        "protocol_id": "outcome-order-e2e-v2",
        "frozen_at": time.time(),
        "files": {name: _sha(ROOT / name) for name in PINNED},
    }
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return manifest


def verify(suite: Path) -> dict:
    manifest = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))
    mismatches = []
    for name, expected in manifest["files"].items():
        actual = _sha(ROOT / name)
        if actual != expected:
            mismatches.append({"file": name, "expected": expected, "actual": actual})
    return {"valid": not mismatches, "mismatches": mismatches,
            "protocol_id": manifest["protocol_id"]}


def _fixed_order(service, venture_id: int, key: str):
    return service.create_order(
        venture_id, "synthetic-manual-callback-plan", 1, "synthetic-customer",
        base._terms(consent_expires_at=FIXED_CONSENT_EXPIRY),
        idempotency_key=key)


def run(suite: Path, out: Path) -> dict:
    frozen = verify(suite)
    if not frozen["valid"]:
        raise RuntimeError("frozen v2 suite verification failed")
    base._order = _fixed_order
    report = base.run_suite(suite, out)
    report["protocol_id"] = "outcome-order-e2e-v2"
    report["frozen_verification"] = frozen
    report["harness_correction"] = {
        "fixed_consent_expires_at": FIXED_CONSENT_EXPIRY,
        "v1_failure_preserved": True,
    }
    (out / "results.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "verify", "run"))
    parser.add_argument("--suite", type=Path, default=SUITE)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        result = freeze(args.suite)
    elif args.command == "verify":
        result = verify(args.suite)
    else:
        if args.out is None:
            parser.error("run requires --out")
        result = run(args.suite, args.out)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
