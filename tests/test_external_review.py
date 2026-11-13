"""external-review-v1 — bind external reviewer evidence; preserve
untested/independence state (CG-06)."""

import pytest

from ops.external_review import (ATTACK_CLASSES, ExternalReviewFabric,
                                 PROTOCOL)
from ops.kernel import Operator


@pytest.fixture
def fab():
    op = Operator(":memory:")
    yield ExternalReviewFabric(op)
    op.db.close()


def test_bind_records_unverified_claim_with_provenance(fab):
    rid = fab.bind_external_review(
        reviewer_id="dr-smith", reviewer_kind="human",
        target="strategy", attack_class="causal",
        verdict="concern", findings=["untested confounder X"],
        evidence={"report": "pdf-text"}, evidence_ref="drive://r1")
    rows = fab.reviews()
    assert len(rows) == 1 and rows[0]["id"] == rid
    r = rows[0]
    assert r["claim_status"] == "unverified"
    assert r["independence"] == "declared"
    assert r["evidence_sha256"] and len(r["evidence_sha256"]) == 64
    assert r["attested_by"] is None


def test_bind_validates_vocabulary_and_never_asserts_independence(fab):
    with pytest.raises(ValueError):
        fab.bind_external_review(reviewer_id="x", reviewer_kind="human",
                                 target="t", attack_class="causal",
                                 verdict="pass", independence="verified")
    with pytest.raises(ValueError):
        fab.bind_external_review(reviewer_id="x",
                                 reviewer_kind="insider",
                                 target="t", attack_class="causal",
                                 verdict="pass")
    with pytest.raises(ValueError):
        fab.bind_external_review(reviewer_id="x", reviewer_kind="human",
                                 target="t", attack_class="causal",
                                 verdict="looks-good")


def test_attestation_is_explicit_and_not_independence(fab):
    rid = fab.bind_external_review(
        reviewer_id="ext-model", reviewer_kind="external_model",
        target="memory", attack_class="data", verdict="pass")
    with pytest.raises(ValueError):
        fab.attest_external_review(rid, "")
    out = fab.attest_external_review(rid, "operator")
    assert out["claim_status"] == "attested"
    assert "declared_unverified" in out["independence"]
    row = fab.reviews()[0]
    assert row["claim_status"] == "attested"
    assert row["attested_by"] == "operator"
    with pytest.raises(ValueError):
        fab.attest_external_review(rid, "operator")  # once only


def test_coverage_preserves_untested_and_internal_states(fab):
    # one external review on causal; seed an internal attack on data
    from ops.adversary import AdversarialFabric
    AdversarialFabric(fab.op)  # creates attacks/vulnerabilities tables
    fab.bind_external_review(
        reviewer_id="rev", reviewer_kind="external_service",
        target="hypotheses", attack_class="causal", verdict="fail")
    fab.op.db.execute(
        "INSERT INTO adversaries(name,attack_class,objective,created_at)"
        " VALUES('red-team','data','find leaks',1.0)")
    fab.op.db.commit()
    cov = fab.external_coverage()
    assert cov["protocol"] == PROTOCOL
    cells = cov["cells"]
    assert set(cells) == set(ATTACK_CLASSES)
    assert cells["causal"]["state"] == "external"
    assert cells["causal"]["independence"] == "declared_unverified"
    # 'data' has no review; if attacks table seeded it shows internal
    # else untested — either way it is NOT external
    assert cells["data"]["state"] == "internal"  # adversary exists
    # federation seeds internal adversaries across classes, so
    # un-reviewed cells are internal — never external, never hidden
    assert cells["logical"]["state"] == "internal"
    assert cells["logical"]["independence"] is None
    assert cov["summary"]["external"] == 1
    assert cov["summary"]["internal"] >= 1


def test_coverage_without_adversary_fabric_marks_untested(fab):
    # no AdversarialFabric on this op.db -> every un-reviewed cell
    # stays honestly 'untested' rather than pretending coverage
    cov = fab.external_coverage()
    assert all(c["state"] == "untested" for c in cov["cells"].values())
    assert cov["summary"] == {"external": 0, "internal": 0,
                              "untested": len(ATTACK_CLASSES)}
