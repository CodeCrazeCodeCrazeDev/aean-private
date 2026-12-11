import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from ops.authorization import AuthorizationLedger
from ops.business_state import BusinessStateService
from ops.business_state_normalization import (
    KernelScopeReader,
    build_business_state_payload,
)
from ops.business_state_sources import RealSourceStateReader
from ops.financial_journal import FinancialJournal
from ops.kernel import Operator


CONTRACT_PATH = Path("audit/economic_normalization_contract_v1.json")
CONTRACT_ID = "economic-normalization-contract-v1"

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


def _request(**overrides):
    request = {
        "contract": CONTRACT_ID,
        "venture_scope": "normalization-v",
        "kernel_venture_id": 1,
        "valid_at": "2026-12-01T23:59:59Z",
        "known_at": "2026-12-02T00:00:00Z",
        "accounting_period": "2026-11",
        "currency": "USD",
        "business_model": "b2b_service_no_inventory",
        "actor": "operator",
        "idempotency_key": "econ-norm-test",
        "data_basis": "synthetic_rehearsal",
        "scope_declarations": [],
    }
    request.update(overrides)
    return request


def _declaration(variable, scope_id=None, *, complete=True, locator="scope-declaration-test"):
    default_scope_ids = {
        "cash_recorded_minor": "finance.posted_journal.cash_balance.USD.2026-12-01T23:59:59Z",
        "monthly_revenue_recorded_minor": "finance.posted_journal.revenue.USD.2026-11",
        "monthly_cost_recorded_minor": "finance.posted_journal.expense.USD.2026-11",
        "operator_capacity_minutes_per_month": "operator_capacity.available.2026-11",
        "delivery_capacity_units_per_month": "operator_capacity.delivery.2026-11",
    }
    return {
        "scope_id": scope_id or default_scope_ids.get(variable, "test-scope"),
        "variable": variable,
        "selector": {"venture_scope": "normalization-v", "period": "2026-11"},
        "complete_scope": complete,
        "basis_ref": {
            "store": "artifact:kernel",
            "record_kind": "kernel_artifact",
            "record_locator": locator,
            "venture_scope": "normalization-v",
            "data_basis": "synthetic_rehearsal",
            "content_hash": "sha256:" + "0" * 64,
            "observed_at": "2026-12-01T00:00:00Z",
            "known_at": "2026-12-02T00:00:00Z",
            "independence_token": "scope-declaration",
        },
        "declared_by": "operator",
        "declared_at": "2026-12-01T00:00:00Z",
        "valid_for_period": "2026-11",
    }


def _tip(seed):
    return "sha256:" + hashlib.sha256(str(seed).encode("utf-8")).hexdigest()


class _PointReader:
    def __init__(self, statuses=None, tips=None):
        self.statuses = statuses or {}
        self.tips = tips or {}

    def read(self, ref):
        locator = ref["record_locator"]
        return {
            "status": self.statuses.get(locator, "active"),
            "tip": self.tips.get(locator, ref.get("content_hash") or _tip(locator)),
        }


class _ScopeReader:
    def __init__(self, handler=None):
        self.handler = handler or (lambda _selector: {"status": "active", "records": []})

    def read_scope(self, selector):
        return self.handler(selector)


def _record(role, kind, locator, *, fields=None, tip=None, status="active"):
    return {
        "scope_role": role,
        "store": "sqlite:kernel",
        "record_kind": kind,
        "record_locator": locator,
        "tip": tip or _tip(locator),
        "source_status": status,
        "fields": fields or {},
    }


def _venture_record(status="active"):
    return _record(
        "venture", "kernel_ventures_row", "kernel_ventures_row:1",
        fields={"id": 1, "name": "normalization-v", "status": status,
                "independence_token": "venture-row"})


