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


def test_historical_belief_excludes_late_field_and_future_result(tmp_path):
    vdir, vid, ws, _ = make_venture(tmp_path, with_result=True)
    ws.add_evidence(
        claim="late measurement", source_id="fixture",
        observed_at=OLD, known_at=OLD, basis="observed",
        fields={"reply_rate": _field(0.8, TODAY)})
    date_before_result = (date.fromisoformat(TODAY) - timedelta(days=1)).isoformat()
    historical = spine.build_context(str(vdir), vid, today=date_before_result,
                                     private_dir=str(tmp_path / "private"))
    current = spine.build_context(str(vdir), vid, today=TODAY,
                                  private_dir=str(tmp_path / "private"))
    assert historical["beliefs"]["reply_rate"].persist == 0.4
    assert historical["beliefs"]["reply_rate"].n == 1
    assert not any(card["kind"].startswith("reopen_")
                   for card in spine.run(historical)["cards"])
    assert any(card["kind"] == "reopen_prediction_miss"
               for card in spine.run(current)["cards"])
    assert current["beliefs"]["reply_rate"].persist == 0.9
    assert current["beliefs"]["reply_rate"].n == 3


def test_historical_report_omits_live_approval_and_corpus_context(tmp_path):
    from ops.approvals import Approvals
    from ops.kernel import Operator

    vdir, vid, _, _ = make_venture(tmp_path)
    kernel_db = tmp_path / "kernel.sqlite"
    op = Operator(str(kernel_db))
    try:
        venture_id = op.create_venture(vid)
        Approvals(op).request(venture_id, "email_send", {"fixture": True}, "fixture")
    finally:
        op.db.close()

    options = dict(kernel_db=str(kernel_db), private_dir=str(tmp_path / "private"))
    cutoff = (date.today() - timedelta(days=1)).isoformat()
    historical = spine.run(spine.build_context(str(vdir), vid, today=cutoff, **options))
    live = spine.run(spine.build_context(str(vdir), vid, today=TODAY, **options))
    assert historical["arms"]["founder_tick"]["status"] == "abstained"
    assert historical["arms"]["corpus_gate"]["status"] == "abstained"
    assert historical["arms"]["model"]["status"] == "abstained"
    assert historical["corpus_gate"] is None
    assert not any(c["kind"] in ("operator_decision", "corpus_gate")
                   for c in historical["cards"])
    assert any(c["kind"] == "operator_decision" for c in live["cards"])


def test_objective_review_generates_and_challenges_existing_metric_signal(tmp_path):
    from ops import Operator
    from ops.executive import ExecutiveCore

    vdir, vid, _, pid = make_venture(tmp_path, with_result=True)
    op = Operator(":memory:")
    try:
        executive = ExecutiveCore(op, op.create_venture(vid))
        objective = executive.compile_goal("Review reply rate", metrics=["reply_rate"])
        ctx = spine.build_context(str(vdir), vid, today=TODAY,
                                  private_dir=str(tmp_path / "private"))
        baseline = spine.run(ctx)
        report = spine.run(ctx, executive=executive, objective_id=objective)
        review = report.pop("objective_review")
        assert report == baseline
        assert review["status"] == "evaluated"
        assert review["forecast"]["value"] == 0.9
        assert review["decision"]["verdict"] == "investigate"
        challenge = next(s for s in review["decision"]["stages"]
                         if s["stage"] == "candidate_challenge")
        assert challenge["candidate"]["payload"]["objective_id"] == objective
        assert challenge["candidate"]["payload"]["signal"] == "reopen_prediction_miss"
        assert review["action_authorized"] is False
        assert op.db.execute("SELECT COUNT(*) FROM tool_receipts").fetchone()[0] == 0
        assert spine.run(ctx, executive=executive, objective_id=objective)["objective_review"] == review

        foreign = ExecutiveCore(op, op.create_venture("other"))
        assert spine.run(ctx, executive=foreign, objective_id=objective)["objective_review"]["status"] == "abstained"
        missing = executive.compile_goal("Missing evidence", metrics=["unseen"])
        assert spine.run(ctx, executive=executive, objective_id=missing)["objective_review"]["status"] == "abstained"
    finally:
        op.db.close()


