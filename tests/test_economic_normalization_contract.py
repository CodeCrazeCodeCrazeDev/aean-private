import hashlib
import json
from pathlib import Path

import pytest


CONTRACT_PATH = Path("audit/economic_normalization_contract_v1.json")
CONTRACT_ID = "economic-normalization-contract-v1"
PENDING = pytest.mark.xfail(
    reason="automatic economic normalization/reduction is not implemented",
    strict=True,
)

CORE_VARIABLES = {
    "venture_status",
    "cash_recorded_minor",
    "cash_reconciled_minor",
    "monthly_revenue_recorded_minor",
    "monthly_cost_recorded_minor",
    "cash_reserve_required_minor",
    "operator_capacity_minutes_per_month",
    "committed_operator_minutes_per_month",
    "active_customers",
    "paying_customers",
    "qualified_leads",
    "open_customer_commitments",
    "delivery_capacity_units_per_month",
    "inventory_units",
    "unresolved_obligations_count",
    "contact_allowed",
    "regulatory_status",
}


def _contract():
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def _normalizer():
    from ops.business_state_normalization import build_business_state_payload

    return build_business_state_payload


def _request(**overrides):
    request = {
        "contract": CONTRACT_ID,
        "venture_scope": "aean-beta",
        "kernel_venture_id": "venture-aean-beta",
        "valid_at": "2026-12-01T23:59:59Z",
        "known_at": "2026-12-02T00:00:00Z",
        "accounting_period": "2026-11",
        "currency": "USD",
        "business_model": "b2b_service_no_inventory",
        "actor": "operator:test",
        "idempotency_key": "econ-norm-test",
        "data_basis": "synthetic_rehearsal",
        "scope_declarations": [],
    }
    request.update(overrides)
    return request


def _declaration(variable, scope_id="test-scope", *, complete=True):
    return {
        "scope_id": scope_id,
        "variable": variable,
        "selector": {"venture_scope": "aean-beta", "period": "2026-11"},
        "complete_scope": complete,
        "basis_ref": {
            "store": "sqlite:kernel",
            "record_kind": "kernel_artifact",
            "record_locator": "scope-declaration-test",
            "content_hash": "sha256:" + "0" * 64,
            "data_basis": "synthetic_rehearsal",
        },
        "declared_by": "operator:test",
        "declared_at": "2026-12-01T00:00:00Z",
        "valid_for_period": "2026-11",
    }


def _result(build, request, *, scope_reader=None):
    return build(
        request,
        source_state_reader=object(),
        source_scope_reader=scope_reader or object(),
    )


def test_contract_is_machine_readable_and_bounded():
    contract = _contract()
    assert contract["protocol_id"] == CONTRACT_ID
    assert contract["implemented"] is False
    assert contract["status"] == "proposed_design_gate_unimplemented"
    assert contract["authority"]["mutates_source_records"] is False
    assert contract["authority"]["writes_business_state"] is False
    assert contract["authority"]["migrates_or_backfills"] is False
    assert contract["authority"]["authorizes_external_actions"] is False
    assert contract["authority"]["normalizer_may_call_append_version"] is False
    assert contract["operator_acceptance"]["accepted"] is False


def test_contract_maps_every_business_state_variable_exactly_once():
    mapping = _contract()["variable_source_map"]
    assert set(mapping) == CORE_VARIABLES
    for variable, rule in mapping.items():
        assert rule["logical_scope"]
        assert rule["physical_readers"]
        assert rule["reduction"]
        assert rule["completeness"]
        assert rule["conflict_policy"]
        assert rule["fallback"]
        assert variable not in rule["fallback"] or rule["fallback"]


def test_every_scope_has_explicit_reader_and_fail_closed_status():
    allowed = set(_contract()["physical_reader_statuses"])
    for variable, rule in _contract()["variable_source_map"].items():
        for reader in rule["physical_readers"]:
            assert reader["status"] in allowed, (variable, reader)
            assert reader["store"].startswith(("sqlite:", "jsonl:", "private:"))
            assert reader["resource"]
            assert reader["record_kinds"]
            assert reader["selector"]
        assert "unknown" in rule["fallback"] or "reject" in rule["fallback"]


def test_request_result_and_scope_declaration_shapes_are_explicit():
    contract = _contract()
    for field in (
        "valid_at",
        "known_at",
        "accounting_period",
        "currency",
        "scope_declarations",
    ):
        assert field in contract["request_shape"]["required_fields"]
    for field in (
        "scope_id",
        "variable",
        "selector",
        "complete_scope",
        "basis_ref",
        "declared_by",
        "declared_at",
    ):
        assert field in contract["scope_declaration_shape"]["required_fields"]
    for field in (
        "source_manifest",
        "scope_snapshots",
        "unresolved_scopes",
        "conflicts",
        "reconciliation_status",
    ):
        assert field in contract["result_shape"]["required_fields"]
    assert "sha256" in contract["source_scope_snapshot_shape"]["tip_fingerprint_rule"]
    assert contract["temporal_rules"]["period_semantics"]
    assert "independence_token" in " ".join(contract["payload_invariants"])
    assert "verification_status" in " ".join(contract["payload_invariants"])


def test_contract_preserves_unknown_conflict_staleness_and_boundaries():
    contract = _contract()
    rules = contract["accounting_reduction_rules"]
    assert "otherwise unknown" in rules["zero_rule"]
    assert "never a fabricated value" in rules["missing_reader_rule"]
    assert "conflicted" in rules["conflict_rule"]
    assert "corrected/withdrawn/superseded" in rules["staleness_rule"]
    assert "lifecycle projections" in rules["projection_rule"]
    assert any("external actions" in item for item in contract["non_goals"])
    assert any("autonomous" in item for item in contract["non_goals"])
    assert any("cross-store atomic" in item for item in contract["non_goals"])


