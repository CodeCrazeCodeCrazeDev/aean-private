"""Tests for the GitHub Actions governance CI workflow (G06) and lazy env exports."""

from __future__ import annotations

import importlib
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "governance-ci.yml"


def test_governance_ci_workflow_present_and_enforces_gates():
    assert WORKFLOW.is_file(), "missing .github/workflows/governance-ci.yml"
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "permissions:" in text and "contents: read" in text
    assert "fetch-depth: 0" in text
    assert "scripts/aean_constitution.py verify" in text
    assert "scripts/aean_constitution.py check-diff" in text
    assert "scripts/eco_supply_experiment.py verify" in text
    assert "tests/test_aean_constitution.py" in text
    assert "tests/test_eco_supply.py" in text
    assert "tests/test_contract_coverage.py" in text


def test_env_supply_network_imports_without_torch():
    # Subprocess with torch blocked verifies env/__init__.py does not eagerly import torch.
    code = (
        "import sys; sys.modules['torch'] = None; "
        "from env.supply_network import simulate_network, UNCHANGED_INTERVENTION; "
        "r = simulate_network(UNCHANGED_INTERVENTION, 'baseline_demand', 101); "
        "assert r['provenance'] == 'simulated'"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr


def test_env_lazy_exports_unknown_attribute_raises():
    env_mod = importlib.import_module("env")
    try:
        getattr(env_mod, "NON_EXISTENT_SYMBOL_XYZ")
    except AttributeError:
        pass
    else:
        raise AssertionError("expected AttributeError for unknown env symbol")