def _journal_records(selector):
    account_type = selector.get("account_type")
    account_code = selector.get("account_code")
    account_id = {
        "cash": "acct-cash",
        "revenue": "acct-revenue",
        "expense": "acct-expense",
    }.get(account_code or account_type, "acct-cash")
    account_kind = "financial_account"
    accounts = [
        _record("account", account_kind, f"financial_account:{account_id}",
                fields={"account_id": account_id, "account_type": account_type,
                        "code": account_code or account_type, "currency": "USD",
                        "independence_token": f"account:{account_id}"})
    ]
    entry_id = {
        "asset": "entry-cash",
        "revenue": "entry-revenue",
        "expense": "entry-expense",
    }[account_type]
    balancing = {
        "asset": ("acct-equity", 0, 10_000),
        "revenue": ("acct-cash", 5_000, 0),
        "expense": ("acct-cash", 0, 2_000),
    }[account_type]
    signed = {
        "asset": (10_000, 0),
        "revenue": (0, 5_000),
        "expense": (2_000, 0),
    }[account_type]
    entries = [
        _record("entry", "financial_journal_entry",
                f"financial_journal_entry:{entry_id}",
                fields={"entry_id": entry_id, "currency": "USD",
                        "period": selector.get("period") or "2026-11",
                        "occurred_at": 1_764_000_000,
                        "independence_token": f"entry:{entry_id}"})
    ]
    lines = [
        _record("line", "financial_journal_line",
                f"financial_journal_line:{entry_id}:1",
                fields={"entry_id": entry_id, "line_no": 1,
                        "account_id": account_id, "debit_minor": signed[0],
                        "credit_minor": signed[1], "currency": "USD",
                        "period": "2026-11",
                        "independence_token": f"line:{entry_id}:1"}),
        _record("line", "financial_journal_line",
                f"financial_journal_line:{entry_id}:2",
                fields={"entry_id": entry_id, "line_no": 2,
                        "account_id": balancing[0], "debit_minor": balancing[1],
                        "credit_minor": balancing[2], "currency": "USD",
                        "period": "2026-11",
                        "independence_token": f"line:{entry_id}:2"}),
    ]
    return {"status": "active", "records": accounts + entries + lines,
            "currencies": ["USD"], "read_at": "2026-12-02T00:00:00Z"}


def _scope_reader(journal=None, extra=None):
    extra = extra or {}
    def handler(selector):
        if selector["scope_kind"] == "venture_row":
            return {"status": "active", "records": [_venture_record()],
                    "read_at": "2026-12-02T00:00:00Z"}
        if selector["scope_kind"] == "journal_lines" and journal is not None:
            return journal(selector)
        if selector["scope_kind"] in extra:
            value = extra[selector["scope_kind"]]
            return value(selector) if callable(value) else value
        return {"status": "active", "records": [],
                "read_at": "2026-12-02T00:00:00Z"}
    return _ScopeReader(handler)


def _result(request, *, point_reader=None, scope_reader=None):
    return build_business_state_payload(
        request,
        source_state_reader=point_reader or _PointReader(),
        source_scope_reader=scope_reader or _scope_reader(),
    )


def test_contract_is_machine_readable_and_bounded():
    contract = _contract()
    assert contract["protocol_id"] == CONTRACT_ID
    assert contract["implemented"] is True
    assert contract["status"] == "implemented_scoped_unqualified"
    assert contract["authority"]["mutates_source_records"] is False
    assert contract["authority"]["writes_business_state"] is False
    assert contract["authority"]["migrates_or_backfills"] is False
    assert contract["authority"]["authorizes_external_actions"] is False
    assert contract["authority"]["normalizer_may_call_append_version"] is False
    assert contract["operator_acceptance"]["accepted"] is True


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


