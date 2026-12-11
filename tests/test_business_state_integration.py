"""Evidence-gated integration tests for real business-state source readers.

These tests use real local kernel-SQLite rows and venture-JSONL ledgers through
their production write/read shapes, plus deliberate local failure injection.
They do not migrate records, unify stores, prove cross-store atomicity, or
qualify production operation.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from aean.memory import VentureWorkspace
from ops.authorization import AuthorizationLedger
from ops.business_state import BusinessStateService
from ops.business_state_sources import RealSourceStateReader, reader_coverage
from ops.financial_journal import FinancialJournal
from ops.kernel import Operator


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


_TEST_KNOWN = datetime.now(timezone.utc) - timedelta(minutes=1)
_TEST_VALID = _TEST_KNOWN - timedelta(seconds=1)


def _times():
    return _TEST_VALID, _TEST_KNOWN


def _authorize(auth, venture, action, scope):
    return auth.issue(venture, action, scope)["id"]


def _source_record(now: float, label: str, reference_id: str) -> dict:
    return {
        "source_kind": "operator_financial_record",
        "source_id": label,
        "business_reference_type": "operator_record",
        "business_reference_id": reference_id,
        "provenance": "operator_input",
        "verification_status": "verified_commercial_record",
        "content_hash": hashlib.sha256(label.encode()).hexdigest(),
        "observed_at": now - 5,
        "retrieval_time": now - 1,
    }


def _account(journal, auth, venture, code, account_type):
    scope = {"code": code, "currency": "USD", "account_type": account_type,
             "minimum_balance_minor": 0}
    aid = _authorize(auth, venture, "finance:account:manage", scope)
    return journal.create_account(
        venture, code=code, name=code.replace("_", " ").title(),
        account_type=account_type, currency="USD", minimum_balance_minor=0,
        authorization_id=aid, idempotency_key="account-" + code)


def _open_period(journal, auth, venture, now):
    period = time.strftime("%Y-%m", time.gmtime(now))
    scope = {"currency": "USD", "period": period, "target": "open"}
    aid = _authorize(auth, venture, "finance:period:manage", scope)
    journal.set_period(venture, currency="USD", period=period, target="open",
                       authorization_id=aid,
                       idempotency_key="period-open-usd")
    return period


def _post_cash_entry(journal, auth, venture, now, *, key, reference_id,
                     amount=10_000):
    lines = [
        {"account_code": "cash", "debit_minor": amount, "credit_minor": 0,
         "memo": "operator-recorded cash evidence"},
        {"account_code": "equity", "debit_minor": 0, "credit_minor": amount,
         "memo": "operator-recorded balancing equity evidence"},
    ]
    source = _source_record(now, key, reference_id)
    source_hash = hashlib.sha256(_canonical(source).encode()).hexdigest()
    scope = {"entry_type": "adjustment", "reference_type": "operator_record",
             "reference_id": reference_id, "currency": "USD",
             "total_minor": amount, "source_hash": source_hash,
             "reconciliation_required": False, "reversal_of": None}
    aid = _authorize(auth, venture, "finance:journal:post", scope)
    return journal.post_entry(
        venture, entry_type="adjustment", reference_type="operator_record",
        reference_id=reference_id, currency="USD", occurred_at=now - 2,
        lines=lines, source_evidence=source, reconciliation_required=False,
        authorization_id=aid, idempotency_key=key)


def _world(tmp_path: Path):
    now = time.time()
    kernel_path = tmp_path / "kernel.sqlite3"
    op = Operator(str(kernel_path))
    venture = op.create_venture("integration-v")
    auth = AuthorizationLedger(op)
    journal = FinancialJournal(op, auth, clock=lambda: now)
    for action in ("finance:account:manage", "finance:period:manage",
                   "finance:journal:post", "finance:journal:reverse"):
        op.grant(venture, action, 1, "operator")
    op.grant(venture, "business_state:write", 1, "operator")
    op.grant(venture, "business_state:read", 1, "operator")
    _account(journal, auth, venture, "cash", "asset")
    _account(journal, auth, venture, "equity", "equity")
    _open_period(journal, auth, venture, now)
    posted = _post_cash_entry(
        journal, auth, venture, now, key="cash-opening",
        reference_id="opening-cash")
    ledger_path = tmp_path / "integration-v.jsonl"
    workspace = VentureWorkspace(str(ledger_path), "integration-v",
                                 business_type="narrow-b2b-service")
    evidence = workspace.add_evidence(
        "Operator capacity is 240 minutes for the current month",
        "operator-capacity-log", datetime.now(timezone.utc).date().isoformat(),
        datetime.now(timezone.utc).date().isoformat(), "reported_by_source")
    reader = RealSourceStateReader(
        kernel_path, venture_ledgers={"integration-v": ledger_path})
    service = BusinessStateService(op, source_state_reader=reader)
    return {
        "now": now, "op": op, "auth": auth, "journal": journal,
        "venture": venture, "posted": posted, "workspace": workspace,
        "evidence": evidence, "reader": reader, "service": service,
        "kernel_path": kernel_path, "ledger_path": ledger_path,
    }


def _make_ref(world, *, store, kind, locator, token):
    valid, known = _times()
    return world["reader"].make_source_ref(
        store=store, record_kind=kind, record_locator=locator,
        venture_scope="integration-v", data_basis="synthetic_rehearsal",
        observed_at=_iso(valid), known_at=_iso(known),
        independence_token=token)


def _refs(world, *, evidence_id=None, entry_id=None):
    evidence_id = evidence_id or world["evidence"]["id"]
    entry_id = entry_id or world["posted"]["entry"]["entry_id"]
    return {
        "venture": _make_ref(
            world, store="sqlite:kernel", kind="kernel_ventures_row",
            locator=f"kernel_ventures_row:{world['venture']}",
            token="kernel-venture-row"),
        "cash": _make_ref(
            world, store="sqlite:kernel", kind="financial_journal_entry",
            locator=f"financial_journal_entry:{entry_id}",
            token="financial-journal-entry"),
        "capacity": _make_ref(
            world, store="jsonl:venture", kind="venture_evidence_event",
            locator=f"venture_evidence_event:{evidence_id}",
            token="venture-evidence-event"),
    }


def _unknown(*, units=None, currency=None):
    valid, known = _times()
    return {
        "value": None,
        "unknown_status": "unknown",
        "unknown_reason": "no complete authoritative integrated source scope",
        "units": units,
        "currency": currency,
        "epistemic_basis": "missing",
        "verification_status": "not_applicable",
        "source_refs": [],
        "derivation": {"kind": "no_evidence", "method": "missing", "inputs": []},
        "observed_at": _iso(valid),
        "known_at": _iso(known),
        "valid_for_period": {"period_start": _iso(valid), "period_end": _iso(known)},
        "freshness": {"as_of": _iso(known), "max_age_seconds": 86400},
    }


def _known(value, ref, *, units=None, currency=None):
    valid, known = _times()
    return {
        "value": value,
        "unknown_status": "known",
        "units": units,
        "currency": currency,
        "epistemic_basis": "reported_by_source",
        "verification_status": "verified",
        "source_refs": [ref],
        "derivation": {"kind": "direct_copy", "method": "single_source",
                       "inputs": [ref["record_locator"]]},
        "observed_at": _iso(valid),
        "known_at": _iso(known),
        "valid_for_period": {"period_start": _iso(valid), "period_end": _iso(known)},
        "freshness": {"as_of": _iso(known), "max_age_seconds": 86400},
    }


def _payload(refs, *, idempotency_key="integration-v1", capacity_ref=None):
    valid, known = _times()
    capacity_ref = capacity_ref or refs["capacity"]
    variables = {
        "venture_status": _known("active", refs["venture"]),
        "cash_recorded_minor": _known(
            10_000, refs["cash"], units="currency_minor", currency="USD"),
        "cash_reconciled_minor": _unknown(units="currency_minor", currency="USD"),
        "monthly_revenue_recorded_minor": _unknown(
            units="currency_minor_per_month", currency="USD"),
        "monthly_cost_recorded_minor": _unknown(
            units="currency_minor_per_month", currency="USD"),
        "cash_reserve_required_minor": _unknown(units="currency_minor", currency="USD"),
        "operator_capacity_minutes_per_month": _known(
            240, capacity_ref, units="minutes_per_month"),
        "committed_operator_minutes_per_month": _unknown(units="minutes_per_month"),
        "active_customers": _unknown(units="count"),
        "paying_customers": _unknown(units="count"),
        "qualified_leads": _unknown(units="count"),
        "open_customer_commitments": _unknown(units="count"),
        "delivery_capacity_units_per_month": _unknown(units="units_per_month"),
        "inventory_units": _unknown(units="count"),
        "unresolved_obligations_count": _unknown(units="count"),
        "contact_allowed": _unknown(),
        "regulatory_status": _unknown(),
    }
    used = [refs["venture"], refs["cash"], capacity_ref]
    return {
        "valid_at": _iso(valid),
        "known_at": _iso(known),
        "actor": "operator",
        "idempotency_key": idempotency_key,
        "variables": variables,
        "belief_distributions": {},
        "assumptions": {},
        "constraints": {},
        "evidence_refs": [],
        "entity_refs": [],
        "data_basis": "synthetic_rehearsal",
        "simulation_basis": {
            "contains_simulated_state": False,
            "simulation_refs": [],
            "actual_state_basis": "source_backed",
        },
        "source_manifest": {
            "contract": "business-state-ownership-contract-v1",
            "normalization_rules": "v1",
            "sources": [
                {"source_ref": ref, "tip_fingerprint": ref["content_hash"],
                 "read_at": _iso(known), "scope_complete": True}
                for ref in used
            ],
            "completeness": [{
                "variable": "cash_recorded_minor",
                "scope_id": "operator-cash-journal-scope",
                "complete_scope": True,
                "basis_ref": refs["cash"]["record_locator"],
            }],
            "financial_inputs": [{
                "variable": "cash_recorded_minor",
                "value": 10_000,
                "currency": "USD",
                "source_ref": refs["cash"],
            }],
        },
    }


def test_real_source_readers_resolve_kernel_and_jsonl_without_mutation(tmp_path):
    world = _world(tmp_path)
    kernel_before = _sha256_bytes(world["kernel_path"].read_bytes())
    ledger_before = _sha256_bytes(world["ledger_path"].read_bytes())
    refs = _refs(world)
    kernel_after_reads = _sha256_bytes(world["kernel_path"].read_bytes())
    assert kernel_after_reads == kernel_before

    accepted = world["service"].append_version(
        world["venture"], **_payload(refs))
    current = world["service"].current(world["venture"], principal_id="operator")

    assert accepted["state_version"] == 1
    assert current["reconciliation_status"]["fresh"] is True
    assert current["variables"]["venture_status"]["value"] == "active"
    assert current["variables"]["cash_recorded_minor"]["value"] == 10_000
    assert current["variables"]["operator_capacity_minutes_per_month"]["value"] == 240
    assert _sha256_bytes(world["kernel_path"].read_bytes()) != kernel_before
    assert _sha256_bytes(world["ledger_path"].read_bytes()) == ledger_before
    coverage = reader_coverage()
    assert "financial_journal_entry" in coverage["sqlite:kernel"]
    assert "venture_evidence_event" in coverage["jsonl:venture"]
    assert coverage["json:catalog"] == []
    assert coverage["private:scoped"] == []
    world["reader"].close()


def test_kernel_source_tip_change_marks_current_stale_but_not_history(tmp_path):
    world = _world(tmp_path)
    refs = _refs(world)
    accepted = world["service"].append_version(
        world["venture"], **_payload(refs))
    assert world["service"].current(
        world["venture"], principal_id="operator")["reconciliation_status"]["fresh"]

    world["op"].db.execute(
        "UPDATE ventures SET status='paused' WHERE id=?", (world["venture"],))
    world["op"].db.commit()

    current = world["service"].current(world["venture"], principal_id="operator")
    assert current["reconciliation_status"]["status"] == "stale"
    assert "venture_status" in current["reconciliation_status"]["stale_variables"]
    assert current["variables"]["venture_status"]["freshness"]["stale_reason"] == \
        "source_tip_advanced"
    historical = world["service"].as_of(
        world["venture"], accepted["valid_at"], principal_id="operator")
    assert historical["variables"]["venture_status"]["value"] == "active"
    assert "stale" not in historical["variables"]["venture_status"]["freshness"]
    world["reader"].close()


def _reverse_entry(world, entry_id):
    journal, auth, venture, now = (world["journal"], world["auth"],
                                   world["venture"], world["now"])
    original = journal.get_entry(entry_id, venture)
    reversal_source = {"source_kind": "journal_reversal",
                       "source_id": entry_id,
                       "business_reference_type": "journal_entry",
                       "business_reference_id": entry_id,
                       "provenance": "derived_from_posted_entry",
                       "verification_status": "verified_commercial_record",
                       "content_hash": original["request_hash"],
                       "observed_at": original["occurred_at"],
                       "retrieval_time": now}
    scope = {"entry_type": "reversal", "reference_type": "journal_entry",
             "reference_id": entry_id, "currency": "USD",
             "total_minor": original["total_minor"],
             "source_hash": hashlib.sha256(
                 _canonical(reversal_source).encode()).hexdigest(),
             "reconciliation_required": False, "reversal_of": entry_id}
    aid = _authorize(auth, venture, "finance:journal:reverse", scope)
    return journal.reverse_entry(
        entry_id, venture, occurred_at=now, reason="operator correction",
        authorization_id=aid, idempotency_key="reverse-" + entry_id)


def test_financial_reversal_invalidates_current_and_correction_appends(tmp_path):
    world = _world(tmp_path)
    refs = _refs(world)
    first = world["service"].append_version(
        world["venture"], **_payload(refs, idempotency_key="cash-before-reversal"))
    original_entry = refs["cash"]["record_locator"].split(":", 1)[1]
    _reverse_entry(world, original_entry)

    current = world["service"].current(world["venture"], principal_id="operator")
    assert current["reconciliation_status"]["status"] == "invalidated"
    assert "cash_recorded_minor" in current["reconciliation_status"]["stale_variables"]
    assert current["variables"]["cash_recorded_minor"]["freshness"]["invalidated"] is True
    historical = world["service"].as_of(
        world["venture"], first["valid_at"], principal_id="operator")
    assert historical["variables"]["cash_recorded_minor"]["unknown_status"] == "known"

    stale_payload = _payload(refs, idempotency_key="cash-stale-rejected")
    with pytest.raises(ValueError, match="withdrawn or corrected"):
        world["service"].append_version(world["venture"], **stale_payload)

    replacement = _post_cash_entry(
        world["journal"], world["auth"], world["venture"], world["now"],
        key="cash-replacement", reference_id="replacement-cash")
    replacement_refs = dict(refs)
    replacement_refs["cash"] = _make_ref(
        world, store="sqlite:kernel", kind="financial_journal_entry",
        locator="financial_journal_entry:" + replacement["entry"]["entry_id"],
        token="replacement-financial-journal-entry")
    corrected = world["service"].append_version(
        world["venture"], **_payload(
            replacement_refs, idempotency_key="cash-corrected"))
    assert first["state_hash"] in corrected["invalidates"]
    assert world["service"].current(
        world["venture"], principal_id="operator")["reconciliation_status"]["fresh"]
    world["reader"].close()


def test_jsonl_correction_invalidates_current_and_new_evidence_recovers(tmp_path):
    world = _world(tmp_path)
    refs = _refs(world)
    first = world["service"].append_version(
        world["venture"], **_payload(refs, idempotency_key="capacity-before-correction"))
    world["workspace"].correct_evidence(
        world["evidence"]["id"], "operator capacity was misread")

    current = world["service"].current(world["venture"], principal_id="operator")
    assert current["reconciliation_status"]["status"] == "invalidated"
    assert "operator_capacity_minutes_per_month" in \
        current["reconciliation_status"]["stale_variables"]
    historical = world["service"].as_of(
        world["venture"], first["valid_at"], principal_id="operator")
    assert historical["variables"]["operator_capacity_minutes_per_month"]["value"] == 240

    with pytest.raises(ValueError, match="withdrawn or corrected"):
        world["service"].append_version(
            world["venture"], **_payload(
                refs, idempotency_key="capacity-stale-rejected"))

    today = datetime.now(timezone.utc).date().isoformat()
    replacement = world["workspace"].add_evidence(
        "Operator capacity is 180 minutes for the current month",
        "operator-capacity-log", today, today, "reported_by_source")
    replacement_ref = _make_ref(
        world, store="jsonl:venture", kind="venture_evidence_event",
        locator="venture_evidence_event:" + replacement["id"],
        token="replacement-capacity-evidence")
    corrected_payload = _payload(
        refs, idempotency_key="capacity-corrected", capacity_ref=replacement_ref)
    corrected_payload["variables"]["operator_capacity_minutes_per_month"]["value"] = 180
    corrected = world["service"].append_version(world["venture"], **corrected_payload)

    assert first["state_hash"] in corrected["invalidates"]
    assert corrected["variables"]["operator_capacity_minutes_per_month"]["value"] == 180
    assert world["service"].current(
        world["venture"], principal_id="operator")["reconciliation_status"]["fresh"]
    world["reader"].close()


def test_unsupported_or_cross_venture_sources_fail_closed(tmp_path):
    world = _world(tmp_path)
    other = world["op"].create_venture("other-v")
    with pytest.raises(ValueError, match="different venture"):
        _make_ref(world, store="sqlite:kernel", kind="kernel_ventures_row",
                  locator=f"kernel_ventures_row:{other}", token="foreign-row")
    valid, known = _times()
    unsupported = {
        "store": "sqlite:kernel",
        "record_kind": "operator_operating_constraint_record",
        "record_locator": "operator:capacity",
        "venture_scope": "integration-v",
        "data_basis": "synthetic_rehearsal",
        "content_hash": "sha256:" + "1" * 64,
        "observed_at": _iso(valid),
        "known_at": _iso(known),
        "independence_token": "unsupported-logical-record",
    }
    with pytest.raises(ValueError, match="unsupported kernel source record kind"):
        world["reader"].read(unsupported)

    refs = _refs(world)
    payload = _payload(refs, idempotency_key="unsupported-source")
    payload["variables"]["delivery_capacity_units_per_month"] = _known(
        4, unsupported, units="units_per_month")
    payload["source_manifest"]["sources"].append({
        "source_ref": unsupported,
        "tip_fingerprint": unsupported["content_hash"],
        "read_at": _iso(known),
        "scope_complete": True,
    })
    with pytest.raises(ValueError, match="unsupported kernel source record kind"):
        world["service"].append_version(world["venture"], **payload)
    assert world["service"].version_count(
        world["venture"], principal_id="operator") == 0
    world["reader"].close()


def test_corrupted_venture_ledger_fails_closed_instead_of_silent_freshness(tmp_path):
    world = _world(tmp_path)
    refs = _refs(world)
    world["service"].append_version(world["venture"], **_payload(refs))
    assert world["service"].current(
        world["venture"], principal_id="operator")["reconciliation_status"]["fresh"]

    with open(world["ledger_path"], "a", encoding="utf-8") as handle:
        handle.write('{"kind":"evidence","id":"corrupt"}\n')

    with pytest.raises(ValueError):
        world["service"].current(world["venture"], principal_id="operator")
    world["reader"].close()
