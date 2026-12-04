#!/usr/bin/env bash
set -eu
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
P=${AEAN_REVIEW_PYTHON:-python}
exec "$P" -m pytest -q -ra -p pytest_timeout --timeout 900 \
  tests/test_authorization.py tests/test_security_governance_compliance.py tests/test_recovery.py \
  tests/test_tenant*.py tests/test_cockpit*.py tests/test_gate_a*.py \
  tests/test_cognitive_runtime.py tests/test_ucr16_contract.py tests/test_execution_binding.py \
  tests/test_payload_substitution_adversarial.py tests/test_portable_memory.py tests/test_restricted_profile_isolation.py \
  tests/test_jsonl_bridge.py tests/test_business_state.py tests/test_lifecycle_projection.py \
  tests/test_objective_pipeline.py tests/test_objective_workflow_cli.py tests/test_strategy_eval.py \
  tests/test_semantic_enhancement.py tests/test_brain_remote_controls.py tests/test_brain_fault_isolation.py \
  tests/test_research_loop.py tests/test_adaptation_promotion.py tests/test_adaptation_verification.py \
  tests/test_manifest_reproducibility.py tests/test_marketplace_brain_failure_drill.py tests/test_selection_pilot_protocol.py \
  tests/test_decision_spine.py tests/test_executive_decision_envelope.py tests/test_decision_envelope.py \
  tests/test_outcome_loop.py tests/test_outcome_to_decision.py tests/test_belief_summary.py tests/test_founder_tick.py \
  tests/test_operator.py tests/test_operator_time.py tests/test_venture_lifecycle.py tests/test_venture_metric_close.py