def test_normalizer_returns_deterministic_draft_without_source_or_state_writes():
    request = _request(scope_declarations=[_declaration("cash_recorded_minor")])
    reader = _scope_reader(journal=_journal_records)
    first = _result(request, scope_reader=reader)
    second = _result(request, scope_reader=reader)
    assert first["status"] == "ready_for_operator_review"
    assert first["mutates"] is False
    assert first["writes_business_state"] is False
    assert first["authorizes"] is False
    assert first["normalization_run_id"] == second["normalization_run_id"]
    assert first["payload_fingerprint"] == second["payload_fingerprint"]
    assert first["source_manifest"]["contract"] == "business-state-ownership-contract-v1"
    assert first["payload"]["variables"]["cash_recorded_minor"]["value"] == 10_000


def test_journal_reduction_uses_posted_reversal_aware_lines_without_double_counting():
    request = _request(
        scope_declarations=[
            _declaration("cash_recorded_minor"),
            _declaration("monthly_revenue_recorded_minor"),
            _declaration("monthly_cost_recorded_minor"),
        ]
    )
    result = _result(request, scope_reader=_scope_reader(journal=_journal_records))
    variables = result["payload"]["variables"]
    assert result["status"] == "ready_for_operator_review"
    assert variables["cash_recorded_minor"]["value"] == 10_000
    assert variables["cash_recorded_minor"]["units"] == "currency_minor"
    assert variables["cash_recorded_minor"]["epistemic_basis"] == "observed"
    assert variables["monthly_revenue_recorded_minor"]["value"] == 5_000
    assert variables["monthly_cost_recorded_minor"]["value"] == 2_000
    cash_scope = "finance.posted_journal.cash_balance.USD.2026-12-01T23:59:59Z"
    assert "reversal" in result["scope_snapshots"][cash_scope]["algorithm_note"]
    assert result["source_manifest"]["financial_inputs"]


def test_reversed_original_is_arithmetic_only_not_active_provenance():
    def journal(selector):
        if selector["account_type"] != "asset":
            return {"status": "active", "records": [], "currencies": ["USD"]}
        records = [
            _record("account", "financial_account", "financial_account:cash",
                    fields={"account_id": "cash", "currency": "USD"}),
            _record("entry", "financial_journal_entry", "financial_journal_entry:e1",
                    fields={"entry_id": "e1", "currency": "USD"}, status="superseded"),
            _record("entry", "financial_journal_entry", "financial_journal_entry:e2",
                    fields={"entry_id": "e2", "currency": "USD"}),
            _record("line", "financial_journal_line", "financial_journal_line:e1:1",
                    fields={"entry_id": "e1", "account_id": "cash", "debit_minor": 10_000,
                            "credit_minor": 0, "currency": "USD"}, status="superseded"),
            _record("line", "financial_journal_line", "financial_journal_line:e1:2",
                    fields={"entry_id": "e1", "account_id": "equity", "debit_minor": 0,
                            "credit_minor": 10_000, "currency": "USD"}, status="superseded"),
            _record("line", "financial_journal_line", "financial_journal_line:e2:1",
                    fields={"entry_id": "e2", "account_id": "cash", "debit_minor": 0,
                            "credit_minor": 10_000, "currency": "USD"}),
            _record("line", "financial_journal_line", "financial_journal_line:e2:2",
                    fields={"entry_id": "e2", "account_id": "equity", "debit_minor": 10_000,
                            "credit_minor": 0, "currency": "USD"}),
        ]
        return {"status": "active", "records": records, "currencies": ["USD"]}

    request = _request(scope_declarations=[_declaration("cash_recorded_minor")])
    result = _result(request, scope_reader=_scope_reader(journal=journal))
    variable = result["payload"]["variables"]["cash_recorded_minor"]
    locators = {ref["record_locator"] for ref in variable["source_refs"]}
    assert variable["value"] == 0
    assert "financial_journal_entry:e1" not in locators
    assert "financial_journal_entry:e2" in locators


