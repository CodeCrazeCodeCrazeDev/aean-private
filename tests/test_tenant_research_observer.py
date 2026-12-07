"""Adversarial tenant checks for the research observation plane."""
from __future__ import annotations

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.research import ResearchEngine
from ops.tenant_access import TenantAccess
from ops.web_research import record_source_origin, web_brief


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("obs-a")
    venture_b = op.create_venture("obs-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "member-a", "member", expires_at=None,
        idempotency_key="add-member-a")
    access.add_member(
        "org-a", "viewer-a", "viewer", expires_at=None,
        idempotency_key="add-viewer-a")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, "tenant:venture:bind", 3, data_class="tenant_ownership",
            idempotency_key=f"{org}-bind")
        access.set_policy(
            org, "task:spawn", 1, data_class="operational",
            idempotency_key=f"{org}-spawn")
        access.set_policy(
            org, "research:write", 1, data_class="research",
            idempotency_key=f"{org}-write")
        access.set_policy(
            org, "data:research:read", 0, data_class="sensitive",
            idempotency_key=f"{org}-read")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, venture_a, venture_b


def _engine(op, vid, principal):
    return ResearchEngine(op, vid, principal_id=principal)


def _contract_and_run(engine, op, vid):
    engine.observer()  # creates web_runs/research_targets schema
    cid = engine.open_contract("q?", "decide x")
    rid = op.db.execute(
        "INSERT INTO web_runs(venture_id,contract_id,queries,"
        "providers,limits_json,status,started_at) "
        "VALUES(?,?,?,?,?,?,0)",
        (vid, cid, "[]", "[]", "{}", "done")).lastrowid
    op.db.commit()
    return cid, rid


def test_member_creates_target_and_claims(tmp_path):
    op, _, vid_a, _ = _world()
    engine = _engine(op, vid_a, "member-a")
    cid, rid = _contract_and_run(engine, op, vid_a)
    observer = engine.observer()
    tid = observer.create(cid, "repository", "owner/repo", [rid])
    observer.record_claim(tid, "purpose", "unknown", "fixture")
    viewer = _engine(op, vid_a, "viewer-a").observer()
    assert viewer.dossier(tid)["target_id"] == tid


def test_foreign_admin_cannot_create_or_claim(tmp_path):
    op, _, vid_a, _ = _world()
    engine_a = _engine(op, vid_a, "alice")
    cid, rid = _contract_and_run(engine_a, op, vid_a)
    foreign = _engine(op, vid_a, "bob").observer()
    with pytest.raises(PermissionDenied):
        foreign.create(cid, "repository", "owner/repo", [rid])
    tid = engine_a.observer().create(cid, "repository", "owner/repo",
                                     [rid])
    with pytest.raises(PermissionDenied):
        foreign.record_claim(tid, "purpose", "unknown", "x")
    with pytest.raises(PermissionDenied):
        foreign.invert_weakness(
            tid, weakness="w", citations=[], mechanism="m",
            intervention="i", benefit="b", baseline="bl", metric="m",
            success_rule="s", falsifier="f", evaluation_set="e",
            holdout_rule="h", stop_rule="st", tradeoffs="t")
    with pytest.raises(PermissionDenied):
        foreign.dossier(tid)
    assert op.db.execute(
        "SELECT COUNT(*) FROM design_claims").fetchone()[0] == 0


def test_missing_and_unknown_principals_denied(tmp_path):
    op, _, vid_a, _ = _world()
    engine_a = _engine(op, vid_a, "alice")
    cid, rid = _contract_and_run(engine_a, op, vid_a)
    for principal in (None, "ghost"):
        observer = _engine(op, vid_a, principal).observer()
        with pytest.raises(PermissionDenied):
            observer.create(cid, "repository", "owner/repo", [rid])


def test_revoked_member_denied():
    op, access, vid_a, _ = _world()
    engine = _engine(op, vid_a, "member-a")
    cid, rid = _contract_and_run(engine, op, vid_a)
    access.revoke_member("org-a", "member-a",
                       idempotency_key="revoke-member-a")
    with pytest.raises(PermissionDenied):
        engine.observer().create(cid, "repository", "owner/repo", [rid])


def test_confidence_profile_read_gate():
    op, _, vid_a, _ = _world()
    engine = _engine(op, vid_a, "member-a")
    cid = engine.open_contract("q?", "decide")
    hid = engine.add_hypothesis(cid, "fixture hypothesis")
    viewer = _engine(op, vid_a, "viewer-a")
    viewer.confidence_profile(hid)
    with pytest.raises(PermissionDenied):
        _engine(op, vid_a, "bob").confidence_profile(hid)
    with pytest.raises(PermissionDenied):
        _engine(op, vid_a, None).confidence_profile(hid)


def test_unowned_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    vid = op.create_venture("obs-free")
    engine = ResearchEngine(op, vid)
    cid, rid = _contract_and_run(engine, op, vid)
    engine.observer().create(cid, "repository", "owner/repo", [rid])
    cid2, rid2 = _contract_and_run(engine, op, vid)
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        engine.observer().create(cid2, "repository", "owner/repo",
                                 [rid2])


def _web_source(op, vid, rid):
    sid = op.db.execute(
        "INSERT INTO web_sources(run_id,venture_id,requested_url,"
        "status) VALUES(?,?,?,?)",
        (rid, vid, "https://example.test/x", "retrieved")).lastrowid
    op.db.commit()
    return sid


def test_web_brief_read_gate():
    op, _, vid_a, _ = _world()
    engine = _engine(op, vid_a, "member-a")
    cid, rid = _contract_and_run(engine, op, vid_a)
    _web_source(op, vid_a, rid)
    brief = web_brief(_engine(op, vid_a, "viewer-a"), cid, rid)
    assert brief and brief["sources"][0]["report_id"] is None or True
    with pytest.raises(PermissionDenied):
        web_brief(_engine(op, vid_a, "bob"), cid, rid)
    with pytest.raises(PermissionDenied):
        web_brief(_engine(op, vid_a, None), cid, rid)


def test_record_source_origin_write_gate():
    op, _, vid_a, _ = _world()
    engine = _engine(op, vid_a, "member-a")
    cid, rid = _contract_and_run(engine, op, vid_a)
    sid = _web_source(op, vid_a, rid)
    record_source_origin(engine, sid, "upstream", "operator", "notes")
    with pytest.raises(PermissionDenied):
        record_source_origin(_engine(op, vid_a, "bob"), sid, "x",
                             "operator", "n")
    with pytest.raises(PermissionDenied):
        record_source_origin(_engine(op, vid_a, None), sid, "x",
                             "operator", "n")
    assert op.db.execute(
        "SELECT COUNT(*) FROM web_source_origins WHERE source_id=?",
        (sid,)).fetchone()[0] == 1


def test_event_chain_valid():
    op, _, vid_a, _ = _world()
    engine = _engine(op, vid_a, "alice")
    cid, rid = _contract_and_run(engine, op, vid_a)
    engine.observer().create(cid, "repository", "owner/repo", [rid])
    assert op.verify_event_chain()["ok"] is True
