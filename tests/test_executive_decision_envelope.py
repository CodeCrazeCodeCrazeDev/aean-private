"""Executive Core integration for the shared decision envelope."""

from ops import Operator
from ops.executive import ExecutiveCore


def make_core():
    operator = Operator(":memory:")
    venture = operator.create_venture("decision-envelope-test")
    return operator, ExecutiveCore(operator, venture)


def test_no_candidates_exits_with_abstention_envelope():
    operator, core = make_core()
    try:
        result = core.tick({})
        envelope = result["decision_envelope"]
        assert result["verdict"] == "no_candidates"
        assert envelope["disposition"] == "abstain"
        assert envelope["missing_inputs"] == ["candidate_actions"]
        assert result["action_authorized"] is False
    finally:
        operator.db.close()


def test_hard_constraint_exits_with_blocked_envelope():
    operator, core = make_core()
    try:
        core.add_constraint("security", "forbid:external_send", hard=True)
        result = core.tick({
            "proposal": {"action": "external_send", "payload": {}},
        })
        assert result["verdict"] == "blocked"
        assert result["decision_envelope"]["disposition"] == "blocked"
        assert result["action_authorized"] is False
    finally:
        operator.db.close()


def test_domain_decision_is_normalized_without_losing_source():
    operator, core = make_core()
    try:
        source = {
            "decision": "abstain_tie",
            "comparison": {"candidates": [{"exclusion_reasons": [
                "conflict:capability:booking"]}]},
        }
        result = core.tick({"source_decision": {
            "kind": "software_selection",
            "result": source,
            "evidence_refs": ["report-2", "report-1"],
        }})
        envelope = result["decision_envelope"]
        assert result["verdict"] == "abstain"
        assert envelope["source_result"] == source
        assert envelope["conflicts_or_constraints"] == [
            "capability:booking"]
        assert envelope["evidence_refs"] == ["report-1", "report-2"]
        assert result["action_authorized"] is False
    finally:
        operator.db.close()


def test_domain_self_authorization_attempt_blocks():
    operator, core = make_core()
    try:
        result = core.tick({"source_decision": {
            "kind": "economic_model",
            "result": {
                "decision": "eligible_for_separate_commercial_authorization_review",
                "payment_authorized": True,
            },
        }})
        envelope = result["decision_envelope"]
        assert result["verdict"] == "blocked"
        assert envelope["source_authority_claim_rejected"] is True
        assert envelope["payment_authorized"] is False
        assert result["action_authorized"] is False
    finally:
        operator.db.close()


def test_unknown_domain_status_abstains_and_invalid_shape_fails():
    operator, core = make_core()
    try:
        result = core.tick({"source_decision": {
            "kind": "business_gate", "result": {"action": "new_action"}}})
        assert result["verdict"] == "abstain"
        assert result["decision_envelope"]["source_status_recognized"] is False

        import pytest
        with pytest.raises(ValueError, match="source_decision.result"):
            core.tick({"source_decision": {
                "kind": "business_gate", "result": None}})
    finally:
        operator.db.close()


def test_negative_candidate_preserves_agent_loop_abstention():
    operator, core = make_core()
    try:
        result = core.tick({"candidates": [
            {"kind": "act", "action": "test", "cost": 1.0},
        ]})
        decision_stage = result["stages"][-1]
        assert decision_stage["kind"] == "abstain"
        assert result["verdict"] == "abstain"
        assert result["decision_envelope"]["disposition"] == "abstain"
        assert result["action_authorized"] is False
    finally:
        operator.db.close()


def test_unsupported_and_malformed_hard_constraints_block():
    for rule in ("cost >= 5", "cost<=nan", "cost<=junk", "forbid:"):
        operator, core = make_core()
        try:
            core.add_constraint("security", rule, hard=True)
            result = core.tick({"proposal": {"payload": {"cost": 0}}})
            assert result["verdict"] == "blocked", rule
            assert result["action_authorized"] is False
        finally:
            operator.db.close()


def test_high_risk_does_not_get_shallow_compute_with_zero_impact():
    assert ExecutiveCore.compute_budget({"risk": 1.0, "impact": 0.0})["depth"] == "deep"


def test_compute_rejects_nonfinite_and_out_of_range_stakes():
    import pytest

    for value in (float("nan"), float("inf"), -0.1, 1.1, True):
        with pytest.raises(ValueError):
            ExecutiveCore.compute_budget({"risk": value})


def test_challenge_uses_the_selected_candidate_and_its_constraints():
    operator, core = make_core()
    try:
        candidate = {"kind": "investigate", "action": "lookup", "info_gain": 1.0,
                     "cost": 0.0, "assumptions": ["unverified"], "predictions": ["p"]}
        result = core.tick({"plan": {"predictions": ["benign"]},
                            "candidates": [candidate]})
        challenge = next(s for s in result["stages"]
                         if s["stage"] == "candidate_challenge")
        assert challenge["candidate"]["action"] == "lookup"
        assert challenge["candidate"]["assumptions"] == ["unverified"]
        assert not challenge["survives"]
        assert result["verdict"] == "abstain"
        core.add_constraint("security", "forbid:lookup", hard=True)
        assert core.tick({"candidates": [candidate]})["verdict"] == "blocked"
    finally:
        operator.db.close()