def test_incomplete_or_empty_scopes_emit_unknown_not_zero():
    request = _request(scope_declarations=[])
    result = _result(request)
    assert result["status"] == "blocked"
    assert result["payload"] is None
    assert result["unresolved_scopes"]

    partial = _request(scope_declarations=[
        _declaration("cash_recorded_minor"),
        _declaration("monthly_revenue_recorded_minor", complete=False),
    ])
    result = _result(partial, scope_reader=_scope_reader(journal=_journal_records))
    assert result["status"] == "blocked"
    assert result["payload"] is None
    assert any(row["reader_status"] == "incomplete_scope"
               for row in result["unresolved_scopes"])


def test_conflicting_independent_scope_values_stay_conflicted():
    def latest_numeric(selector):
        return {
            "status": "active",
            "records": [
                _record("capacity", "venture_evidence_event", "venture_evidence_event:cap-a",
                        fields={"value": 240, "independence_token": "capacity-a"}),
                _record("capacity", "venture_evidence_event", "venture_evidence_event:cap-b",
                        fields={"value": 300, "independence_token": "capacity-b"}),
            ],
        }
    request = _request(scope_declarations=[
        _declaration("cash_recorded_minor"),
        _declaration("operator_capacity_minutes_per_month"),
    ])
    result = _result(request, scope_reader=_scope_reader(
        journal=_journal_records, extra={"latest_numeric": latest_numeric}))
    variable = result["payload"]["variables"]["operator_capacity_minutes_per_month"]
    assert variable["unknown_status"] == "conflicted"
    assert variable["value"] is None
    assert any(key.startswith("conflict:operator_capacity") for key in result["conflicts"])


def test_latest_numeric_requires_declaration_and_divergent_copies_fail_closed():
    def latest_numeric(selector):
        if selector["field"] != "operator_capacity_minutes_per_month":
            return {"status": "active", "records": []}
        return {
            "status": "active",
            "records": [
                _record("capacity", "venture_evidence_event", "venture_evidence_event:cap-a",
                        fields={"value": 240, "independence_token": "capacity-copy"}),
                _record("capacity", "venture_evidence_event", "venture_evidence_event:cap-b",
                        fields={"value": 300, "independence_token": "capacity-copy"}),
            ],
        }
    request = _request(scope_declarations=[
        _declaration("cash_recorded_minor"),
        _declaration("operator_capacity_minutes_per_month"),
    ])
    result = _result(request, scope_reader=_scope_reader(
        journal=_journal_records, extra={"latest_numeric": latest_numeric}))
    variable = result["payload"]["variables"]["operator_capacity_minutes_per_month"]
    assert result["status"] == "failed_closed"
    assert variable["unknown_status"] == "unknown"
    assert "copied_evidence_divergence" in next(
        iter(key for key in result["conflicts"]
             if key.startswith("copied_evidence_divergence:")))


def test_non_synthetic_record_drafts_remain_blocked():
    for basis in ("real_venture_records", "demo_fixture"):
        request = _request(
            data_basis=basis,
            scope_declarations=[_declaration("cash_recorded_minor")])
        result = _result(request, scope_reader=_scope_reader(journal=_journal_records))
        assert result["status"] == "blocked"
        assert result["payload"] is None
        assert result["writes_business_state"] is False
        assert result["authorizes"] is False


def test_provider_records_alone_do_not_create_reconciled_cash():
    request = _request(scope_declarations=[_declaration("cash_recorded_minor")])
    result = _result(request, scope_reader=_scope_reader(journal=_journal_records))
    variable = result["payload"]["variables"]["cash_reconciled_minor"]
    assert result["status"] == "ready_for_operator_review"
    assert variable["unknown_status"] == "unknown"
    assert variable["value"] is None
    assert "reconciled statement-balance" in variable["unknown_reason"]


def test_stale_corrected_withdrawn_or_superseded_sources_cannot_emit_fresh_draft():
    def journal(_selector):
        return {"status": "corrected", "records": [], "reason": "scope corrected"}
    request = _request(scope_declarations=[_declaration("cash_recorded_minor")])
    result = _result(request, scope_reader=_scope_reader(journal=journal))
    assert result["status"] == "failed_closed"
    assert result["unresolved_scopes"]
    assert any(row["reader_status"] == "corrected" for row in result["unresolved_scopes"])


