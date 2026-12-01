import pytest
from ops.kernel import Operator
from ops.provider_registry import ProviderRegistry


@pytest.fixture
def reg(tmp_path):
    return ProviderRegistry(Operator(str(tmp_path / "k.db")))


def cert(cid, verdict="promote"):
    return {"certificate_id": "eval-1", "candidate_id": cid,
            "verdict": verdict}


def test_rejected_candidate_never_activates(reg):
    r = reg.register("forecaster", {"kind": "ranker", "v": 1})
    with pytest.raises(PermissionError):
        reg.promote("forecaster", r["id"], cert(r["id"], "reject"))
    with pytest.raises(PermissionError):
        reg.activate("forecaster", r["id"])
    assert reg.active_version("forecaster") is None


def test_promote_activate_rollback(reg):
    r = reg.register("forecaster", {"kind": "ranker", "v": 1})
    reg.promote("forecaster", r["id"], cert(r["id"]))
    reg.activate("forecaster", r["id"])
    assert reg.active_version("forecaster") == r["id"]
    r2 = reg.register("forecaster", {"kind": "ranker", "v": 2})
    reg.rollback("forecaster", r["id"], "regression in canary")
    assert reg.active_version("forecaster") == r["id"]


def test_certificate_binding(reg):
    r = reg.register("p", {"v": 1})
    with pytest.raises(PermissionError):
        reg.promote("p", r["id"], cert("other-id"))


def test_lineage_is_append_only(reg):
    r = reg.register("p", {"v": 1})
    reg.register("p", {"v": 2})
    st = reg.status("p")
    assert len(st["versions"]) == 2 and len(st["lineage"]) == 2
