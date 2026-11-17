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