def test_simulation_forecast_scenario_and_lifecycle_sources_cannot_populate_actuals():
    declaration = _declaration("cash_recorded_minor")
    declaration["basis_ref"]["record_kind"] = "forecast_artifact"
    request = _request(scope_declarations=[declaration])
    result = _result(request, scope_reader=_scope_reader(journal=_journal_records))
    assert result["status"] in {"blocked", "failed_closed"}
    if result["payload"] is not None:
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


def test_private_contact_scope_remains_alias_hash_only_and_fail_closed():
    request = _request(
        contact_scope_label="normalization-contacts",
        scope_declarations=[_declaration("qualified_leads"), _declaration("contact_allowed")],
    )
    result = _result(request, scope_reader=_scope_reader(journal=_journal_records))
    payload_text = json.dumps(result["payload"], sort_keys=True)
    assert "@" not in payload_text
    assert result["payload"]["variables"]["contact_allowed"]["unknown_status"] == "unknown"
    assert result["payload"]["variables"]["qualified_leads"]["unknown_status"] == "unknown"


def test_mixed_currency_financial_scope_fails_closed():
    def journal(_selector):
        response = _journal_records(_selector)
        response["currencies"] = ["EUR", "USD"]
        return response
    request = _request(currency="USD", scope_declarations=[_declaration("cash_recorded_minor")])
    result = _result(request, scope_reader=_scope_reader(journal=journal))
    assert result["status"] == "failed_closed"
    assert "mixed_currency" in result["conflicts"]


def test_normalizer_never_writes_business_state_or_authorizes_actions():
    request = _request(scope_declarations=[_declaration("venture_status")])
    result = _result(request)
    assert result["writes_business_state"] is False
    assert result["authorizes"] is False
    assert result["mutates"] is False
    assert "append_version" not in result
    assert result["payload"]["actor"] == "operator"