def test_cli_runs_bounded_objective_review_and_waits_without_alert(tmp_path, capsys):
    from contextlib import closing
    from ops import Operator
    from ops.executive import ExecutiveCore
    from scripts.decision_spine import main

    vdir, vid, ws, _ = make_venture(tmp_path)
    ws.add_evidence("current measurement", "fixture", TODAY, TODAY, "observed",
                    fields={"reply_rate": _field(0.4, TODAY)})
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    with closing(op.db):
        core = ExecutiveCore(op, op.create_venture(vid))
        objective = core.compile_goal("Review", metrics=["reply_rate"])
    assert main(["--db", str(db), "--venture", vid, "--ventures-dir", str(vdir),
                 "--private", str(tmp_path / "private"),
                 "--objective-id", str(objective)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["objective_review"]["decision"]["verdict"] == "wait"
    assert report["objective_review"]["action_authorized"] is False
    assert report["executes"] is False


def test_failed_scorer_discards_partial_cards_and_preserves_rules(tmp_path, monkeypatch):
    vdir, vid, _, _ = make_venture(tmp_path)
    ctx = spine.build_context(str(vdir), vid, today=TODAY,
                              private_dir=str(tmp_path / "nope"))
    ctx["corpus"]["gate"]["met"] = True
    fallback = spine.run(ctx)["cards"]

    def broken(_ctx):
        yield {"kind": "partial", "priority": 1, "title": "partial", "detail": "draft"}
        raise RuntimeError("synthetic private provider error")

    monkeypatch.setattr(spine, "_MODEL_SCORERS", {"broken": broken})
    report = spine.run(ctx)
    assert report["cards"] == fallback
    assert report["arms"]["model"]["status"] == "error"
    assert "synthetic private provider error" not in report["arms"]["model"]["detail"]
    assert report["authorizes"] is False
    assert report["external_actions"] == 0

    def healthy(_ctx):
        return [{"kind": "complete", "priority": 1, "title": "complete", "detail": "draft"}]

    monkeypatch.setitem(spine._MODEL_SCORERS, "healthy", healthy)
    report = spine.run(ctx)
    model_cards = [card for card in report["cards"] if card["basis"] == "model_output"]
    assert report["arms"]["model"]["status"] == "partial"
    assert [card["kind"] for card in model_cards] == ["complete"]


@pytest.mark.parametrize("invalid", [
    {"kind": ["unhashable"]},
    {"title": 12},
    {"priority": float("inf")},
    {"proposal_id": ["unhashable"]},
    {"metric": ["unhashable"]},
])
def test_invalid_scorer_card_preserves_fallback_and_other_scorers(tmp_path, monkeypatch, invalid):
    vdir, vid, _, _ = make_venture(tmp_path)
    ctx = spine.build_context(str(vdir), vid, today=TODAY,
                              private_dir=str(tmp_path / "nope"))
    ctx["corpus"]["gate"]["met"] = True
    fallback = spine.run(ctx)["cards"]
    valid = {"kind": "model_pick", "priority": 2, "title": "t", "detail": "d"}
    monkeypatch.setattr(spine, "_MODEL_SCORERS", {
        "invalid": lambda _ctx: [valid, valid | invalid],
        "healthy": lambda _ctx: [dict(valid, kind="healthy_pick")],
    })

    report = spine.run(ctx)
    assert report["arms"]["model"]["status"] == "partial"
    assert [c for c in report["cards"] if c["basis"] != "model_output"] == fallback
    assert [c["kind"] for c in report["cards"] if c["basis"] == "model_output"] == ["healthy_pick"]
    assert report["authorizes"] is False
    assert report["external_actions"] == 0
