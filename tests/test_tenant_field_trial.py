"""Adversarial tenant checks for the FieldTrial manual-trial plane.

FieldTrial enforces a dedicated single-venture database via ``_isolate``;
the adversarial boundary is therefore principal level — foreign-org,
missing, revoked and unknown principals against the one bound venture.
"""
from __future__ import annotations

import time

import pytest

from ops.customer import run_interview
from ops.field_trial import FieldTrial, REQUIRED_SCOPES
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("permission:grant", 3),
    ("field_trial:create", 1),
    ("field_trial:consent", 1),
    ("field_trial:configure", 1),
    ("field_trial:record", 1),
    ("field_trial:decide", 1),
    ("field_trial:review", 1),
    ("task:spawn", 1),
    ("manual_trial:1", 1),
    ("data:field_trial:read", 0),
    ("data:venture:read", 0),
)

SCOPES = sorted(REQUIRED_SCOPES | {"delayed_followup"})


def _interview(op, venture="ft"):
    answers = dict(who="Fictional test-only shop",
                   frequency="10 calls per week", cost="KES 1200",
                   current="Voicemail",
                   inadequacy="Bookings lost before owner callbacks",
                   wtp="KES 100 per month",
                   objection="Use existing phone only")
    return run_interview(
        lambda k, q: 'yes' if k.endswith('_confirm') or k == 'review'
        else answers.get(k, 'skip'),
        op=op, venture=venture, session_id="s", contact_consent=True,
        review=True)


def _world(tmp_path):
    op = Operator(str(tmp_path / "ft.db"))
    _interview(op)  # creates the sole venture + confirmed eligible session
    vid = op.db.execute(
        "SELECT id FROM ventures WHERE name='ft'").fetchone()[0]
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
    access.add_member(
        "org-b", "member-b", "member", expires_at=None,
        idempotency_key="add-member-b")
    for org in ("org-a", "org-b"):
        for action, level in ACTIONS:
            access.set_policy(
                org, action, level, data_class="operational",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", vid, idempotency_key="bind-a",
                        by="alice")
    return op, access, vid


def _ft(op, vid, principal="member-a"):
    return FieldTrial(op, vid, principal_id=principal)


def _consented(trial):
    tid = trial.create(basis="synthetic")
    trial.consent(tid, session_id="s",
                  owner_alias="Fictional fixture owner",
                  source="fictional consent fixture",
                  agreed_at=time.time(), scopes=SCOPES)
    trial.constraints(tid, available_minutes=60, delivery_capacity=10,
                      qualified_leads=True, contact_allowed=True,
                      source="fictional owner constraints",
                      observed_at=time.time())
    return tid


def _frozen(trial):
    tid = _consented(trial)
    trial.record(tid, phase="baseline",
                 observed_at=time.time() - 86400,
                 source="fictional baseline log", missed_calls=10,
                 callbacks=5, bookings=2, effort_minutes=10,
                 new_spending=0, currency="KES")
    trial.freeze(tid)
    return tid


def _human(_evidence):
    return dict(independent=True, action="manual_callbacks",
                rationale="Fictional fixture recommendation",
                mechanism="Earlier callbacks may help",
                falsifier="No improvement or excessive owner effort",
                forecasts=dict(manual_callbacks=.4,
                               keep_current_process=.2))


def test_member_full_trial_flow(tmp_path):
    op, _, vid = _world(tmp_path)
    trial = _ft(op, vid)
    tid = _frozen(trial)
    trial.sampling(tid, target_population="local shops",
                   frame="local shops inbound callers",
                   recruitment="inbound", self_selected=True)
    trial.recommend(tid, arm="human", collect=_human)
    trial.recommend(tid, arm="aean")
    op.grant(vid, "manual_trial:1", 1, "alice")
    trial.start(tid, chosen_action="manual_callbacks")
    trial.record(tid, phase="experiment",
                 observed_at=time.time(),
                 source="fictional experiment log", missed_calls=10,
                 callbacks=8, bookings=4, effort_minutes=12,
                 new_spending=0, currency="KES")
    assert isinstance(trial.evidence(tid), dict)
    assert isinstance(trial.report(tid), dict)
    trial.followup(
        tid, observed_at=time.time(),
        source="fictional followup log", completed_bookings=3,
        cancellations=0, complaints=0, refunds_minor=0,
        owner_minutes=20, currency="KES", window_complete=False)
    trial.stop(tid)
    trial.review(tid, reviewer="member-a",
                 collect=lambda item: dict(
                     correct="yes",
                     appropriate_abstention="not_applicable",
                     unsupported_claims=0))
    trial.close(tid)


