"""onboarding-records-v1: intake lifecycle records — aliases only,
terminal states never reopen."""
import json

import pytest

from ops.onboarding_records import CONTRACT, OnboardingStore


def test_receive_list_and_idempotency():
    s = OnboardingStore()
    a = s.receive("app-1", "expert-alias-a", "warm_contact",
                  note="met at meetup")
    assert a["state"] == "applied"
    assert a["events"][0]["to"] == "applied"
    # same input returns existing; different fields error
    assert s.receive("app-1", "expert-alias-a",
                     "warm_contact")["state"] == "applied"
    with pytest.raises(ValueError, match="different fields"):
        s.receive("app-1", "other-alias", "warm_contact")
    with pytest.raises(ValueError, match="slug"):
        s.receive("Bad ID!", "a", "c")
    with pytest.raises(ValueError, match="applicant_alias"):
        s.receive("app-2", " ", "c")
    with pytest.raises(PermissionError):
        s.receive("app-2", "a", "c", by="agent")
    assert len(s.list()) == 1


def test_lifecycle_and_terminal_states():
    s = OnboardingStore()
    s.receive("app-1", "a", "ch")
    s.transition("app-1", "screening", note="docs ok")
    s.transition("app-1", "accepted", note="first call done")
    assert s.get("app-1")["state"] == "accepted"
    with pytest.raises(ValueError, match="illegal transition"):
        s.transition("app-1", "screening")  # accepted is terminal
    s.receive("app-2", "b", "ch")
    s.transition("app-2", "rejected")
    s.receive("app-3", "c", "ch")
    s.transition("app-3", "screening")
    s.transition("app-3", "paused", note="waiting for docs")
    s.transition("app-3", "screening")
    s.transition("app-3", "withdrawn")
    assert {a["state"] for a in s.list()} == {"accepted", "rejected",
                                             "withdrawn"}
    assert [a["application_id"] for a in s.list("accepted")] \
        == ["app-1"]
    with pytest.raises(KeyError):
        s.transition("ghost", "screening")


def test_summary_and_persistence(tmp_path):
    path = str(tmp_path / "onb.json")
    s = OnboardingStore(path)
    s.receive("app-1", "a", "ch")
    s.receive("app-2", "b", "ch")
    s.transition("app-1", "screening")
    s.transition("app-1", "accepted")
    summ = s.summary()
    assert summ["total"] == 2
    assert summ["by_state"] == {"accepted": 1, "applied": 1}
    assert summ["advisory_only"] and summ["mutates"] is False
    s2 = OnboardingStore.load(path)
    assert s2.get("app-1")["state"] == "accepted"
    assert len(s2.get("app-1")["events"]) == 3
    # fail-closed load: bad contract rejected, bad apps dropped
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "contract": CONTRACT,
        "applications": {
            "ok-app": {"applicant_alias": "x", "channel": "c",
                       "state": "applied", "events": []},
            "bad app!": {"applicant_alias": "y", "state": "applied",
                         "events": []},
            "bad-state": {"applicant_alias": "z", "state": "hired",
                          "events": []}}}))
    s3 = OnboardingStore.load(str(bad))
    assert set(s3._apps) == {"ok-app"}
    assert len(s3.load_report) == 2
    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"contract": "other"}))
    with pytest.raises(ValueError, match="contract"):
        OnboardingStore.load(str(wrong))