def test_deterministic_replay_uses_scope_tips_and_request_fingerprint():
    request = _request(scope_declarations=[_declaration("cash_recorded_minor")])
    result = _result(request, scope_reader=_scope_reader(journal=_journal_records))
    request_fingerprint = hashlib.sha256(
        json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert result["request_fingerprint"].endswith(request_fingerprint[-16:])
    assert result["scope_snapshots"]
    assert all(row["tip_fingerprint"].startswith("sha256:") for row in result["scope_snapshots"].values())


def _iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _authorize(auth, venture, action, scope):
    return auth.issue(venture, action, scope)["id"]


def _create_account(journal, auth, venture, code, account_type):
    aid = _authorize(auth, venture, "finance:account:manage", {
        "code": code, "currency": "USD", "account_type": account_type,
        "minimum_balance_minor": 0,
    })
    return journal.create_account(
        venture, code=code, name=code.replace("_", " ").title(),
        account_type=account_type, currency="USD", minimum_balance_minor=0,
        authorization_id=aid, idempotency_key="account-" + code)


def _kernel_world(tmp_path):
    now = time.time()
    kernel_path = tmp_path / "kernel.sqlite3"
    op = Operator(str(kernel_path))
    venture = op.create_venture("normalization-v")
    auth = AuthorizationLedger(op)
    journal = FinancialJournal(op, auth, clock=lambda: now)
    for action in ("finance:account:manage", "finance:period:manage",
                   "finance:journal:post", "business_state:write",
                   "business_state:read"):
        op.grant(venture, action, 1, "operator")
    _create_account(journal, auth, venture, "cash", "asset")
    _create_account(journal, auth, venture, "equity", "equity")
    period = time.strftime("%Y-%m", time.gmtime(now))
    aid = _authorize(auth, venture, "finance:period:manage", {
        "currency": "USD", "period": period, "target": "open"})
    journal.set_period(venture, currency="USD", period=period, target="open",
                       authorization_id=aid, idempotency_key="period-open-usd")
    source = {
        "source_kind": "operator_financial_record",
        "source_id": "cash-opening",
        "business_reference_type": "operator_record",
        "business_reference_id": "opening-cash",
        "provenance": "operator_input",
        "verification_status": "verified_commercial_record",
        "content_hash": hashlib.sha256(b"cash-opening").hexdigest(),
        "observed_at": now - 4,
        "retrieval_time": now - 2,
    }
    source_hash = hashlib.sha256(
        json.dumps(source, sort_keys=True, separators=(",", ":"),
                   allow_nan=False).encode()).hexdigest()
    aid = _authorize(auth, venture, "finance:journal:post", {
        "entry_type": "adjustment", "reference_type": "operator_record",
        "reference_id": "opening-cash", "currency": "USD",
        "total_minor": 10_000, "source_hash": source_hash,
        "reconciliation_required": False, "reversal_of": None})
    journal.post_entry(
        venture, entry_type="adjustment", reference_type="operator_record",
        reference_id="opening-cash", currency="USD", occurred_at=now - 3,
        lines=[
            {"account_code": "cash", "debit_minor": 10_000, "credit_minor": 0,
             "memo": "synthetic opening cash"},
            {"account_code": "equity", "debit_minor": 0, "credit_minor": 10_000,
             "memo": "synthetic balancing equity"},
        ], source_evidence=source, reconciliation_required=False,
        authorization_id=aid, idempotency_key="cash-opening")
    artifact_id = op.store_artifact(
        venture, "cash-scope-declaration",
        content="synthetic complete scope declaration",
        observed_at=now - 2, agent_id="operator")
    op.db.commit()
    return {
        "now": now, "kernel_path": kernel_path, "op": op,
        "venture": venture, "period": period, "artifact_id": artifact_id,
    }


def test_kernel_scope_reader_builds_append_compatible_synthetic_draft(tmp_path):
    world = _kernel_world(tmp_path)
    kernel_before = hashlib.sha256(world["kernel_path"].read_bytes()).hexdigest()
    point_reader = RealSourceStateReader(world["kernel_path"])
    scope_reader = KernelScopeReader(world["kernel_path"], clock=lambda: world["now"])
    declaration = _declaration(
        "cash_recorded_minor",
        locator=f"kernel_artifact:{world['artifact_id']}")
    declaration["selector"]["period"] = world["period"]
    declaration["valid_for_period"] = world["period"]
    valid_at = _iso(world["now"] - 1)
    declaration["scope_id"] = (
        f"finance.posted_journal.cash_balance.USD.{valid_at}")
    request = _request(
        venture_scope="normalization-v",
        kernel_venture_id=world["venture"],
        valid_at=valid_at,
        known_at=_iso(world["now"]),
        accounting_period=world["period"],
        idempotency_key="kernel-normalization-v1",
        scope_declarations=[declaration],
    )
    result = _result(request, point_reader=point_reader, scope_reader=scope_reader)
    assert result["status"] == "ready_for_operator_review"
    assert hashlib.sha256(world["kernel_path"].read_bytes()).hexdigest() == kernel_before
    variable = result["payload"]["variables"]["cash_recorded_minor"]
    assert variable["value"] == 10_000
    assert variable["unknown_status"] == "known"
    assert result["source_manifest"]["completeness"][0]["basis_ref"] == \
        f"kernel_artifact:{world['artifact_id']}"

    service = BusinessStateService(world["op"], source_state_reader=point_reader)
    accepted = service.append_version(world["venture"], **result["payload"])
    assert accepted["state_version"] == 1
    assert accepted["variables"]["cash_recorded_minor"]["value"] == 10_000
    point_reader.close()
    scope_reader.close()
