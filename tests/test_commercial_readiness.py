"""commercial-readiness-v1 documentation gates and authority boundaries."""

import time

import pytest

from ops.commercial_readiness import (RESEARCH_CONTROLS,
                                      RESEARCH_CONTROL_EVIDENCE_KINDS,
                                      CommercialReadinessService)
from ops.kernel import Operator, PermissionDenied
from scripts.commercial_readiness import build_parser


def _setup():
    op = Operator(":memory:")
    venture_id = op.create_venture("commercial-readiness-fixture")
    op.register_agent("compliance-researcher", "worker")
    op.register_agent("compliance-verifier", "verifier")
    op.grant(venture_id, "compliance:record", 1, "operator")
    op.grant(venture_id, "compliance:assess", 1, "operator")
    op.grant(venture_id, "compliance:review", 1, "operator")
    return op, CommercialReadinessService(op), venture_id


def _report(op, venture_id, source_id="compliance-bundle"):
    artifact = op.store_artifact(
        venture_id, source_id, content="synthetic reviewed control evidence",
        excerpt="synthetic reviewed control evidence",
        observed_at=time.time() - 2, agent_id="compliance-researcher")
    report = op.submit_report(
        venture_id, "compliance-researcher",
        "synthetic reviewed control evidence", "reported_by_source",
        evidence=[artifact], known_at=time.time() - 1)
    op.verify_report(report, "compliance-verifier", "supported")
    op.commit_report(report)
    return report, source_id


def _payload(report_id, source_id, control, *,
             determination="present", supersedes=None,
             reviewed_at=None, expires_at=None, evidence_kind=None,
             reviewed_by=None):
    reviewed_at = reviewed_at if reviewed_at is not None else time.time() - 1
    expires_at = expires_at if expires_at is not None else time.time() + 3600
    evidence_kind = evidence_kind or {
        "data_role_and_odpc_assessment": "professional_review",
        "deletion_and_correction_procedure": "test_receipt",
        "direct_marketing_assessment": "authoritative_source",
        "no_commerce_execution_boundary": "test_receipt",
    }.get(control, "internal_procedure")
    reviewed_by = reviewed_by or (
        "compliance-verifier" if evidence_kind == "professional_review"
        else "operator")
    payload = {
        "control_name": control, "determination": determination,
        "jurisdiction": "KE", "evidence_kind": evidence_kind,
        "source_id": source_id, "report_id": report_id,
        "reviewed_by": reviewed_by, "reviewed_at": reviewed_at,
        "expires_at": expires_at,
        "notes": "synthetic control fixture; not legal advice",
    }
    if supersedes:
        payload["supersedes"] = supersedes
    return payload


def _record(service, venture_id, report_id, source_id, control, *,
            key=None, **kwargs):
    return service.record_control(
        venture_id,
        _payload(report_id, source_id, control, **kwargs),
        idempotency_key=key or "control-" + control)


def test_missing_records_block_and_never_grant_authority():
    op, service, venture_id = _setup()
    result = service.assess(venture_id, "research_pilot")
    assert result["status"] == "blocked"
    assert result["blocker_count"] == len(RESEARCH_CONTROLS)
    assert result["readiness_only"] is True
    assert result["authority_granted"] is False
    assert result["payment_authorized"] is False
    assert result["legal_clearance"] is False
    assert result["pilot_execution_authorized"] is False
    assert result["human_review"] == {"status": "not_reviewed", "review_id": None}
    assert result["event_chain_valid"] is True
    op.db.close()


def test_complete_research_documents_reach_human_review_not_authority():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    for control, _ in RESEARCH_CONTROLS:
        determination = ("not_applicable" if
                         control == "direct_marketing_assessment" else "present")
        _record(service, venture_id, report_id, source_id, control,
                determination=determination)
    result = service.assess(venture_id, "research_pilot")
    assert result["status"] == "ready_for_human_review"
    assert result["blocker_count"] == 0
    assert result["authority_granted"] is False
    assert result["payment_authorized"] is False
    assert result["legal_clearance"] is False
    assert result["pilot_execution_authorized"] is False
    assert result["human_review"]["status"] == "not_reviewed"
    assert service.assess(venture_id, "paid_advisory")["status"] == "blocked"
    op.db.close()