def test_viewer_read_only(tmp_path):
    op, access, vid = _world(tmp_path)
    tid = _consented(_ft(op, vid))
    viewer = _ft(op, vid, principal="viewer-a")
    assert isinstance(viewer.evidence.__self__ and viewer.report(tid),
                      dict)
    with pytest.raises(PermissionDenied):
        viewer.create(basis="synthetic")
    with pytest.raises(PermissionDenied):
        viewer.record(tid, phase="baseline",
                      observed_at=time.time() - 3600,
                      source="s", missed_calls=1, callbacks=1,
                      bookings=0, effort_minutes=1, currency="KES")


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_denied_principals(tmp_path, principal):
    op, _, vid = _world(tmp_path)
    trial = _ft(op, vid, principal=principal)
    with pytest.raises(PermissionDenied):
        trial.create(basis="synthetic")


def test_denied_every_surface(tmp_path):
    """A foreign member is denied on every public surface; the trial row
    is seeded by an authorized member first."""
    op, _, vid = _world(tmp_path)
    tid = _consented(_ft(op, vid))
    foreign = _ft(op, vid, principal="member-b")
    with pytest.raises(PermissionDenied):
        foreign.create(basis="synthetic")
    with pytest.raises(PermissionDenied):
        foreign.consent(tid, session_id="s", owner_alias="o",
                        source="s", agreed_at=time.time(),
                        scopes=SCOPES)
    with pytest.raises(PermissionDenied):
        foreign.constraints(tid, available_minutes=60)
    with pytest.raises(PermissionDenied):
        foreign.sampling(tid, target_population="x", frame="f",
                         recruitment="r", self_selected=True)
    with pytest.raises(PermissionDenied):
        foreign.record(tid, phase="baseline",
                       observed_at=time.time() - 3600, source="s",
                       missed_calls=1, callbacks=1, bookings=0,
                       effort_minutes=1, currency="KES")
    with pytest.raises(PermissionDenied):
        foreign.followup(tid, observed_at=time.time(), source="s",
                         completed_bookings=0, cancellations=0,
                         complaints=0, refunds_minor=0,
                         owner_minutes=0, currency="KES",
                         window_complete=False)
    with pytest.raises(PermissionDenied):
        foreign.freeze(tid)
    with pytest.raises(PermissionDenied):
        foreign.recommend(tid, arm="aean")
    with pytest.raises(PermissionDenied):
        foreign.start(tid, chosen_action="manual_callbacks")
    with pytest.raises(PermissionDenied):
        foreign.stop(tid)
    with pytest.raises(PermissionDenied):
        foreign.review(tid, reviewer="member-b",
                       collect=lambda i: dict(correct="yes",
                                              appropriate_abstention="no",
                                              unsupported_claims=0))
    with pytest.raises(PermissionDenied):
        foreign.close(tid)
    with pytest.raises(PermissionDenied):
        foreign.evidence(tid)
    with pytest.raises(PermissionDenied):
        foreign.report(tid)


def test_review_attributed_to_reviewer_field(tmp_path):
    """review is authorized against the declared reviewer, not the
    constructing principal — a member cannot launder a review through
    a foreign reviewer name."""
    op, _, vid = _world(tmp_path)
    trial = _ft(op, vid)
    tid = _frozen(trial)
    trial.recommend(tid, arm="human", collect=_human)
    trial.recommend(tid, arm="aean")
    with pytest.raises(PermissionDenied):
        trial.review(tid, reviewer="member-b",
                     collect=lambda i: dict(correct="yes",
                                            appropriate_abstention="no",
                                            unsupported_claims=0))
    # reviewer-a is not a registered principal either
    with pytest.raises(PermissionDenied):
        trial.review(tid, reviewer="nobody",
                     collect=lambda i: dict(correct="yes",
                                            appropriate_abstention="no",
                                            unsupported_claims=0))


def test_revoked_member_denied(tmp_path):
    op, access, vid = _world(tmp_path)
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    trial = _ft(op, vid)
    with pytest.raises(PermissionDenied):
        trial.create(basis="synthetic")


def test_missing_principal_denied_after_seed(tmp_path):
    op, _, vid = _world(tmp_path)
    tid = _consented(_ft(op, vid))
    anon = _ft(op, vid, principal=None)
    for call in (lambda: anon.freeze(tid), lambda: anon.stop(tid),
                 lambda: anon.report(tid), lambda: anon.evidence(tid)):
        with pytest.raises(PermissionDenied):
            call()


def test_unowned_venture_optional_and_strict(tmp_path):
    op = Operator(str(tmp_path / "u.db"))
    _interview(op, venture="uu")
    vid = op.db.execute(
        "SELECT id FROM ventures WHERE name='uu'").fetchone()[0]
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    trial = FieldTrial(op, vid)  # no principal, unowned: local path
    tid = trial.create(basis="synthetic")
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        FieldTrial(op, vid).create(basis="synthetic")


def test_event_chain_valid_after_denials(tmp_path):
    op, _, vid = _world(tmp_path)
    foreign = _ft(op, vid, principal="member-b")
    with pytest.raises(PermissionDenied):
        foreign.create(basis="synthetic")
    tid = _consented(_ft(op, vid))
    assert isinstance(tid, int)
    assert op.verify_event_chain()["ok"] is True
