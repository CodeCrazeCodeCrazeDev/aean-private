"""Semantic contract tests for canonical business-state ownership.

These tests enforce the accepted v1 ownership boundary. Passing them means the
local kernel-SQLite owner implements the contract semantics; it does not qualify
production use, migration, cross-store recovery, external action, or real-world
economic competence.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from ops.canonical_ownership import OWNERSHIP
from ops.kernel import Operator


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "audit" / "business_state_ownership_contract_v1.json"
BASE = "2026-12-01T00:00:00+00:00"
LATER = "2026-12-01T00:01:00+00:00"


def _contract() -> dict:
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def _source_ref(venture: str = "contract-v", locator: str = "fin:1",
                *, record_kind: str = "financial_journal_entry",
                value_token: str = "independent-a") -> dict:
    return {
        "store": "sqlite:kernel",
        "record_kind": record_kind,
        "record_locator": locator,
        "venture_scope": venture,
        "data_basis": "real_venture_records",
        "content_hash": "sha256:" + hashlib.sha256(
            value_token.encode("utf-8")).hexdigest(),
        "observed_at": BASE,
        "known_at": BASE,
        "independence_token": value_token,
    }


def _value(value, *, units=None, basis="reported_by_source",
           unknown_status="known", source_refs=None, currency=None,
           observed_at=BASE, known_at=BASE) -> dict:
    refs = source_refs if source_refs is not None else [_source_ref()]
    result = {
        "value": value,
        "unknown_status": unknown_status,
        "units": units,
        "currency": currency,
        "epistemic_basis": basis,
        "verification_status": "unverified",
        "source_refs": refs,
        "derivation": {
            "kind": "direct_copy",
            "method": "single_source",
            "inputs": [ref["record_locator"] for ref in refs],
        },
        "observed_at": observed_at,
        "known_at": known_at,
        "valid_for_period": {"period_start": BASE, "period_end": LATER},
        "freshness": {"as_of": BASE, "max_age_seconds": 86400},
    }
    if not refs:
        result["derivation"] = {
            "kind": "no_evidence",
            "method": "missing",
            "inputs": [],
        }
    if unknown_status == "unknown":
        result["unknown_reason"] = "no complete authoritative source scope"
    return result


def _money(value: int, locator: str = "fin:1", *,
           record_kind: str = "financial_journal_entry",
           units: str = "currency_minor") -> dict:
    return _value(
        value,
        units=units,
        currency="USD",
        source_refs=[_source_ref(locator=locator, record_kind=record_kind)],
    )


def _count(value: int, locator: str, *,
           record_kind: str = "financial_journal_entry") -> dict:
    return _value(value, units="count", source_refs=[
        _source_ref(locator=locator, record_kind=record_kind)])


def _minutes(value: int, locator: str, *,
             record_kind: str = "financial_journal_entry") -> dict:
    return _value(value, units="minutes_per_month", source_refs=[
        _source_ref(locator=locator, record_kind=record_kind)])


def _core_variables() -> dict:
    return {
        "venture_status": _value("active", source_refs=[
            _source_ref(locator="venture:1", record_kind="kernel_ventures_row")]),
        "cash_recorded_minor": _money(10_000, "fin:cash-recorded"),
        "cash_reconciled_minor": _value(
            None, units="currency_minor", currency="USD", basis="missing",
            unknown_status="unknown", source_refs=[]),
        "monthly_revenue_recorded_minor": _money(
            0, "fin:revenue", units="currency_minor_per_month"),
        "monthly_cost_recorded_minor": _money(
            2_000, "fin:cost", units="currency_minor_per_month"),
        "cash_reserve_required_minor": _money(
            5_000, "operator:reserve", record_kind="operator_operating_constraint_record"),
        "operator_capacity_minutes_per_month": _minutes(
            4_000, "operator:capacity",
            record_kind="dated_operator_operating_constraint_record"),
        "committed_operator_minutes_per_month": _minutes(
            1_000, "operator:committed", record_kind="work_commitment_record"),
        "active_customers": _count(
            0, "commercial:active", record_kind="customer_relationship_record"),
        "paying_customers": _count(
            0, "commercial:paying", record_kind="verified_commercial_payment_event"),
        "qualified_leads": _count(
            0, "commercial:leads", record_kind="commercial_qualification_record"),
        "open_customer_commitments": _count(
            0, "commercial:commitments", record_kind="commercial_obligation"),
        "delivery_capacity_units_per_month": _value(
            4, units="units_per_month", source_refs=[
                _source_ref(locator="ops:delivery-capacity",
                            record_kind="operator_capacity_declaration")]),
        "inventory_units": _value(
            None, units="count", basis="missing", unknown_status="unknown",
            source_refs=[]),
        "unresolved_obligations_count": _count(
            0, "ops:obligations", record_kind="financial_obligation"),
        "contact_allowed": _value(False, source_refs=[
            _source_ref(locator="consent:scope",
                        record_kind="operator_approved_contact_scope")]),
        "regulatory_status": _value("not_reviewed", source_refs=[
            _source_ref(locator="regulatory:status",
                        record_kind="operator_regulatory_review_record")]),
    }


def _completeness_entries(variables: dict) -> list:
    complete_variables = (
        "cash_recorded_minor", "monthly_revenue_recorded_minor",
        "monthly_cost_recorded_minor", "committed_operator_minutes_per_month",
        "active_customers", "paying_customers", "qualified_leads",
        "open_customer_commitments", "unresolved_obligations_count",
    )
    entries = []
    for name in complete_variables:
        if name not in variables:
            continue
        refs = variables[name]["source_refs"]
        entries.append({
            "variable": name,
            "scope_id": "scope:" + name,
            "complete_scope": True,
            "basis_ref": refs[0]["record_locator"] if refs else None,
        })
    return entries


def _manifest_sources(variables: dict) -> list:
    rows = []
    seen = set()
    for variable in variables.values():
        for ref in variable["source_refs"]:
            key = (ref["store"], ref["record_kind"], ref["record_locator"])
            if key in seen:
                continue
            seen.add(key)
            rows.append({
                "source_ref": ref,
                "tip_fingerprint": ref["content_hash"],
                "read_at": LATER,
                "scope_complete": True,
            })
    return rows


def _payload(**overrides) -> dict:
    variables = _core_variables()
    payload = {
        "valid_at": BASE,
        "known_at": LATER,
        "actor": "operator",
        "idempotency_key": "bs-contract-test-1",
        "variables": variables,
        "belief_distributions": {},
        "assumptions": {},
        "constraints": {},
        "evidence_refs": [],
        "entity_refs": [],
        "data_basis": "real_venture_records",
        "simulation_basis": {
            "contains_simulated_state": False,
            "simulation_refs": [],
            "actual_state_basis": "source_backed",
        },
        "source_manifest": {
            "contract": "business-state-ownership-contract-v1",
            "normalization_rules": "v1",
            "sources": [],
        },
    }
    for key, value in overrides.items():
        if key == "variables":
            payload[key] = copy.deepcopy(value)
        else:
            payload[key] = value
    manifest = payload["source_manifest"]
    if not manifest.get("sources"):
        manifest["sources"] = _manifest_sources(payload["variables"])
    if "completeness" not in manifest:
        manifest["completeness"] = _completeness_entries(payload["variables"])
    return payload


class _SourceStateReader:
    """Controllable read-only source-state adapter for reconciliation tests."""

    def __init__(self):
        self.tips = {}
        self.withdrawn = set()

    def read(self, source_ref: dict) -> dict:
        locator = source_ref["record_locator"]
        if locator in self.withdrawn:
            return {"status": "withdrawn", "tip": source_ref.get("content_hash")}
        return {
            "status": "active",
            "tip": self.tips.get(locator, source_ref.get("content_hash")),
        }


def _service(op: Operator, source_state_reader=None, fault_injector=None):
    from ops.business_state import BusinessStateService
    for row in op.db.execute("SELECT id FROM ventures").fetchall():
        op.grant(row["id"], "business_state:write", 1, "operator")
        op.grant(row["id"], "business_state:read", 1, "operator")
    kwargs = {"source_state_reader": source_state_reader or _SourceStateReader()}
    if fault_injector is not None:
        kwargs["fault_injector"] = fault_injector
    return BusinessStateService(op, **kwargs)


def test_contract_is_machine_readable_and_bounded():
    contract = _contract()

    assert contract["protocol_id"] == "business-state-ownership-contract-v1"
    assert contract["status"] == "implemented_scoped_unqualified"
    assert contract["implemented"] is True
    assert contract["implementation_allowed_before_operator_acceptance"] is False
    assert contract["authority"]["mutates_existing_records"] is False
    assert contract["authority"]["authorizes_external_actions"] is False
    assert contract["authority"]["authorizes_model_self_writes"] is False
    assert "does not qualify migration" in contract["claim_boundary"]
    assert "external action" in contract["claim_boundary"]
    assert contract["migration_backfill_contract"]["v1_behavior"] == "no automatic migration or backfill"
    assert "explicit absent result" in contract["migration_backfill_contract"]["pre_first_version_as_of"]
    permissions = contract["permission_contract"]
    assert permissions["write_action"] == "business_state:write"
    assert permissions["read_action"] == "business_state:read"
    assert permissions["initial_writer_principals"] == ["operator"]
    assert permissions["model_principals_may_write"] is False
    assert permissions["self_grant_prohibited"] is True


def test_contract_extends_business_state_interface_and_preserves_unknowns():
    contract = _contract()
    required = set(contract["required_interface_fields"])

    for field in (
            "state_version", "variables", "belief_distributions", "assumptions",
            "constraints", "evidence_refs", "valid_at", "simulation_basis"):
        assert field in required
    for field in ("venture_id", "input_fingerprint", "source_manifest",
                  "unknowns", "conflicts", "reconciliation_status", "data_basis"):
        assert field in required

    invariants = "\n".join(contract["variable_value_shape"]["invariants"])
    assert "never be serialized as zero" in invariants
    assert "derivation never upgrades" in invariants
    assert "simulated and counterfactual values are prohibited" in invariants
    assert "unknown" in contract["variable_value_shape"]["unknown_statuses"]
    assert "conflicted" in contract["variable_value_shape"]["unknown_statuses"]
    assert "stale" in contract["variable_value_shape"]["unknown_statuses"]


def test_contract_defines_one_owner_without_claiming_cross_store_atomicity():
    contract = _contract()
    owner = contract["ownership_decision"]

    assert owner["canonical_owner"] == "sqlite:kernel.business_state"
    assert owner["single_write_path"] == \
        "ops.business_state.BusinessStateService.append_version"
    assert owner["single_read_path"] == \
        "ops.business_state.BusinessStateService.current"
    assert len(owner["logical_tables"]) >= 4
    assert any("lifecycle-position" in item["candidate"]
               for item in owner["rejected_owner_candidates"])

    write_semantics = "\n".join(contract["write_semantics"])
    assert "does not claim atomic cross-store writes" in write_semantics
    assert "alter source evidence" in write_semantics
    assert contract["non_goals"]
    assert "unifying or merging all stores" in contract["non_goals"]


def test_core_variable_floor_is_present_and_explicitly_unknown_aware():
    contract = _contract()
    variables = {item["name"]: item for item in contract["core_variables"]}

    expected = {
        "venture_status", "cash_recorded_minor", "cash_reconciled_minor",
        "monthly_revenue_recorded_minor", "monthly_cost_recorded_minor",
        "cash_reserve_required_minor", "operator_capacity_minutes_per_month",
        "committed_operator_minutes_per_month", "active_customers",
        "paying_customers", "qualified_leads", "open_customer_commitments",
        "delivery_capacity_units_per_month", "inventory_units",
        "unresolved_obligations_count", "contact_allowed", "regulatory_status",
    }
    assert expected <= set(variables)
    assert all(item["required_key"] is True for item in variables.values())
    assert variables["cash_reconciled_minor"]["unknown_allowed"] is True
    assert "not an externally reconciled" in \
        variables["cash_recorded_minor"]["meaning"]
    assert len(expected) == len(variables)


def test_contract_binds_normalization_zero_and_auxiliary_semantics():
    contract = _contract()
    core = {item["name"] for item in contract["core_variables"]}
    rules = contract["normalization_rule_contract"]
    derivations = rules["variable_derivations"]

    assert core == set(derivations)
    assert "completeness" in rules["negative_zero_rule"]
    assert "synthetic" in rules["fixture_rule"]
    assert "not compute it from unreconciled" in \
        derivations["cash_reconciled_minor"]["derivation"]
    assert "never inferred from lifecycle stage" in \
        derivations["venture_status"]["derivation"]
    assert "payment claims alone are insufficient" in \
        derivations["paying_customers"]["derivation"]

    consistency = "\n".join(contract["envelope_consistency_invariants"])
    assert "zero count or zero money amount" in consistency
    assert "disjoint semantic roles" in consistency
    assert "synthetic, demo, simulated" in consistency
    for shape in ("assumptions", "belief_distributions", "constraints", "forecasts"):
        assert shape in contract["auxiliary_record_shapes"]
    assert "not the variable value itself" in \
        contract["auxiliary_record_shapes"]["belief_distributions"]["invariant"]
    assert "fail closed" in \
        contract["auxiliary_record_shapes"]["constraints"]["invariant"]


def test_registry_declares_exactly_one_kernel_business_state_owner():
    entry = copy.deepcopy(OWNERSHIP["business_state"])

    assert entry["status"] == "scoped"
    assert len(entry["authoritative_scopes"]) == 1
    scope = entry["authoritative_scopes"][0]
    assert scope["backend"] == "sqlite"
    assert scope["owner"] == "sqlite:kernel.business_state"
    assert scope["write_path"] == "ops.business_state.BusinessStateService.append_version"
    assert entry["derived_or_projected"]
    assert any("lifecycle" in item for item in entry["derived_or_projected"])


def test_append_only_version_chain_and_idempotent_retry():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)

    assert service.current(vid, principal_id="operator")["status"] == "absent"
    assert service.as_of(vid, "2026-11-30T00:00:00+00:00",
                         principal_id="operator")["status"] == "absent"

    first = service.append_version(vid, **_payload())
    retry = service.append_version(vid, **_payload())
    assert retry["state_version"] == first["state_version"] == 1
    assert retry["state_hash"] == first["state_hash"]
    assert service.version_count(vid, principal_id="operator") == 1

    changed = _payload(idempotency_key="bs-contract-test-1")
    changed["variables"]["qualified_leads"]["value"] = 1
    with pytest.raises(ValueError):
        service.append_version(vid, **changed)

    second_payload = _payload(
        idempotency_key="bs-contract-test-2",
        valid_at=LATER,
        known_at="2026-12-01T00:02:00+00:00",
    )
    second_payload["variables"]["qualified_leads"]["value"] = 1
    second = service.append_version(vid, **second_payload)
    assert second["state_version"] == 2
    assert second["supersedes"] == first["state_hash"]
    assert second["previous_state_hash"] == first["state_hash"]

    current = service.current(vid, principal_id="operator")
    assert current["state_version"] == 2
    assert current["contract"] == "business-state-ownership-contract-v1"
    assert current["variables"]["qualified_leads"]["value"] == 1


def test_unknown_is_not_zero_and_every_known_value_has_provenance():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)

    bad_unknown = _core_variables()
    bad_unknown["cash_reconciled_minor"] = _value(
        0, units="currency_minor", currency="USD", basis="missing",
        unknown_status="unknown", source_refs=[])
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=bad_unknown))

    missing_key = _core_variables()
    del missing_key["cash_reconciled_minor"]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=missing_key))

    no_provenance = _core_variables()
    no_provenance["active_customers"]["source_refs"] = []
    no_provenance["active_customers"]["unknown_status"] = "known"
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=no_provenance))

    no_reason = _core_variables()
    del no_reason["cash_reconciled_minor"]["unknown_reason"]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=no_reason, idempotency_key="missing-unknown-reason"))

    mismatched_derivation = _core_variables()
    mismatched_derivation["cash_recorded_minor"]["derivation"]["inputs"] = [
        "fin:unreferenced"]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=mismatched_derivation,
            idempotency_key="mismatched-derivation"))

    missing_derivation_inputs = _core_variables()
    missing_derivation_inputs["cash_recorded_minor"]["derivation"]["inputs"] = []
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=missing_derivation_inputs,
            idempotency_key="missing-derivation-inputs"))

    wrong_authority_kind = _core_variables()
    wrong_authority_kind["cash_recorded_minor"]["source_refs"] = [
        _source_ref(locator="fin:cash-recorded", record_kind="kernel_ventures_row")]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=wrong_authority_kind, idempotency_key="wrong-authority-kind"))

    legacy_cash = _core_variables()
    legacy_cash["cash_recorded_minor"]["source_refs"] = [
        _source_ref(locator="legacy:cash", record_kind="legacy_venture_cash_ledger_entries")]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=legacy_cash, idempotency_key="legacy-cash-authority"))

    incomplete_zero = _payload(idempotency_key="incomplete-zero")
    for entry in incomplete_zero["source_manifest"]["completeness"]:
        if entry["variable"] == "active_customers":
            entry["complete_scope"] = False
    with pytest.raises(ValueError):
        service.append_version(vid, **incomplete_zero)

    mixed_basis = _payload(idempotency_key="mixed-data-basis")
    mixed_basis["variables"]["active_customers"]["source_refs"][0]["data_basis"] = \
        "demo_fixture"
    with pytest.raises(ValueError):
        service.append_version(vid, **mixed_basis)

    email_locator = _core_variables()
    email_locator["active_customers"]["source_refs"] = [
        _source_ref(locator="customer:person@example.com",
                    record_kind="customer_relationship_record")]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=email_locator, idempotency_key="email-source-locator"))

    duplicate_manifest = _payload(idempotency_key="duplicate-manifest-source")
    duplicate_manifest["source_manifest"]["sources"].append(
        copy.deepcopy(duplicate_manifest["source_manifest"]["sources"][0]))
    with pytest.raises(ValueError):
        service.append_version(vid, **duplicate_manifest)


def test_temporal_ordering_units_and_future_validity_are_enforced():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)

    future = _payload(valid_at="2999-01-01T00:00:00+00:00",
                      known_at="2999-01-01T00:01:00+00:00")
    with pytest.raises(ValueError):
        service.append_version(vid, **future)

    numeric_time = _payload(valid_at=1_764_571_200, known_at=LATER,
                            idempotency_key="numeric-time")
    with pytest.raises(ValueError):
        service.append_version(vid, **numeric_time)

    inverted = _core_variables()
    inverted["cash_recorded_minor"]["observed_at"] = LATER
    inverted["cash_recorded_minor"]["known_at"] = BASE
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=inverted, idempotency_key="inverted-time"))

    missing_units = _core_variables()
    missing_units["cash_recorded_minor"]["units"] = None
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=missing_units, idempotency_key="missing-units"))

    missing_currency = _core_variables()
    missing_currency["cash_recorded_minor"]["currency"] = None
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=missing_currency, idempotency_key="missing-currency"))

    wrong_rate_units = _core_variables()
    wrong_rate_units["monthly_revenue_recorded_minor"]["units"] = "currency_minor"
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=wrong_rate_units, idempotency_key="wrong-rate-units"))

    unknown_venture_status = _core_variables()
    unknown_venture_status["venture_status"].update({
        "value": None,
        "unknown_status": "unknown",
        "unknown_reason": "kernel status unavailable",
    })
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=unknown_venture_status,
            idempotency_key="unknown-venture-status"))

    mistyped_stale = _core_variables()
    mistyped_stale["cash_recorded_minor"].update({
        "unknown_status": "stale",
        "stale_reason": "source tip advanced",
        "value": "10000",
    })
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=mistyped_stale, idempotency_key="mistyped-stale"))

    base = _payload(idempotency_key="temporal-base")
    service.append_version(vid, **base)
    regression = _payload(
        idempotency_key="temporal-regression",
        valid_at="2026-11-30T00:00:00+00:00",
        known_at=BASE,
    )
    with pytest.raises(ValueError):
        service.append_version(vid, **regression)


def test_cross_venture_source_reference_is_rejected():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    other = op.create_venture("other-venture")
    assert other != vid
    service = _service(op)

    variables = _core_variables()
    variables["active_customers"]["source_refs"] = [
        _source_ref(venture="other-venture", locator="commercial:foreign")]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=variables))


def test_conflicting_independent_financial_inputs_fail_closed():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)

    manifest = {
        "contract": "business-state-ownership-contract-v1",
        "normalization_rules": "v1",
        "sources": [],
        "financial_inputs": [
            {"variable": "cash_recorded_minor", "value": 10_000, "currency": "USD",
             "source_ref": _source_ref(locator="journal:1", value_token="independent-a")},
            {"variable": "cash_recorded_minor", "value": 9_000, "currency": "USD",
             "source_ref": _source_ref(locator="ledger:1", value_token="independent-b")},
        ],
    }
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(source_manifest=manifest))

    copied = copy.deepcopy(manifest)
    copied["financial_inputs"][1]["source_ref"]["independence_token"] = "independent-a"
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            source_manifest=copied, idempotency_key="copied-conflict"))

    mixed_currency = copy.deepcopy(manifest)
    mixed_currency["financial_inputs"][1]["value"] = 10_000
    mixed_currency["financial_inputs"][1]["currency"] = "KES"
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            source_manifest=mixed_currency, idempotency_key="mixed-currency"))

    unresolved = _core_variables()
    unresolved["cash_recorded_minor"]["unknown_status"] = "conflicted"
    unresolved["cash_recorded_minor"]["value"] = 10_000
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=unresolved))

    selected_conflict = _core_variables()
    selected_refs = [
        _source_ref(locator="journal:conflict-a", value_token="conflict-a"),
        _source_ref(locator="journal:conflict-b", value_token="conflict-b"),
    ]
    selected_conflict["cash_recorded_minor"].update({
        "unknown_status": "conflicted",
        "conflict_id": "conflict:cash:1",
        "source_refs": selected_refs,
        "value": 10_000,
    })
    selected_conflict["cash_recorded_minor"]["derivation"]["inputs"] = [
        ref["record_locator"] for ref in selected_refs]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=selected_conflict, idempotency_key="selected-conflict"))

    explicit_conflict = copy.deepcopy(selected_conflict)
    explicit_conflict["cash_recorded_minor"]["value"] = None
    explicit_conflict["cash_recorded_minor"]["derivation"] = {
        "kind": "comparison",
        "method": "independent_source_conflict",
        "inputs": [ref["record_locator"] for ref in selected_refs],
    }
    accepted = service.append_version(vid, **_payload(
        variables=explicit_conflict, idempotency_key="explicit-conflict"))
    assert accepted["conflicts"][0]["variable"] == "cash_recorded_minor"
    assert accepted["variables"]["cash_recorded_minor"]["value"] is None


def test_simulation_projection_and_scenario_inputs_cannot_populate_actual_state():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)

    simulated = _core_variables()
    simulated["cash_recorded_minor"]["epistemic_basis"] = "simulated"
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=simulated))

    projection = _core_variables()
    projection["active_customers"]["source_refs"] = [
        _source_ref(record_kind="lifecycle_projection", locator="projection:1")]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=projection))

    scenario = _core_variables()
    scenario["monthly_revenue_recorded_minor"]["source_refs"] = [
        _source_ref(record_kind="economic_model_input", locator="scenario:1")]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(variables=scenario))

    mixed_fixture = _core_variables()
    mixed_ref = _source_ref(locator="fixture:revenue")
    mixed_ref["data_basis"] = "synthetic_rehearsal"
    mixed_fixture["monthly_revenue_recorded_minor"]["source_refs"] = [mixed_ref]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            variables=mixed_fixture, idempotency_key="mixed-fixture"))

    labelled = _payload(
        assumptions={
            "synthetic_revenue_case": {
                "value": 50_000,
                "epistemic_basis": "simulated",
                "source_refs": [],
                "introduced_at": BASE,
                "owner": "operator",
                "expires_or_review_by": "2027-01-01T00:00:00+00:00",
                "simulation_ref": "simulation:fixture-1",
            }
        },
        simulation_basis={
            "contains_simulated_state": False,
            "simulation_refs": ["simulation:fixture-1"],
            "actual_state_basis": "source_backed",
        },
    )
    accepted = service.append_version(vid, **labelled)
    assert accepted["variables"]["monthly_revenue_recorded_minor"]["value"] == 0
    assert accepted["assumptions"]["synthetic_revenue_case"]["epistemic_basis"] == \
        "simulated"


def test_entity_refs_reject_private_content_and_keep_scoped_aliases():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)

    private_ref = {
        "role": "customer",
        "entity_alias": "customer-alias-1",
        "email": "person@example.com",
        "source_ref": _source_ref(locator="commercial:customer-1"),
    }
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(entity_refs=[private_ref]))

    nested_private_ref = {
        "role": "customer",
        "entity_alias": "customer-alias-1",
        "alias_hash": "sha256:" + hashlib.sha256(b"customer-alias-1").hexdigest(),
        "details": {"contact": {"email": "person@example.com"}},
        "source_ref": _source_ref(locator="commercial:customer-1"),
    }
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            entity_refs=[nested_private_ref], idempotency_key="nested-private-ref"))

    scoped_ref = {
        "role": "customer",
        "entity_alias": "customer-alias-1",
        "alias_hash": "sha256:" + hashlib.sha256(b"customer-alias-1").hexdigest(),
        "source_ref": _source_ref(locator="commercial:customer-1"),
    }
    accepted = service.append_version(vid, **_payload(
        entity_refs=[scoped_ref], idempotency_key="scoped-entity-ref"))
    assert accepted["entity_refs"][0]["entity_alias"] == "customer-alias-1"
    assert accepted["entity_refs"][0]["alias_hash"] == scoped_ref["alias_hash"]
    assert "person@example.com" not in json.dumps(accepted)


def test_stale_source_tip_and_correction_are_explicit_without_rewrite():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    reader = _SourceStateReader()
    service = _service(op, source_state_reader=reader)
    first = service.append_version(vid, **_payload())

    locator = first["variables"]["cash_recorded_minor"]["source_refs"][0][
        "record_locator"]
    reader.tips[locator] = "sha256:" + hashlib.sha256(b"tip-2").hexdigest()
    stale = service.current(vid, principal_id="operator")
    assert stale["reconciliation_status"]["status"] == "stale"
    assert stale["reconciliation_status"]["fresh"] is False
    assert stale["variables"]["cash_recorded_minor"]["unknown_status"] == "stale"
    assert stale["variables"]["cash_recorded_minor"]["freshness"]["stale"] is True
    assert any(row["variable"] == "cash_recorded_minor"
               for row in stale["unknowns"])

    reader.withdrawn.add(locator)
    invalidated = service.current(vid, principal_id="operator")
    assert invalidated["reconciliation_status"]["status"] in {
        "invalidated", "source_changed"}
    assert invalidated["state_hash"] == first["state_hash"]

    correction = _payload(idempotency_key="bs-correction-1",
                          valid_at=LATER,
                          known_at="2026-12-01T00:02:00+00:00")
    correction["variables"]["cash_recorded_minor"]["value"] = 9_500
    correction["variables"]["cash_recorded_minor"]["source_refs"] = [
        _source_ref(locator="fin:cash-correction", value_token="correction")]
    correction["variables"]["cash_recorded_minor"]["derivation"]["inputs"] = [
        "fin:cash-correction"]
    correction["source_manifest"]["sources"] = _manifest_sources(
        correction["variables"])
    correction["source_manifest"]["completeness"] = _completeness_entries(
        correction["variables"])
    corrected = service.append_version(vid, **correction)
    assert corrected["invalidates"] == [first["state_hash"]]
    assert service.version_count(vid, principal_id="operator") == 2
    assert service.version_by_hash(vid, first["state_hash"], principal_id="operator")["state_hash"] == \
        first["state_hash"]
    historical = service.as_of(vid, BASE, principal_id="operator")
    assert historical["state_hash"] == first["state_hash"]
    assert historical["variables"]["cash_recorded_minor"]["unknown_status"] == "known"
    assert ("invalidated" not in
        historical["variables"]["cash_recorded_minor"]["freshness"])


def test_interrupted_write_leaves_no_partial_visible_version():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")

    def fail_before_commit(point: str):
        if point == "before_commit":
            raise RuntimeError("injected pre-commit interruption")

    service = _service(op, fault_injector=fail_before_commit)
    with pytest.raises(RuntimeError, match="injected"):
        service.append_version(vid, **_payload())
    assert service.version_count(vid, principal_id="operator") == 0
    assert service.current(vid, principal_id="operator")["status"] == "absent"


def test_deterministic_replay_and_no_partial_version_after_validation_failure():
    op_a = Operator(":memory:")
    op_b = Operator(":memory:")
    vid_a = op_a.create_venture("contract-v")
    vid_b = op_b.create_venture("contract-v")
    service_a = _service(op_a)
    service_b = _service(op_b)

    first_a = service_a.append_version(vid_a, **_payload())
    first_b = service_b.append_version(vid_b, **_payload())
    assert first_a["state_hash"] == first_b["state_hash"]
    assert first_a["input_fingerprint"] == first_b["input_fingerprint"]

    invalid = _payload(idempotency_key="invalid-no-partial")
    invalid["variables"]["cash_recorded_minor"]["currency"] = None
    before = service_a.version_count(vid_a, principal_id="operator")
    with pytest.raises(ValueError):
        service_a.append_version(vid_a, **invalid)
    assert service_a.version_count(vid_a, principal_id="operator") == before
    assert service_a.current(vid_a, principal_id="operator")["state_hash"] == \
        first_a["state_hash"]


def test_reads_are_tenant_scoped_and_models_have_no_write_authority():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)
    accepted = service.append_version(vid, **_payload())
    assert accepted["state_version"] == 1

    assert service.current(vid, principal_id="operator")["state_hash"] == \
        accepted["state_hash"]
    with pytest.raises(PermissionError):
        service.current(vid, principal_id="model-worker")
    with pytest.raises(PermissionError):
        service.append_version(vid, **_payload(
            actor="model-worker", idempotency_key="model-write-attempt"))
    with pytest.raises(PermissionError):
        service.version_count(vid, principal_id="model-worker")
    with pytest.raises(PermissionError):
        service.version_by_hash(
            vid, accepted["state_hash"], principal_id="model-worker")

def test_as_of_returns_historical_versions_without_rewrite():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)
    first = service.append_version(vid, **_payload())
    second_payload = _payload(
        idempotency_key="as-of-second",
        valid_at=LATER,
        known_at="2026-12-01T00:02:00+00:00",
    )
    second_payload["variables"]["qualified_leads"]["value"] = 1
    second = service.append_version(vid, **second_payload)

    early = service.as_of(vid, "2026-12-01T00:00:30+00:00",
                          principal_id="operator")
    late = service.as_of(vid, "2026-12-01T00:01:30+00:00",
                         principal_id="operator")

    assert early["state_hash"] == first["state_hash"]
    assert late["state_hash"] == second["state_hash"]
    first_by_hash = service.version_by_hash(
        vid, first["state_hash"], principal_id="operator")
    assert first_by_hash["variables"]["qualified_leads"]["value"] == 0


def test_accepted_owner_rows_are_immutable():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)
    accepted = service.append_version(vid, **_payload())

    with pytest.raises(sqlite3.DatabaseError):
        op.db.execute(
            "UPDATE business_state_versions SET valid_at=? WHERE state_hash=?",
            ("2999-01-01T00:00:00+00:00", accepted["state_hash"]))
    op.db.rollback()
    with pytest.raises(sqlite3.DatabaseError):
        op.db.execute(
            "DELETE FROM business_state_versions WHERE state_hash=?",
            (accepted["state_hash"],))
    op.db.rollback()

    accepted_by_hash = service.version_by_hash(
        vid, accepted["state_hash"], principal_id="operator")
    assert accepted_by_hash["state_hash"] == accepted["state_hash"]


def test_auxiliary_records_validate_and_contribute_to_evidence_union():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = _service(op)
    beliefs = {
        "cash-belief": {
            "target_variable": "cash_recorded_minor",
            "distribution_type": "normal",
            "parameters": {"mean": 10_000, "sd": 100},
            "calibration_scope": "uncalibrated",
            "model_version": "manual-v0",
            "evidence_refs": [_source_ref(locator="belief:evidence")],
            "as_of": BASE,
        }
    }
    constraints = {
        "contact-gate": {
            "constraint_id": "contact-gate",
            "kind": "permission",
            "severity": "hard",
            "value_or_expression": "contact_allowed must be true before outreach",
            "source_refs": [_source_ref(locator="constraint:source")],
            "valid_from": BASE,
            "valid_until": LATER,
            "authority_status": "operator_recorded",
        }
    }

    accepted = service.append_version(vid, **_payload(
        idempotency_key="auxiliary-union",
        belief_distributions=beliefs,
        constraints=constraints,
    ))
    locators = {ref["record_locator"] for ref in accepted["evidence_refs"]}
    assert "belief:evidence" in locators
    assert "constraint:source" in locators

    malformed = copy.deepcopy(constraints)
    del malformed["contact-gate"]["authority_status"]
    with pytest.raises(ValueError):
        service.append_version(vid, **_payload(
            idempotency_key="auxiliary-malformed",
            constraints=malformed,
        ))

def test_business_state_permission_actions_fail_closed_without_grant():
    from ops.business_state import BusinessStateService

    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    service = BusinessStateService(op)

    with pytest.raises(PermissionError):
        service.append_version(vid, **_payload())
    with pytest.raises(PermissionError):
        service.current(vid, principal_id="operator")


def test_missing_source_reader_fails_closed_even_with_operator_grants():
    from ops.business_state import BusinessStateService

    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    op.grant(vid, "business_state:write", 1, "operator")
    op.grant(vid, "business_state:read", 1, "operator")
    service = BusinessStateService(op)

    with pytest.raises(ValueError, match="explicit source_state_reader"):
        service.append_version(vid, **_payload())
    assert service.version_count(vid, principal_id="operator") == 0


def test_write_rejects_source_tip_that_advanced_after_fingerprinting():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    reader = _SourceStateReader()
    service = _service(op, reader)
    stale_tip = "sha256:" + hashlib.sha256(b"advanced-source").hexdigest()
    reader.tips["fin:cash-recorded"] = stale_tip

    with pytest.raises(ValueError, match="source tip has advanced"):
        service.append_version(vid, **_payload())
    assert service.version_count(vid, principal_id="operator") == 0


def test_payload_level_provenance_is_reconciled_not_only_variable_refs():
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")
    reader = _SourceStateReader()
    service = _service(op, reader)
    assumption_ref = _source_ref(locator="assumption:capacity")
    assumptions = {
        "capacity-assumption": {
            "value": "operator capacity remains limited",
            "epistemic_basis": "reported_by_source",
            "source_refs": [assumption_ref],
            "introduced_at": BASE,
            "owner": "operator",
            "expires_or_review_by": LATER,
        }
    }
    accepted = service.append_version(vid, **_payload(
        idempotency_key="payload-level-provenance",
        assumptions=assumptions,
    ))
    assert accepted["reconciliation_status"]["fresh"] is True

    reader.tips["assumption:capacity"] = "sha256:" + hashlib.sha256(
        b"assumption-tip-advanced").hexdigest()
    stale = service.current(vid, principal_id="operator")
    assert stale["reconciliation_status"]["status"] == "stale"
    assert stale["reconciliation_status"]["fresh"] is False
    assert stale["reconciliation_status"]["stale_variables"] == []
    assert "assumption:capacity" in stale["reconciliation_status"]["stale_sources"]

    reader.withdrawn.add("assumption:capacity")
    invalidated = service.current(vid, principal_id="operator")
    assert invalidated["reconciliation_status"]["status"] == "invalidated"
    assert "assumption:capacity" in \
        invalidated["reconciliation_status"]["invalidated_sources"]


@pytest.mark.parametrize("reader_result", [
    {},
    {"tip": "sha256:" + "0" * 64},
    {"status": "active"},
    {"status": "active", "tip": None},
    {"status": "unknown", "tip": "sha256:" + "0" * 64},
    {"status": "active", "tip": "not-a-sha256"},
    "not-an-object",
])
def test_malformed_source_reader_results_fail_closed(reader_result):
    op = Operator(":memory:")
    vid = op.create_venture("contract-v")

    class MalformedReader:
        def read(self, _ref):
            return reader_result

    service = _service(op, MalformedReader())
    with pytest.raises(ValueError, match="source_state_reader"):
        service.append_version(vid, **_payload())
    assert service.version_count(vid, principal_id="operator") == 0