def test_correction_to_unresolved_immediately_blocks_gate_and_retry_is_idempotent():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    records = {}
    for control, _ in RESEARCH_CONTROLS:
        records[control] = _record(
            service, venture_id, report_id, source_id, control)
    original = records["consent_and_withdrawal"]["record_id"]
    reviewed_at = time.time() - 1
    expires_at = time.time() + 3600
    corrected = _record(
        service, venture_id, report_id, source_id,
        "consent_and_withdrawal", determination="unresolved",
        key="consent-correction", supersedes=original,
        reviewed_at=reviewed_at, expires_at=expires_at)
    replayed = _record(
        service, venture_id, report_id, source_id,
        "consent_and_withdrawal", determination="unresolved",
        key="consent-correction", supersedes=original,
        reviewed_at=reviewed_at, expires_at=expires_at)
    assert corrected["replayed"] is False and replayed["replayed"] is True
    result = service.assess(venture_id, "research_pilot")
    check = next(row for row in result["checks"]
                 if row["control_name"] == "consent_and_withdrawal")
    assert check["failures"] == ["determination_unresolved"]
    assert result["status"] == "blocked"
    op.db.close()


def test_expiry_and_not_applicable_on_mandatory_control_block():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    for control, _ in RESEARCH_CONTROLS:
        determination = ("not_applicable" if
                         control == "consent_and_withdrawal" else "present")
        _record(service, venture_id, report_id, source_id, control,
                determination=determination)
    result = service.assess(venture_id, "research_pilot",
                            as_of=time.time() + 7200)
    consent = next(row for row in result["checks"]
                   if row["control_name"] == "consent_and_withdrawal")
    assert "not_applicable_not_allowed" in consent["failures"]
    assert "review_expired" in consent["failures"]
    assert result["status"] == "blocked"
    op.db.close()


def test_foreign_venture_report_cannot_support_control():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    other = op.create_venture("other")
    op.grant(other, "compliance:record", 1, "operator")
    op.grant(other, "compliance:assess", 1, "operator")
    with pytest.raises(PermissionDenied):
        _record(service, other, report_id, source_id,
                "consent_and_withdrawal")
    assert service.assess(other, "research_pilot")["status"] == "blocked"
    op.db.close()


def test_human_review_is_snapshot_bound_idempotent_and_grants_nothing():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    for control, _ in RESEARCH_CONTROLS:
        _record(service, venture_id, report_id, source_id, control)
    assessment = service.assess(venture_id, "research_pilot")
    reviewed = service.review(
        venture_id, "research_pilot", decision="approved",
        expected_snapshot_hash=assessment["control_snapshot_hash"],
        notes="Operator accepts the documentation for bounded pilot planning only.",
        idempotency_key="gate-a-review")
    replayed = service.review(
        venture_id, "research_pilot", decision="approved",
        expected_snapshot_hash=assessment["control_snapshot_hash"],
        notes="Operator accepts the documentation for bounded pilot planning only.",
        idempotency_key="gate-a-review")
    assert reviewed["replayed"] is False
    assert replayed["replayed"] is True
    assert replayed["review_id"] == reviewed["review_id"]
    for key in ("authority_granted", "payment_authorized", "legal_clearance",
                "pilot_execution_authorized"):
        assert reviewed[key] is False
    current = service.assess(venture_id, "research_pilot")
    assert current["human_review"]["status"] == "approved"
    assert current["human_review"]["review_id"] == reviewed["review_id"]
    op.db.close()


