"""decision-spine-v1 tests: one shared context, labeled arms, merged
provenance, gated model slot, read-only guarantees."""
import json
import os
from datetime import date, timedelta

import pytest

from aean.memory import VentureWorkspace
from ops import decision_spine as spine

TODAY = date.today().isoformat()
OLD = (date.today() - timedelta(days=45)).isoformat()


def _field(value, day):
    return {"value": value, "basis": "observed",
            "known_at": day, "source_id": "src1"}


def make_venture(tmp_path, vid="spine-v", with_result=False):
    """Venture + observed evidence + drafted/approved/closed proposal."""
    vdir = tmp_path / "ventures"
    vdir.mkdir(exist_ok=True)
    ws = VentureWorkspace(str(vdir / f"{vid}.jsonl"), vid, "testbiz")
    ws.add_evidence(
        claim="baseline rate", source_id="src1",
        observed_at=OLD, known_at=OLD, basis="observed",
        fields={"reply_rate": _field(0.4, OLD),
                "signups": _field(0.2, OLD)})
    prop = ws.draft_experiment(
        hypothesis="h", metric="reply_rate", predicted_value=0.5,
        cost_cap=0.0, stop_rule="stop", alternatives=["a"],
        evidence_ids=[ws.events[-1]["id"]],
        what_would_change="reply_rate below 0.3",
        failure_modes=["f"], permissions_needed=["manual"])
    pid = prop["id"]
    ws.review_experiment(pid, "operator", approve=True)
    if with_result:
        ws.record_result(pid, 0.9, "src1", TODAY, TODAY)
    return vdir, vid, ws, pid



def _chained(evs):
    """Hash-chain raw fixture events for the strict ledger reader
    (megaplan strict-reader semantics adopted in the integration merge).
    Literal fixture ids are remapped: any proposal_id reference matching
    an original literal id is rewritten to the recomputed chained id.
    Returns (events, id_map)."""
    from ops.ledger_read import _sha

    def seal(e, prev):
        e = {k: v for k, v in e.items() if k not in ("hash", "id")}
        e["previous_hash"] = prev
        body_id = dict(e)
        eid = _sha(body_id)[:16]
        body = dict(e)
        body["id"] = eid
        h = _sha(body)
        out = dict(e)
        out["id"] = eid
        out["hash"] = h
        return out, h

    # pass 1: chain with original ids remembered
    orig_ids = [e.get("id") for e in evs]
    chained, prev = [], None
    for e in evs:
        sealed, h = seal(e, prev)
        chained.append(sealed)
        prev = h
    id_map = {o: c["id"] for o, c in zip(orig_ids, chained) if o}
    # pass 2: rewrite references and reseal in order
    final, prev = [], None
    for e in evs:
        e = dict(e)
        pid = e.get("proposal_id")
        if pid in id_map:
            e["proposal_id"] = id_map[pid]
        if e.get("id") in id_map:
            pass  # id is recomputed by seal anyway
        sealed, h = seal(e, prev)
        final.append(sealed)
        prev = h
    # rebuild id_map against final chained ids (proposal events keep order)
    final_map = {}
    for o, f in zip(orig_ids, final):
        if o:
            final_map[o] = f["id"]
    return final, final_map


def _write_ledger(path, evs):
    import json as _json
    chained, id_map = _chained(evs)
    path.write_text("\n".join(_json.dumps(e) for e in chained),
                    encoding="utf-8")
    return id_map


def test_build_context_populates_beliefs_and_ledger(tmp_path):
    vdir, vid, ws, pid = make_venture(tmp_path)
    before = open(ws.path, "rb").read()
    ctx = spine.build_context(str(vdir), vid, today=TODAY,
                              private_dir=str(tmp_path / "nope"))
    assert ctx["ledger"].ok
    assert ctx["ws"] is not None
    assert "reply_rate" in ctx["beliefs"]
    b = ctx["beliefs"]["reply_rate"]
    assert b.stale and b.stale_days and b.stale_days > 30
    assert ctx["corpus"]["gate"]["met"] is False
    assert open(ws.path, "rb").read() == before  # read-only


