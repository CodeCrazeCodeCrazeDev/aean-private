"""The experimental neural runtime must not be a commerce dependency."""
from __future__ import annotations

from pathlib import Path
import os
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def test_marketplace_and_outcome_orders_import_without_torch():
    code = (
        "import sys; "
        "import aean.local_model_v2; "
        "import ops.outcome_package; "
        "import ops.outcome_orders; "
        "assert 'torch' not in sys.modules"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env,
        capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0, result.stderr


def test_lightweight_public_config_export_is_lazy():
    code = (
        "import sys; import aean; "
        "assert 'torch' not in sys.modules; "
        "from aean import aean_tiny; aean_tiny(); "
        "assert 'torch' not in sys.modules"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env,
        capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0, result.stderr