def test_review_refuses_blocked_or_changed_snapshot_and_key_reuse():
    op, service, venture_id = _setup()
    blocked = service.assess(venture_id, "research_pilot")
    with pytest.raises(PermissionDenied, match="blocked readiness"):
        service.review(
            venture_id, "research_pilot", decision="approved",
            expected_snapshot_hash=blocked["control_snapshot_hash"],
            notes="Cannot approve missing controls.",
            idempotency_key="blocked-review")

    report_id, source_id = _report(op, venture_id)
    records = {}
    for control, _ in RESEARCH_CONTROLS:
        records[control] = _record(
            service, venture_id, report_id, source_id, control)
    ready = service.assess(venture_id, "research_pilot")
    with pytest.raises(PermissionDenied, match="snapshot changed"):
        service.review(
            venture_id, "research_pilot", decision="approved",
            expected_snapshot_hash="0" * 64, notes="Wrong snapshot.",
            idempotency_key="wrong-snapshot")
    reviewed = service.review(
        venture_id, "research_pilot", decision="rejected",
        expected_snapshot_hash=ready["control_snapshot_hash"],
        notes="Operator requires a clearer procedure.",
        idempotency_key="one-review")
    with pytest.raises(ValueError, match="idempotency key reused"):
        service.review(
            venture_id, "research_pilot", decision="approved",
            expected_snapshot_hash=ready["control_snapshot_hash"],
            notes="A different decision cannot reuse the key.",
            idempotency_key="one-review")
    assert reviewed["decision"] == "rejected"

    consent_id = records["consent_and_withdrawal"]["record_id"]
    _record(
        service, venture_id, report_id, source_id,
        "consent_and_withdrawal", determination="unresolved",
        key="consent-now-unresolved", supersedes=consent_id)
    changed = service.assess(venture_id, "research_pilot")
    assert changed["status"] == "blocked"
    assert changed["human_review"]["status"] == "stale"
    replayed_after_change = service.review(
        venture_id, "research_pilot", decision="rejected",
        expected_snapshot_hash=ready["control_snapshot_hash"],
        notes="Operator requires a clearer procedure.",
        idempotency_key="one-review")
    assert replayed_after_change["replayed"] is True
    assert replayed_after_change["review_id"] == reviewed["review_id"]
    op.db.close()


def test_cli_exposes_explicit_snapshot_bound_review_fields():
    args = build_parser().parse_args([
        "review", "--db", "fixture.sqlite", "--venture", "1",
        "--stage", "research_pilot", "--decision", "approved",
        "--expected-snapshot-hash", "a" * 64,
        "--notes", "Documentation review only.",
        "--reviewed-by", "operator", "--idempotency-key", "review-1",
    ])
    assert args.command == "review"
    assert args.stage == "research_pilot"
    assert args.decision == "approved"
    assert args.expected_snapshot_hash == "a" * 64
    assert args.idempotency_key == "review-1"


def test_gate_a_controls_require_control_specific_evidence_kinds():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    assert set(RESEARCH_CONTROL_EVIDENCE_KINDS) == {
        name for name, _ in RESEARCH_CONTROLS}
    invalid = {
        "data_role_and_odpc_assessment": "internal_procedure",
        "deletion_and_correction_procedure": "internal_procedure",
        "direct_marketing_assessment": "internal_procedure",
        "no_commerce_execution_boundary": "internal_procedure",
    }
    for control, evidence_kind in invalid.items():
        with pytest.raises(ValueError, match="requires evidence kind"):
            _record(service, venture_id, report_id, source_id, control,
                    evidence_kind=evidence_kind, key="bad-" + control)
    assert service.assess(venture_id, "research_pilot")["status"] == "blocked"
    op.db.close()


def test_assessment_rechecks_legacy_or_tampered_evidence_kind():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    for control, _ in RESEARCH_CONTROLS:
        _record(service, venture_id, report_id, source_id, control)
    assert service.assess(venture_id, "research_pilot")["status"] == \
        "ready_for_human_review"
    op.db.execute(
        "UPDATE commercial_readiness_records SET evidence_kind=? "
        "WHERE venture_id=? AND control_name=? AND lifecycle_status='active'",
        ("internal_procedure", venture_id,
         "data_role_and_odpc_assessment"))
    op.db.commit()
    result = service.assess(venture_id, "research_pilot")
    control = next(row for row in result["checks"]
                   if row["control_name"] ==
                   "data_role_and_odpc_assessment")
    assert result["status"] == "blocked"
    assert control["evidence_kind"] == "internal_procedure"
    assert control["allowed_evidence_kinds"] == ["professional_review"]
    assert control["failures"] == ["evidence_kind_not_allowed"]
    op.db.close()