def test_arms_emit_labeled_cards_and_merge(tmp_path):
    vdir, vid, ws, pid = make_venture(tmp_path, with_result=True)
    ctx = spine.build_context(str(vdir), vid, today=TODAY,
                              private_dir=str(tmp_path / "nope"))
    out = spine.run(ctx)
    kinds = {c["kind"] for c in out["cards"]}
    # drafted proposal closed with |0.9-0.5|=0.4 >= miss_tol -> reopen
    assert any(k.startswith("reopen_") for k in kinds)
    # 45-day-old evidence -> stale belief alert
    assert "belief_stale" in kinds
    # corpus progress card always present
    assert "corpus_gate" in kinds
    for c in out["cards"]:
        assert c["sources"] and c["basis"]
        assert set(c["arm_payloads"]) == set(c["sources"])
    assert out["mutates"] is False and out["files_proposals"] is False
    assert out["arms"]["founder_tick"]["status"] == "ok"
    assert out["arms"]["model"]["status"] == "abstained"
    assert "no venture-native scorer" in out["arms"]["model"]["detail"]


def test_scenario_attached_to_metric_cards(tmp_path):
    vdir, vid, ws, pid = make_venture(tmp_path)
    ctx = spine.build_context(str(vdir), vid, today=TODAY,
                              private_dir=str(tmp_path / "nope"))
    out = spine.run(ctx)
    stale = next(c for c in out["cards"] if c["kind"] == "belief_stale")
    assert stale["scenario"]["metric"] == "reply_rate"
    assert stale["scenario"]["persist"] == 0.4
    assert stale["scenario"]["basis"] == "statistical_estimate"


def test_model_arm_gated_until_corpus_meets(tmp_path, monkeypatch):
    vdir, vid, ws, pid = make_venture(tmp_path)
    called = []

    def scorer(ctx):
        called.append(1)
        return [{"kind": "model_pick", "priority": 2,
                 "title": "t", "detail": "d"}]

    spine.register_model_scorer("dummy", scorer)
    try:
        ctx = spine.build_context(str(vdir), vid, today=TODAY,
                                  private_dir=str(tmp_path / "nope"))
        out = spine.run(ctx)
        assert out["arms"]["model"]["status"] == "abstained"
        assert called == []  # gate unmet -> scorer never invoked

        # forge a met gate -> scorer speaks, outputs relabeled
        ctx["corpus"]["gate"]["met"] = True
        ctx["corpus"]["decisions_with_outcomes"] = 500
        ctx["corpus"]["ventures"] = 20
        ctx["corpus"]["forward_window_outcomes"] = 500
        out2 = spine.run(ctx)
        assert out2["arms"]["model"]["status"] == "ok"
        mc = [c for c in out2["cards"] if c["kind"] == "model_pick"]
        assert len(mc) == 1
        assert mc[0]["basis"] == "model_output"
        assert mc[0]["sources"] == ["model:dummy"]
    finally:
        spine.unregister_model_scorer("dummy")


def test_merge_unions_sources_on_same_card(tmp_path):
    a = spine._norm("arm_a", {"kind": "k", "priority": 2,
                              "title": "t", "detail": "d",
                              "proposal_id": "p1"})
    b = spine._norm("arm_b", {"kind": "k", "priority": 1,
                              "title": "t2", "detail": "d2",
                              "proposal_id": "p1"})
    merged = spine.merge_cards([a, b])
    assert len(merged) == 1
    assert merged[0]["sources"] == ["arm_a", "arm_b"]
    assert merged[0]["priority"] == 1


def test_norm_rejects_malformed_and_bad_priority(tmp_path):
    assert spine._norm("x", {"kind": "k"}) is None
    assert spine._norm("x", "nope") is None
    c = spine._norm("x", {"kind": "k", "priority": "high",
                          "title": "t", "detail": "d"})
    assert c["priority"] == 3


