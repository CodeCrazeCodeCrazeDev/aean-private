#!/usr/bin/env bash
# Run from a clean detached candidate checkout. Use an isolated Python 3.11 venv.
set -eu
E=$(cd "$(dirname "$0")" && pwd)
OUT=${1:?provide an output directory outside the candidate}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
test "$(git rev-parse HEAD)" = 25fe0304d11a083c833aa4526170c2c552a1afb7
test -z "$(git status --porcelain)"
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
P=${AEAN_REVIEW_PYTHON:-python}
run() {
  local name=$1
  shift
  local result=0
  "$@" > "$OUT/$name.log" 2>&1 || result=$?
  printf '%s %s\n' "$name" "$result" >> "$OUT/exit_codes.txt"
}
: > "$OUT/exit_codes.txt"
run focused "$P" -m pytest -q -ra tests/test_execution_binding.py tests/test_payload_substitution_adversarial.py tests/test_portable_memory.py tests/test_ucr16_contract.py
run lifecycle "$P" scripts/ucr16_lifecycle_runner.py --output "$OUT/lifecycle.json"
run startup bash "$E/../../startup.sh"
run manifest "$P" scripts/verify_release_manifest.py
"$P" "$E/reproduce.py" > "$OUT/identity_and_behavior.json"
"$P" "$E/observe_binding.py" > "$OUT/binding_observation.json"
"$P" "$E/verify_repins.py" > "$OUT/repins.json"
"$P" scripts/gate_a_status.py status > "$OUT/gate-a.json"
run full "$P" -m pytest tests -p pytest_timeout --timeout 900 -q -ra
run mandatory bash "$E/run_mandatory.sh"
"$P" "$E/reconcile_regression.py" "$E/../../clean_regression.log" "$OUT/full.log" > "$OUT/regression_reconciliation.json"