def test_professional_review_binds_registered_verifier_identity():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    with pytest.raises(PermissionDenied, match="bound report verifier"):
        _record(
            service, venture_id, report_id, source_id,
            "data_role_and_odpc_assessment", reviewed_by="operator",
            key="wrong-professional")

    op.register_agent("worker-reviewer", "worker")
    artifact = op.store_artifact(
        venture_id, "worker-reviewed", content="not professionally bound",
        excerpt="not professionally bound", observed_at=time.time() - 2,
        agent_id="compliance-researcher")
    worker_report = op.submit_report(
        venture_id, "compliance-researcher", "not professionally bound",
        "reported_by_source", evidence=[artifact], known_at=time.time() - 1)
    op.verify_report(worker_report, "worker-reviewer", "supported")
    op.commit_report(worker_report)
    with pytest.raises(PermissionDenied, match="registered verifier"):
        _record(
            service, venture_id, worker_report, "worker-reviewed",
            "data_role_and_odpc_assessment", reviewed_by="worker-reviewer",
            key="worker-role-review")
    op.db.close()


def test_check_control_validates_without_recording():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    payload = _payload(report_id, source_id, "consent_and_withdrawal")
    result = service.check_control(
        venture_id, payload, idempotency_key="check-consent")
    assert result["status"] == "ready_to_record"
    assert result["recorded"] is False
    assert result["binding"]["verifier_id"] == "compliance-verifier"
    for key in ("authority_granted", "payment_authorized",
                "legal_clearance", "pilot_execution_authorized"):
        assert result[key] is False
    count = op.db.execute(
        "SELECT COUNT(*) AS c FROM commercial_readiness_records"
    ).fetchone()["c"]
    assert count == 0
    op.db.close()


def test_check_control_mirrors_replay_and_correction_state():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    reviewed_at = time.time() - 1
    expires_at = time.time() + 3600
    first = _record(
        service, venture_id, report_id, source_id,
        "consent_and_withdrawal", key="consent-1",
        reviewed_at=reviewed_at, expires_at=expires_at)
    payload = _payload(
        report_id, source_id, "consent_and_withdrawal",
        reviewed_at=reviewed_at, expires_at=expires_at)
    replay = service.check_control(
        venture_id, payload, idempotency_key="consent-1")
    assert replay["status"] == "would_replay"
    assert replay["record_id"] == first["record_id"]
    with pytest.raises(ValueError, match="active control exists"):
        service.check_control(
            venture_id, payload, idempotency_key="consent-2")
    correction = _payload(
        report_id, source_id, "consent_and_withdrawal",
        determination="unresolved", supersedes=first["record_id"])
    checked = service.check_control(
        venture_id, correction, idempotency_key="consent-correction")
    assert checked["status"] == "ready_to_record"
    assert checked["supersedes_record_id"] == first["record_id"]
    op.db.close()


def test_check_control_rejects_unbound_source_and_wrong_verifier():
    op, service, venture_id = _setup()
    report_id, source_id = _report(op, venture_id)
    with pytest.raises(PermissionDenied):
        service.check_control(
            venture_id,
            _payload(report_id, "missing-source", "consent_and_withdrawal"),
            idempotency_key="bad-source")
    with pytest.raises(PermissionDenied, match="bound report verifier"):
        service.check_control(
            venture_id,
            _payload(report_id, source_id,
                     "data_role_and_odpc_assessment",
                     reviewed_by="operator"),
            idempotency_key="bad-verifier")
    op.db.close()


def test_cli_exposes_check_fields():
    args = build_parser().parse_args([
        "check", "--db", "fixture.sqlite", "--venture", "1",
        "--record", "control.json", "--idempotency-key", "check-1",
    ])
    assert args.command == "check"
    assert args.record == "control.json"
    assert args.idempotency_key == "check-1"