@PENDING
def test_normalizer_returns_deterministic_draft_without_source_or_state_writes():
    build = _normalizer()
    request = _request(scope_declarations=[_declaration("cash_recorded_minor")])
    first = _result(build, request)
    second = _result(build, dict(request))
    assert first["status"] == "ready_for_operator_review"
    assert first["mutates"] is False
    assert first["writes_business_state"] is False
    assert first["authorizes"] is False
    assert first["normalization_run_id"] == second["normalization_run_id"]
    assert first["payload"]["state_hash"] == second["payload"]["state_hash"]
    assert first["source_manifest"]["contract"] == "business-state-ownership-contract-v1"


@PENDING
def test_journal_reduction_uses_posted_reversal_aware_lines_without_double_counting():
    build = _normalizer()
    request = _request(
        scope_declarations=[
            _declaration("cash_recorded_minor"),
            _declaration("monthly_revenue_recorded_minor"),
            _declaration("monthly_cost_recorded_minor"),
        ]
    )
    result = _result(build, request)
    variables = result["payload"]["variables"]
    assert variables["cash_recorded_minor"]["unit"] == "minor_units"
    assert variables["cash_recorded_minor"]["epistemic_basis"] == "observed"
    assert "reversal" in result["scope_snapshots"]["finance.posted_journal.cash_balance.USD.2026-12-01T23:59:59Z"]["algorithm_note"]
    assert result["payload"]["manifest"]["financial_inputs"]


@PENDING
def test_incomplete_or_empty_scopes_emit_unknown_not_zero():
    build = _normalizer()
    request = _request(scope_declarations=[])
    result = _result(build, request)
    assert result["status"] == "blocked"
    assert result["payload"] is None or result["payload"]["variables"]["cash_recorded_minor"]["unknown_status"] == "unknown"
    assert result["unresolved_scopes"]


@PENDING
def test_conflicting_independent_scope_values_fail_closed_or_stay_conflicted():
    build = _normalizer()
    request = _request(
        scope_declarations=[_declaration("operator_capacity_minutes_per_month")]
    )
    result = _result(build, request)
    variable = result["payload"]["variables"]["operator_capacity_minutes_per_month"]
    assert variable["unknown_status"] in {"conflicted", "unknown"}
    assert variable["value"] is None
    assert result["conflicts"]


@PENDING
def test_stale_corrected_withdrawn_or_superseded_sources_cannot_emit_fresh_draft():
    build = _normalizer()
    request = _request(scope_declarations=[_declaration("cash_recorded_minor")])
    result = _result(build, request)
    assert result["status"] == "failed_closed"
    assert result["unresolved_scopes"]
    assert any(row["reader_status"] != "active" for row in result["unresolved_scopes"])


@PENDING
def test_simulation_forecast_scenario_and_lifecycle_sources_cannot_populate_actuals():
    build = _normalizer()
    request = _request(scope_declarations=[_declaration("cash_recorded_minor")])
    result = _result(build, request)
    for name, variable in result["payload"]["variables"].items():
        assert variable["epistemic_basis"] not in {"simulated", "counterfactual"}
        for ref in variable.get("source_refs") or []:
            assert ref["data_basis"] == request["data_basis"]
            assert ref["record_kind"] not in {
                "forecast_artifact",
                "scenario_output",
                "simulation_artifact",
                "lifecycle_position_snapshot",
            }


@PENDING
def test_private_contact_scope_remains_alias_hash_only_and_fail_closed():
    build = _normalizer()
    request = _request(
        contact_scope_label="aean-beta-contacts",
        scope_declarations=[_declaration("qualified_leads"), _declaration("contact_allowed")],
    )
    result = _result(build, request)
    payload_text = json.dumps(result["payload"], sort_keys=True)
    assert "@" not in payload_text
    assert result["payload"]["variables"]["contact_allowed"]["unknown_status"] in {"known", "unknown"}
    assert result["payload"]["variables"]["qualified_leads"]["source_refs"]


@PENDING
def test_mixed_currency_financial_scope_fails_closed():
    build = _normalizer()
    request = _request(currency="USD", scope_declarations=[_declaration("cash_recorded_minor")])
    result = _result(build, request)
    assert result["status"] == "failed_closed"
    assert "mixed_currency" in result["conflicts"] or "mixed currency" in json.dumps(result["warnings"]).lower()


@PENDING
def test_normalizer_never_writes_business_state_or_authorizes_actions():
    build = _normalizer()
    result = _result(build, _request(scope_declarations=[_declaration("venture_status")]))
    assert result["writes_business_state"] is False
    assert result["authorizes"] is False
    assert result["mutates"] is False
    assert "append_version" not in result
    assert result["payload"]["actor"] == "operator:test"


@PENDING
def test_deterministic_replay_uses_scope_tips_and_request_fingerprint():
    build = _normalizer()
    request = _request(scope_declarations=[_declaration("cash_recorded_minor")])
    result = _result(build, request)
    request_fingerprint = hashlib.sha256(
        json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert result["request_fingerprint"].endswith(request_fingerprint[-16:])
    assert result["scope_snapshots"]
    assert all(row["tip_fingerprint"].startswith("sha256:") for row in result["scope_snapshots"].values())