def test_decision_rows_pairs_proposals_with_results(tmp_path):
    vdir, vid, ws, pid = make_venture(tmp_path, with_result=True)
    ws2 = VentureWorkspace(str(vdir / "other.jsonl"), "other", "b")
    ws2.add_evidence(claim="c", source_id="s",
                     observed_at=TODAY, known_at=TODAY,
                     basis="observed",
                     fields={"x": _field(1.0, TODAY)})
    p2 = ws2.draft_experiment(
        hypothesis="h", metric="x", predicted_value=0.5,
        cost_cap=0.0, stop_rule="s", alternatives=["a"],
        evidence_ids=[ws2.events[-1]["id"]],
        what_would_change="x below 0.3", failure_modes=["f"],
        permissions_needed=["m"])
    out = spine.decision_rows(str(vdir))
    assert out["mutates"] is False
    rows = {r["proposal_id"]: r for r in out["rows"]}
    assert rows[pid]["has_result"] is True
    assert rows[pid]["realized"] == 0.9
    assert rows[pid]["prediction_error"] == pytest.approx(0.4)
    assert rows[p2["id"]]["has_result"] is False
    assert rows[pid]["result_basis"] == "reported_by_source"


def test_decision_rows_survives_missing_prediction_fields(tmp_path):
    """A result on a proposal that carries no predicted_value (or a
    result carrying no metric_value) used to KeyError the whole
    export — rows now report prediction_error=None instead."""
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    with open(vdir / "bare.jsonl", "w", encoding="utf-8") as f:
        for e in ({"kind": "venture", "created_at": TODAY},
                  {"kind": "proposal", "id": "p-nopred",
                   "metric": "x", "created_at": TODAY},
                  {"kind": "result", "proposal_id": "p-nopred",
                   "created_at": TODAY}):
            f.write(json.dumps(e) + "\n")
    out = spine.decision_rows(str(vdir))
    row = next(r for r in out["rows"]
               if r["proposal_id"] == "p-nopred")
    assert row["has_result"] is True
    assert row["realized"] is None
    assert row["prediction_error"] is None


def test_provenance_flows_to_decision_rows(tmp_path):
    vdir, vid, ws, pid = make_venture(tmp_path)
    p2 = ws.draft_experiment(
        hypothesis="h2", metric="signups", predicted_value=0.3,
        cost_cap=0.0, stop_rule="s", alternatives=["a"],
        evidence_ids=[ws.events[1]["id"]],
        what_would_change="signups below 0.1", failure_modes=["f"],
        permissions_needed=["m"],
        provenance={"sources": ["founder_tick", "belief_alerts"],
                    "card": "belief_stale"})
    assert p2["provenance"]["sources"] == \
        ["founder_tick", "belief_alerts"]
    out = spine.decision_rows(str(vdir))
    row = next(r for r in out["rows"] if r["proposal_id"] == p2["id"])
    assert row["provenance"]["card"] == "belief_stale"
    row1 = next(r for r in out["rows"] if r["proposal_id"] == pid)
    assert row1["provenance"] is None  # operator-drafted: key absent
    with pytest.raises(ValueError):
        ws.draft_experiment(
            hypothesis="h", metric="m", predicted_value=0.5,
            cost_cap=0.0, stop_rule="s", alternatives=["a"],
            evidence_ids=[ws.events[1]["id"]],
            what_would_change="x", failure_modes=["f"],
            permissions_needed=["m"], provenance="not-a-dict")


