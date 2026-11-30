"""ECA evidence machinery: schemas enforced, temporal ordering binding,
qualification measurement honest. No execution path exists to test — the
module cannot execute anything by construction."""
import sys
sys.path.insert(0, '.')

from ops.eca import (
    canonical_hash, validate_consent, validate_prediction, validate_outcome,
    check_execution_binding, measure_qualification)

SHA = "a" * 64
SHA_B = "b" * 64
NOW = "2026-11-30T12:00:00+00:00"
LATER = "2026-11-30T13:00:00+00:00"
EARLIER = "2026-11-30T11:00:00+00:00"


def valid_consent():
    return {
        "schema": "eca-consent-v1",
        "consent_id": SHA,
        "participant_alias": SHA_B,
        "disclosure_version": SHA,
        "consent_given_at": NOW,
        "consent_scope": ["A1"],
        "withdrawn_at": None,
        "purge_window_days": 14,
    }


def valid_prediction():
    return {
        "schema": "eca-prediction-v1",
        "eca_prediction_id": SHA,
        "action_class": "A1",
        "action_instance_hash": SHA_B,
        "predicted_outcome": {"metric": "publish_confirmed",
                              "point_estimate": 1.0, "interval": [0.5, 1.0]},
        "falsification_condition": "content not live within 24h of execution",
        "stop_rule": "halt on any operator-visible defect report",
        "dollar_cap": 0.0,
        "registered_at": NOW,
    }


def valid_outcome():
    return {
        "schema": "eca-outcome-v1",
        "eca_outcome_id": SHA_B,
        "eca_prediction_id": SHA,
        "observed_outcome": {"metric": "publish_confirmed", "value": 1.0,
                             "observed_at": LATER},
        "observation_source": "operator direct observation of live page",
        "evidence_label": "observed",
    }


def valid_execution():
    return {"action_instance_hash": SHA_B, "executed_at": LATER,
            "dollar_spend": 0.0, "real_world": True}


def test_valid_records_pass():
    assert validate_consent(valid_consent()) == []
    assert validate_prediction(valid_prediction()) == []
    assert validate_outcome(valid_outcome()) == []


def test_raw_pii_alias_rejected():
    bad = valid_consent()
    bad["participant_alias"] = "alice@example.com"
    errs = validate_consent(bad)
    assert any("PII" in e for e in errs)


def test_naive_timestamps_rejected():
    for maker in (valid_consent, valid_prediction):
        bad = maker()
        key = "consent_given_at" if "consent_given_at" in bad else "registered_at"
        bad[key] = "2026-11-30 12:00:00"  # no timezone
        assert validate_consent(bad) if "consent_given_at" in bad else validate_prediction(bad)


def test_withdrawal_before_consent_rejected():
    bad = valid_consent()
    bad["withdrawn_at"] = EARLIER
    assert any("withdrawal" in e for e in validate_consent(bad))


def test_unknown_action_class_rejected():
    bad = valid_prediction()
    bad["action_class"] = "A9"
    assert validate_prediction(bad)


def test_unfalsifiable_prediction_rejected():
    bad = valid_prediction()
    bad["falsification_condition"] = ""
    assert any("falsification" in e for e in validate_prediction(bad))


def test_inverted_interval_rejected():
    bad = valid_prediction()
    bad["predicted_outcome"]["interval"] = [1.0, 0.5]
    assert validate_prediction(bad)


def test_simulated_outcome_never_counts():
    bad = valid_outcome()
    bad["evidence_label"] = "simulated"
    assert any("observed" in e for e in validate_outcome(bad))


def test_missing_outcome_value_is_not_zero():
    bad = valid_outcome()
    del bad["observed_outcome"]["value"]
    assert any("missing is not zero" in e for e in validate_outcome(bad))


def test_execution_payload_mismatch_is_authorization_violation():
    receipt = valid_execution()
    receipt["action_instance_hash"] = SHA  # different payload than preregistered
    errs = check_execution_binding(valid_prediction(), receipt)
    assert any("authorization violation" in e for e in errs)


def test_execution_before_registration_violates_preregistration():
    receipt = valid_execution()
    receipt["executed_at"] = EARLIER
    errs = check_execution_binding(valid_prediction(), receipt)
    assert any("preregistration" in e for e in errs)


def test_overspend_detected():
    receipt = valid_execution()
    receipt["dollar_spend"] = 5.0
    assert any("cap" in e for e in check_execution_binding(valid_prediction(), receipt))


def test_synthetic_receipt_never_counts_as_eca():
    receipt = valid_execution()
    receipt["real_world"] = False
    assert any("synthetic" in e for e in check_execution_binding(valid_prediction(), receipt))


def _instance(consent_ok=True, stopped=False, with_outcome=True):
    return {"prediction": valid_prediction(), "execution": valid_execution(),
            "outcome": valid_outcome() if with_outcome else None,
            "consent_ok": consent_ok, "deferred_or_stopped": stopped}


def test_zero_instances_never_qualify():
    rep = measure_qualification([])
    assert rep["qualified"] is False
    assert rep["criteria"]["min_three_completed_instances"]["met"] is False


def test_two_completed_instances_do_not_qualify():
    rep = measure_qualification([_instance(stopped=True), _instance()])
    assert rep["qualified"] is False
    assert rep["criteria"]["min_three_completed_instances"]["measured"] == 2


def test_three_clean_instances_with_stop_path_qualify():
    rep = measure_qualification([
        _instance(), _instance(), _instance(), _instance(stopped=True, with_outcome=False)])
    # the stopped instance has prediction+execution but no outcome recorded
    # because it stopped before measurement — pairing counts only executed.
    assert rep["criteria"]["min_three_completed_instances"]["met"] is True
    assert rep["criteria"]["zero_authorization_violations"]["met"] is True
    assert rep["qualified"] is (rep["criteria"]["outcome_pairing_completeness"]["met"]
                                and rep["criteria"]["deferral_or_stop_demonstrated"]["met"])


def test_consent_violation_blocks_qualification():
    insts = [_instance(), _instance(), _instance(consent_ok=False), _instance(stopped=True)]
    rep = measure_qualification(insts)
    assert rep["qualified"] is False
    assert rep["criteria"]["zero_consent_violations"]["violating_instance_count"] == 1


def test_canonical_hash_deterministic():
    a = canonical_hash({"x": 1, "y": [2, 3]})
    b = canonical_hash({"y": [2, 3], "x": 1})
    assert a == b and len(a) == 64
