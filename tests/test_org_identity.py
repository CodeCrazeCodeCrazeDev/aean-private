"""org-identity-v1: operator-maintained org/member/venture-role
directory. Informational reads; authorizes nothing."""
import json

import pytest

from ops.org_identity import CONTRACT, OrgDirectory


def test_create_list_and_role_lookup():
    d = OrgDirectory()
    org = d.create_org("acme", "Acme Ltd", "owner-1")
    assert org["members"] == {"owner-1": "owner"}
    assert org["ventures"] == []
    assert d.role_of("acme", "owner-1") == "owner"
    assert d.role_of("acme", "ghost") is None
    assert d.role_of("nope", "owner-1") is None
    assert [o["org_id"] for o in d.list()] == ["acme"]


def test_members_and_last_owner_guard():
    d = OrgDirectory()
    d.create_org("acme", "Acme", "o1")
    d.add_member("acme", "a1", "admin")
    d.add_member("acme", "v1", "viewer")
    assert d.members("acme") == {"o1": "owner", "a1": "admin",
                                "v1": "viewer"}
    with pytest.raises(ValueError, match="last owner"):
        d.remove_member("acme", "o1")
    d.remove_member("acme", "v1")
    assert "v1" not in d.members("acme")
    with pytest.raises(ValueError, match="role"):
        d.add_member("acme", "x", "superuser")


def test_venture_attach_detach_and_lookup():
    d = OrgDirectory()
    d.create_org("acme", "Acme", "o1")
    d.attach_venture("acme", 7)
    d.attach_venture("acme", "venture-b")
    assert d.orgs_for_venture(7) == ["acme"]
    assert d.orgs_for_venture("7") == ["acme"]  # str/int agnostic
    assert set(d.orgs_for_venture("venture-b")) == {"acme"}
    d.detach_venture("acme", 7)
    assert d.orgs_for_venture(7) == []
    assert d.orgs_for_venture("venture-b") == ["acme"]


def test_validation_and_operator_only():
    d = OrgDirectory()
    with pytest.raises(PermissionError):
        d.create_org("acme", "A", "o", by="agent")
    with pytest.raises(ValueError, match="slug"):
        d.create_org("Bad ID!", "A", "o")
    with pytest.raises(ValueError, match="name"):
        d.create_org("acme", " ", "o")
    d.create_org("acme", "Acme", "o1")
    with pytest.raises(ValueError, match="already exists"):
        d.create_org("acme", "Acme2", "o2")
    with pytest.raises(KeyError):
        d.add_member("ghost", "a", "member")


def test_persistence_roundtrip_and_fail_closed(tmp_path):
    path = str(tmp_path / "orgs.json")
    d = OrgDirectory(path)
    d.create_org("acme", "Acme", "o1")
    d.add_member("acme", "a1", "member")
    d.attach_venture("acme", 3)
    d2 = OrgDirectory.load(path)
    assert d2.role_of("acme", "a1") == "member"
    assert d2.orgs_for_venture(3) == ["acme"]
    # malformed store fails closed: bad contract rejected, bad orgs
    # dropped into load_report
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "contract": CONTRACT,
        "orgs": {"ok-org": {"name": "n", "members": {"a": "viewer"},
                           "ventures": []},
                 "bad org!": {"name": "x", "members": {},
                              "ventures": []},
                 "bad-role": {"name": "y",
                              "members": {"a": "root"},
                              "ventures": []}}}))
    d3 = OrgDirectory.load(str(bad))
    assert set(d3._orgs) == {"ok-org"}
    assert len(d3.load_report) == 2
    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"contract": "other"}))
    with pytest.raises(ValueError, match="contract"):
        OrgDirectory.load(str(wrong))
