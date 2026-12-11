"""Run the streaming CAUSEE public-file schema/action-outcome audit.

The script never emits row-level microdata.  Downloading the public CSV is an
explicit opt-in so acquisition remains distinguishable from schema analysis;
download does not resolve neural-training or commercial-use licensing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

from ops.causee_schema import PUBLIC_CSV_URL, scan_causee_csv
from ops.research_resources import atomic_write_json, preflight, resource_snapshot


def download_public_csv(path: str | Path) -> dict:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(PUBLIC_CSV_URL, headers={"User-Agent": "AEAN public schema audit"})
    digest = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(req, timeout=120) as response, open(target, "wb") as out:
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            digest.update(chunk)
            out.write(chunk)
            total += len(chunk)
    return {"url": PUBLIC_CSV_URL, "path": str(target), "bytes": total, "sha256": digest.hexdigest()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="data/tmp_causee_docs/CAUSEE_Wave12345_Public.csv")
    ap.add_argument("--out", default="NEURAL_ARCHITECTURE_RESEARCH/CAUSEE_PUBLIC_SCHEMA_AUDIT.json")
    ap.add_argument("--download-public-csv", action="store_true",
                    help="download the direct public CSV if the input is absent; does not grant reuse rights")
    args = ap.parse_args(argv)
    started = time.perf_counter()
    pre = preflight(".", min_ram_available_bytes=128 * 1024**2,
                    min_disk_free_bytes=32 * 1024**2, max_ram_used_percent=98.0)
    download = None
    path = Path(args.csv)
    if not path.exists() and args.download_public_csv:
        download = download_public_csv(path)
    if not path.exists():
        raise FileNotFoundError(f"CAUSEE CSV not found: {path}")
    report = scan_causee_csv(path)
    report["resource_preflight"] = pre
    report["resource_snapshot_after"] = resource_snapshot()
    report["runtime_wall_seconds"] = round(time.perf_counter() - started, 3)
    report["public_download"] = download
    report["access_and_use_boundary"] = {
        "file_acquisition": "direct public download without login or terms acceptance",
        "analysis_performed": "local read-only schema and aggregate temporal-linkage audit",
        "not_performed": [
            "neural model training",
            "commercial downstream use",
            "microdata redistribution",
            "row-level publication",
            "legal license determination",
        ],
        "license_position": "open-access/public-release language exists in the handbook, but exact neural-training and commercial-use permissions remain unresolved pending license review",
    }
    digest = atomic_write_json(args.out, report)
    print(json.dumps({
        "out": args.out,
        "sha256": digest,
        "input_sha256": report["input"]["sha256"],
        "rows_total": report["file_structure"]["rows_total"],
        "columns_total": report["file_structure"]["columns_total"],
        "unique_timed_nascent_actions": report["nascent_action_audit"]["unique_venture_action_instances_with_timing"],
        "verified_eligible_decisions": report["frozen_gate_assessment"]["verified_eligible_decisions"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
