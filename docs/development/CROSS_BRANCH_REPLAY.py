"""Replay Devin's frozen UCR manifests from its checkout on Linux."""

import argparse
import json
import resource
from pathlib import Path
from types import SimpleNamespace

import psutil

from scripts import ucr_lifecycle_qualification as suite


class LinuxProcessMeasurement:
    def __init__(self):
        self.process = psutil.Process()

    def cpu_times(self):
        return self.process.cpu_times()

    def memory_info(self):
        peak_rss_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return SimpleNamespace(peak_wset=peak_rss_kib * 1024)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    suite.psutil = SimpleNamespace(Process=LinuxProcessMeasurement)
    for name in ("lifecycle", "evidence_adjustment", "outcome_decision", "learning_transfer"):
        result = suite.run_manifest(Path(f"audit/ucr_{name}_scenarios_v1.json"))
        result["scope_limits"][-1] = (
            "On Linux, peak_wset_bytes contains cumulative process peak RSS."
        )
        (args.output / f"{name}.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
        print(name, result["scenarios_passed"], result["scenario_count"])