def test_missing_ledger_is_safe(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    ctx = spine.build_context(str(vdir), "ghost", today=TODAY,
                              private_dir=str(tmp_path / "nope"))
    out = spine.run(ctx)
    assert out["venture"] == "ghost"
    assert out["cards"]  # corpus_gate still reports
    assert all(s["status"] in ("ok", "abstained", "error")
               for s in out["arms"].values())


def test_validation_sprint_flows_through_shared_founder_context(tmp_path):
    vdir, vid, ws, pid = make_venture(tmp_path)
    ws.add_evidence(
        claim="send", source_id="receipt:1", observed_at=TODAY,
        known_at=TODAY, basis="observed",
        fields={"send_completed": _field("sent", TODAY),
                "to_alias": _field("c01", TODAY)})
    ws.add_evidence(
        claim="reply", source_id="mail:1", observed_at=TODAY,
        known_at=TODAY, basis="reported_by_source",
        fields={"reply_class": _field("human", TODAY),
                "to_alias": _field("c01", TODAY)})
    (vdir / f"{vid}-metrics.json").write_text(json.dumps([{
        "id": "reply_rate", "proposal_id": pid,
        "numerator": {"field": "reply_class", "value": "human"},
        "denominator": {"field": "send_completed", "value": "sent"},
        "support_above": 0.3, "weaken_below": 0.05, "min_n": 10,
        "stop_after": "2099-01-01"}]), encoding="utf-8")
    ctx = spine.build_context(str(vdir), vid, today=TODAY,
                              private_dir=str(tmp_path / "nope"))
    sprint = ctx["validation_sprint"]
    assert sprint["counts"]["contacted_aliases"] == 1
    assert sprint["counts"]["uncoded_replies"] == 1
    assert ctx["founder_ctx"]["validation_sprint"] is sprint
    out = spine.run(ctx)
    assert any(c["kind"] == "validation_uncoded" for c in out["cards"])


def test_decision_rows_carry_temporal_validity(tmp_path):
    """decision_rows is the raw material for any future learned arm.
    A same-day measurement verification is NOT a forward prediction —
    if rows do not carry their temporal class, training on them
    teaches the model that measuring present reality is forecasting.
    Disclosure, not exclusion: the eligibility decision stays
    downstream, but it must be enforceable."""
    import json
    from ops.decision_spine import decision_rows
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    evs = [
        {"kind": "venture", "id": "g", "venture_id": "v1",
         "business_type": "svc", "created_at": "2026-11-01T00:00:00+00:00"},
        {"kind": "proposal", "id": "p-fwd", "metric": "m",
         "predicted_value": 0.5, "cost_cap": 0.0, "stop_rule": "s",
         "created_at": "2026-11-01T10:00:00+00:00"},
        {"kind": "review", "proposal_id": "p-fwd", "approved": True,
         "reviewer": "op"},
        {"kind": "result", "proposal_id": "p-fwd", "metric_value": 0.4,
         "observed_at": "2026-11-20", "created_at": "2026-11-20T10:00:00+00:00"},
        {"kind": "proposal", "id": "p-same", "metric": "m2",
         "predicted_value": 0.5, "cost_cap": 0.0, "stop_rule": "s",
         "created_at": "2026-11-21T10:00:00+00:00"},
        {"kind": "review", "proposal_id": "p-same", "approved": True,
         "reviewer": "op"},
        {"kind": "result", "proposal_id": "p-same", "metric_value": 0.5,
         "observed_at": "2026-11-21", "created_at": "2026-11-21T11:00:00+00:00"},
    ]
    # strict-reader contract: decision_rows only sees verified chained
    # events; literal fixture ids are remapped through id_map
    id_map = _write_ledger(vdir / "v1.jsonl", evs)
    out = decision_rows(str(vdir))
    rows = {r["proposal_id"]: r for r in out["rows"]}
    assert rows[id_map["p-fwd"]]["temporal_class"] == "forward_window"
    assert rows[id_map["p-fwd"]]["separation_hours"] >= 24
    assert rows[id_map["p-same"]]["temporal_class"] == "same_day_verification"
    # rows without results carry no class — nothing to classify


def test_model_arm_abstains_without_forward_valid_outcomes(tmp_path):
    """The corpus gate counts decisions-with-outcomes — but only
    forward-window rows are temporally valid training signal. A gate
    met entirely on same-day verifications must not activate learned
    arms: the declared gate counts activity, this guard counts
    validity."""
    vdir, vid, ws, pid = make_venture(tmp_path)
    called = []

    def scorer(ctx):
        called.append(1)
        return [{"kind": "model_pick", "priority": 2,
                 "title": "t", "detail": "d"}]

    spine.register_model_scorer("dummy2", scorer)
    try:
        ctx = spine.build_context(str(vdir), vid, today=TODAY,
                                  private_dir=str(tmp_path / "nope"))
        # forge a met gate with zero forward-valid outcomes
        ctx["corpus"]["gate"]["met"] = True
        ctx["corpus"]["decisions_with_outcomes"] = 500
        ctx["corpus"]["ventures"] = 20
        ctx["corpus"]["forward_window_outcomes"] = 0
        ctx["corpus"]["same_day_verification_outcomes"] = 500
        out = spine.run(ctx)
        assert out["arms"]["model"]["status"] == "abstained"
        assert called == []
        assert "forward" in out["arms"]["model"]["detail"].lower()

        # forward-valid rows at the threshold -> scorer speaks
        ctx["corpus"]["forward_window_outcomes"] = 500
        out2 = spine.run(ctx)
        assert out2["arms"]["model"]["status"] == "ok"
    finally:
        spine.unregister_model_scorer("dummy2")
