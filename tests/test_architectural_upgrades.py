"""Contract checks for architectural-upgrades-v1."""
import copy
import json

import pytest

from scripts import architectural_upgrades as au

DOC = json.loads(au.DEFAULT.read_text(encoding="utf-8"))


def test_current_contract_valid():
    r = au.verify(DOC)
    assert r["valid"], r["errors"]
    assert r["upgrades"] == 7


@pytest.mark.parametrize("tamper", [
    lambda d: d.update(protocol_id="x"),
    lambda d: d.update(external_actions_authorized=True),
    lambda d: d.update(new_spending_cap=50),
    lambda d: d["upgrades"].pop(),
    lambda d: d["upgrades"].reverse(),
    lambda d: d["upgrades"][0].update(module="ops/nope.py"),
    lambda d: d["upgrades"][1].update(protocol="other-v1"),
    lambda d: d["upgrades"][2].update(evidence_ceiling="real_customers"),
    lambda d: d["upgrades"][3].update(binds=[]),
    lambda d: d["deferred_protocols"][0].update(implemented=True),
    lambda d: d["deferred_protocols"].pop(),
    lambda d: d["current_decision"].update(validated_customers=True),
    lambda d: d["current_decision"].update(ap2_implemented=True),
])
def test_tampering_fails_closed(tamper):
    d = copy.deepcopy(DOC)
    tamper(d)
    assert not au.verify(d)["valid"]


def test_safety_kernel_independence_and_hook_enforced(tmp_path):
    for rel in ["audit", "ops", "tests"]:
        (tmp_path / rel).mkdir()
    for u in DOC["upgrades"]:
        for rel in [u["module"], u["test"], *u["binds"]]:
            src = au.ROOT / rel
            (tmp_path / rel).write_text(src.read_text(encoding="utf-8"),
                                        encoding="utf-8")
    assert au.verify(DOC, tmp_path)["valid"]
    sk = tmp_path / "ops/safety_kernel.py"
    sk.write_text("from .planner import x\n" + sk.read_text(), "utf-8")
    assert not au.verify(DOC, tmp_path)["valid"]
    sk.write_text((au.ROOT / "ops/safety_kernel.py").read_text(), "utf-8")
    k = tmp_path / "ops/kernel.py"
    k.write_text(k.read_text().replace("require_reserved", "noop"), "utf-8")
    assert not au.verify(DOC, tmp_path)["valid"]


def test_new_slices_enforce_tenant_ownership():
    from ops import Operator
    from ops.economic_world_model import EconomicWorldModel
    from ops.execution_fabric import ExecutionFabric
    from ops.kernel import PermissionDenied
    from ops.safety_kernel import EconomicSafetyKernel
    from ops.software_commerce import SoftwareCommerce
    from ops.tenant_access import TenantAccess

    op = Operator(":memory:")
    va = op.create_venture("tenant-a")
    access = TenantAccess(op)
    for org, owner in (("org-a", "alice"), ("org-b", "bob")):
        access.create_organization(org, org, owner, idempotency_key=org)
    for action in ("data:research:read", "research:write",
                   "data:financial:read", "financial:write",
                   "financial:configure", "data:order:read", "order:write",
                   "data:workflow:read", "workflow:write"):
        access.set_policy("org-a", action, 0, data_class="sensitive",
                          idempotency_key=f"a-{action}")
    with pytest.raises(PermissionDenied):
        access.bind_venture("org-a", va, idempotency_key="bind-a-missing",
                            by="alice")
    access.set_policy("org-a", "tenant:venture:bind", 3,
                      data_class="tenant_ownership",
                      idempotency_key="a-tenant:venture:bind")
    with pytest.raises(PermissionDenied):
        access.bind_venture("org-a", va, idempotency_key="bind-a-bob",
                            by="bob")
    access.bind_venture("org-a", va, idempotency_key="bind-a", by="alice")

    ewm = EconomicWorldModel(op, va, principal_id="alice")
    ewm.add_entity("acme", "business")
    assert ewm.state()["entities"] is not None
    foreign = [
        lambda: EconomicWorldModel(op, va, principal_id="bob").state(),
        lambda: EconomicWorldModel(op, va, principal_id="bob")
        .add_entity("x", "business"),
        lambda: EconomicSafetyKernel(op, va, principal_id="bob")
        .evaluate({}),
        lambda: EconomicSafetyKernel(op, va, principal_id="bob")
        .set_policy({}),
        lambda: SoftwareCommerce(op, va, principal_id="bob").stage(1),
        lambda: ExecutionFabric(op, va, principal_id="bob").status(1),
        lambda: ExecutionFabric(op, va).define("w", []),
    ]
    for call in foreign:
        with pytest.raises(PermissionDenied):
            call()
    assert EconomicSafetyKernel(op, va, principal_id="alice") \
        .evaluate({})["allowed"] is False
