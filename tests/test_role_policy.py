"""role-policy-v1: declared role->level mappings — informational,
never a grant."""
import json

import pytest

from ops.org_identity import OrgDirectory
from ops.role_policy import (CONTRACT, DEFAULT_ROLE_LEVELS,
                             RolePolicyStore)


def _org():
    orgs = OrgDirectory()
    orgs.create_org("acme", "Acme", "owner-1")
    orgs.add_member("acme", "dev-1", "member")
    orgs.add_member("acme", "aud-1", "viewer")
    return orgs


def test_defaults_and_effective():
    pol = RolePolicyStore()
    orgs = _org()
    p = pol.set_policy("acme")
    assert p["role_levels"] == DEFAULT_ROLE_LEVELS
    r = pol.effective(orgs, "acme", "owner-1", required_level=3)
    assert r["allowed_by_policy"] is True and r["role"] == "owner"
    assert r["authorizes"] is False and r["kernel_enforces"] is True
    r2 = pol.effective(orgs, "acme", "aud-1", required_level=1)
    assert r2["allowed_by_policy"] is False
    assert r2["reason"] == "below_policy_level"


def test_missing_org_member_policy_fail_closed():
    pol = RolePolicyStore()
    orgs = _org()
    r = pol.effective(orgs, "acme", "owner-1")
    assert r["allowed_by_policy"] is False
    assert r["reason"] == "no_policy_declared"
    pol.set_policy("acme")
    r2 = pol.effective(orgs, "acme", "ghost")
    assert r2["allowed_by_policy"] is False
    assert r2["reason"] == "not_a_member"
    pol.set_policy("acme", {"member": 1})  # viewer unmapped
    r3 = pol.effective(orgs, "acme", "aud-1")
    assert r3["allowed_by_policy"] is False
    assert r3["reason"] == "role_unmapped" and r3["role"] == "viewer"


def test_validation_and_operator_only():
    pol = RolePolicyStore()
    with pytest.raises(PermissionError):
        pol.set_policy("acme", by="agent")
    with pytest.raises(ValueError, match="unknown role"):
        pol.set_policy("acme", {"superuser": 3})
    with pytest.raises(ValueError, match="level"):
        pol.set_policy("acme", {"owner": 4})
    with pytest.raises(ValueError, match="empty"):
        pol.set_policy("acme", {})
    pol.set_policy("acme")
    assert pol.remove_policy("acme") is True
    assert pol.remove_policy("acme") is False


def test_persistence_and_fail_closed(tmp_path):
    path = str(tmp_path / "pol.json")
    pol = RolePolicyStore(path)
    pol.set_policy("acme", {"owner": 3, "member": 1})
    pol2 = RolePolicyStore.load(path)
    assert pol2.get_policy("acme")["role_levels"] == \
        {"owner": 3, "member": 1}
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "contract": CONTRACT,
        "policies": {
            "ok": {"role_levels": {"owner": 3}},
            "bad-role": {"role_levels": {"root": 3}},
            "bad-level": {"role_levels": {"owner": 9}}}}))
    pol3 = RolePolicyStore.load(str(bad))
    assert set(pol3._policies) == {"ok"}
    assert len(pol3.load_report) == 2
    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"contract": "other"}))
    with pytest.raises(ValueError, match="contract"):
        RolePolicyStore.load(str(wrong))
