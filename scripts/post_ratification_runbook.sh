#!/usr/bin/env bash
# Post-ratification acceptance runbook — execute ONLY after Codex publishes
# INVENTORY_RATIFIED. Run from a scratch parent dir beside aean-integration.
# Usage: bash scripts/post_ratification_runbook.sh <ratified-record-commit>
set -eu
CANDIDATE=5e53fe6d49366e6779930edcaab3722da59f4b3a
echo "STEP 1: verify ratification record hashes manually before running this"
echo "STEP 2: clean checkout at candidate"
echo "  git clone --no-hardlinks aean-integration aean-final-verify"
echo "  cd aean-final-verify && git checkout $CANDIDATE"
echo "STEP 3: fresh venv"
echo "  uv venv --python 3.11 .venv"
echo "  uv pip install --python .venv/Scripts/python.exe --extra-index-url https://download.pytorch.org/whl/cpu -r release/requirements-v1.txt pytest==9.1.0 pytest-timeout==2.4.0"
echo "STEP 4: ratified 698-node sweep — node list from inventory"
echo "  PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 .venv/Scripts/python.exe -m pytest -q -ra -p pytest_timeout --timeout 900 \$(python -c \"import json;print(' '.join(sorted(set(n.split('::')[0] for n in json.load(open('release/mandatory_release_inventory_v1.json'))['test_node_ids']))))\")"
echo "STEP 5: pristine check: git status --porcelain must be empty for covered paths"
echo "STEP 6: attestation generation with lane commands + exit codes"
echo "STEP 7: publish logs (git add -f), attestation, final handoff"
