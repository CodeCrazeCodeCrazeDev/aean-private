"""Reproduce the Linux reporter error and run the mapped cases diagnostically."""
import argparse
import json
import resource
import traceback
from pathlib import Path
from types import SimpleNamespace

from scripts import ucr16_lifecycle_runner as runner


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    try:
        runner.run_original_contract()
    except AttributeError as exc:
        if "peak_wset" not in str(exc):
            raise
        (output / "lifecycle_native.log").write_text(traceback.format_exc())
    else:
        raise SystemExit("The native reporting defect did not reproduce.")

    def process():
        return SimpleNamespace(memory_info=lambda: SimpleNamespace(
            peak_wset=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        ))

    runner.psutil = SimpleNamespace(Process=process)
    result = runner.run_original_contract()
    result["independent_harness_note"] = (
        "Linux diagnostic only: substitute Linux ru_maxrss bytes for Windows peak_wset in reporter"
    )
    (output / "lifecycle_linux_diagnostic.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
