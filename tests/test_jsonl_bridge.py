"""JSONL -> SQLite venture bridge: provenance, idempotency, tamper
rejection, and the draft-only import invariant."""
import json
from datetime import date

import pytest

from aean.memory import VentureWorkspace
from ops import Operator
from ops.jsonl_bridge import (IMPORT_AGENT, _expected_fields, _loc_prefix,
                              import_venture_workspace, reconcile)


def _workspace(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    ws = VentureWorkspace(str(tmp_path / "v.jsonl"), venture_id="v1",
                          business_type="svc")
    ev = ws.add_evidence("owners lose bookings on missed calls",
                         source_id="src-1", observed_at="2026-09-01",
                         known_at="2026-09-02", basis="reported_by_source")
    ws.add_evidence("operator counted 11/20 speed-citing reviews",
                    source_id="src-3", observed_at="2026-09-03",
                    known_at="2026-09-03", basis="observed")
    p = ws.draft_experiment("reviews cite responsiveness",
                            metric="fraction citing speed",
                            predicted_value=0.55, cost_cap=0.0,
                            stop_rule="after 20 reviews",
                            alternatives=["do nothing"],
                            evidence_ids=[ev["id"]],
                            what_would_change="rate below 0.3",
                            failure_modes=["biased sample"],
                            permissions_needed=["draft outreach only"])
    ws.review_experiment(p["id"], reviewer="op", approve=True)
    today = date.today().isoformat()
    ws.record_result(p["id"], metric_value=0.55, source_id="src-2",
                     observed_at=today, known_at=today)
    return ws


def test_import_preserves_provenance_and_links(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    rep = import_venture_workspace(op, ws.path)
    assert rep["hash_chain"] == "verified"
    assert rep["imported"]["evidence"] == 2
    rows = op.db.execute(
        "SELECT * FROM reports WHERE agent_id='jsonl-import'").fetchall()
    prov = {r["provenance"] for r in rows}
    assert "reported_by_source" in prov and "observed" in prov
    # every report cites exactly one artifact pointing back to the file
    for r in rows:
        aids = json.loads(r["evidence"])
        art = op.get_artifacts(aids)[0]
        assert art["locator"].endswith("#" + art["locator"].split("#")[-1])
        assert "#" in art["locator"]


def test_import_is_idempotent_and_draft_only(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    import_venture_workspace(op, ws.path)
    rep2 = import_venture_workspace(op, ws.path)
    assert rep2["skipped_existing"] == rep2["total_events"]
    assert reconcile(op, ws.path)["ok"]


def test_import_rejects_tampered_log(tmp_path):
    ws = _workspace(tmp_path)
    lines = open(ws.path).read().splitlines()
    ev = json.loads(lines[1]); ev["claim"] = "forged"
    lines[1] = json.dumps(ev)
    bad = tmp_path / "bad.jsonl"
    bad.write_text("\n".join(lines))
    with pytest.raises(ValueError, match="inconsistent"):
        import_venture_workspace(Operator(str(tmp_path / "o.db")),
                                 str(bad))


def test_reconcile_is_scoped_to_the_ledgers_venture(tmp_path):
    """Artifacts/reports under a DIFFERENT kernel venture must not satisfy
    this ledger, even if they use the same file locators."""
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    other_id = op.create_venture("other")
    expected = _expected_fields(ws.events, _loc_prefix(ws.path))
    for row in expected:
        aid = op.store_artifact(
            other_id, row["source_id"], locator=row["locator"],
            excerpt=row["excerpt"], observed_at=row["observed_at"],
            agent_id=IMPORT_AGENT)
        op.submit_report(
            other_id, IMPORT_AGENT, row["claim"], row["provenance"],
            confidence=row["confidence"], evidence=[aid],
            known_at=row["known_at"])
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["missing_artifacts"] == [row["id"] for row in expected]
    # a venture name cannot alias the signed ledger into "other"
    import_venture_workspace(op, ws.path)
    rep2 = reconcile(op, ws.path)
    assert rep2["ok"] and rep2["missing_artifacts"] == []
    # a verified report on ANOTHER venture doesn't fail v1's check
    op.db.execute(
        "UPDATE reports SET status='verified' WHERE venture_id=?",
        (other_id,))
    op.db.commit()
    assert reconcile(op, ws.path)["ok"] is True


def _rewrite_ledger(path, mutate, *, update_ids=True):
    """Apply a mutation while preserving a valid JSONL hash chain."""
    events = [json.loads(line) for line in open(path) if line.strip()]
    mutate(events)
    previous = None
    for event in events:
        event["previous_hash"] = previous
        payload = {k: v for k, v in event.items()
                   if k not in ("hash", "id")}
        if update_ids:
            event["id"] = VentureWorkspace._hash(payload)[:16]
        event["hash"] = VentureWorkspace._hash(
            {k: v for k, v in event.items() if k != "hash"})
        previous = event["hash"]
    with open(path, "w", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
    return events


def test_import_rejects_malformed_json_and_nonfinite_values(tmp_path):
    for name, text in (
            ("bad-json.jsonl", "{not json}\n"),
            ("non-object.jsonl", "[1,2]\n"),
            ("nonfinite.jsonl", '{"kind":"venture","x":NaN}\n')):
        path = tmp_path / name
        path.write_text(text)
        op = Operator(str(tmp_path / f"{name}.db"))
        with pytest.raises(ValueError):
            import_venture_workspace(op, str(path))
        rep = reconcile(op, str(path))
        assert rep["ok"] is False
        assert rep["errors"]


def test_import_rejects_missing_or_duplicate_genesis(tmp_path):
    path = tmp_path / "no-genesis.jsonl"
    path.write_text(json.dumps({"kind": "evidence"}) + "\n")
    with pytest.raises(ValueError, match="genesis"):
        import_venture_workspace(Operator(str(tmp_path / "a.db")),
                                 str(path))

    ws = _workspace(tmp_path)
    events = [json.loads(line) for line in open(ws.path)]
    duplicate = dict(events[0])
    duplicate["kind"] = "venture"
    events.append(duplicate)
    previous = None
    for event in events:
        event["previous_hash"] = previous
        event["hash"] = VentureWorkspace._hash(
            {k: v for k, v in event.items() if k != "hash"})
        previous = event["hash"]
    with open(ws.path, "w") as handle:
        for event in events:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
    with pytest.raises(ValueError, match="exactly one genesis"):
        import_venture_workspace(Operator(str(tmp_path / "b.db")), ws.path)


def test_import_rejects_inconsistent_ids_and_unknown_kind(tmp_path):
    ws = _workspace(tmp_path)
    _rewrite_ledger(ws.path, lambda events:
                  events[1].update(id=events[0]["id"]), update_ids=False)
    with pytest.raises(ValueError, match="inconsistent id"):
        import_venture_workspace(Operator(str(tmp_path / "dup.db")), ws.path)

    ws = _workspace(tmp_path / "unknown")
    _rewrite_ledger(ws.path, lambda events:
                  events[-1].update(kind="mystery"))
    with pytest.raises(ValueError, match="typed kind"):
        import_venture_workspace(Operator(str(tmp_path / "kind.db")),
                                 ws.path)


def test_workspace_and_bridge_share_semantic_rejections(tmp_path):
    ws = _workspace(tmp_path)
    _rewrite_ledger(ws.path, lambda events:
                  events[4].update(approved="yes"))
    with pytest.raises(ValueError):
        VentureWorkspace(str(ws.path), "v1")
    with pytest.raises(ValueError):
        import_venture_workspace(Operator(str(tmp_path / "review.db")),
                                 ws.path)

    ws = _workspace(tmp_path / "nested")
    def corrupt_nested(events):
        events[1]["fields"]["count"] = {
            "value": 10 ** 4000, "basis": "observed",
            "known_at": "2026-09-02", "source_id": "src-1"}
    _rewrite_ledger(ws.path, corrupt_nested)
    with pytest.raises(ValueError):
        VentureWorkspace(str(ws.path), "v1")
    with pytest.raises(ValueError):
        import_venture_workspace(Operator(str(tmp_path / "nested.db")),
                                 ws.path)

    ws = _workspace(tmp_path / "order")
    _rewrite_ledger(ws.path, lambda events:
                  events[-1].update(created_at="2000-01-01T00:00:00"))
    with pytest.raises(ValueError):
        VentureWorkspace(str(ws.path), "v1")
    with pytest.raises(ValueError):
        import_venture_workspace(Operator(str(tmp_path / "order.db")),
                                 ws.path)


def test_import_rejects_invalid_dates_and_confidence(tmp_path):
    ws = _workspace(tmp_path)
    _rewrite_ledger(ws.path, lambda events:
                  events[1].update(observed_at="2026-09-01T00:00:00"))
    with pytest.raises(ValueError, match="observed_at"):
        import_venture_workspace(Operator(str(tmp_path / "date.db")), ws.path)

    ws = _workspace(tmp_path / "confidence")
    _rewrite_ledger(ws.path, lambda events:
                  events[1].update(confidence=1.5))
    with pytest.raises(ValueError, match="confidence"):
        import_venture_workspace(Operator(str(tmp_path / "conf.db")),
                                 ws.path)


def test_import_rejects_broken_lifecycle_references(tmp_path):
    ws = _workspace(tmp_path)
    _rewrite_ledger(ws.path, lambda events:
                  events[-1].update(proposal_id="missing-proposal"))
    with pytest.raises(ValueError, match="missing proposal"):
        import_venture_workspace(Operator(str(tmp_path / "rel.db")), ws.path)

    ws = _workspace(tmp_path / "evref")
    _rewrite_ledger(ws.path, lambda events:
                  events[3].update(evidence_ids=["missing-evidence"]))
    with pytest.raises(ValueError, match="missing evidence"):
        import_venture_workspace(Operator(str(tmp_path / "ev.db")), ws.path)


def test_import_checks_stale_premise_flag(tmp_path):
    ws = VentureWorkspace(str(tmp_path / "v.jsonl"), venture_id="v1",
                          business_type="svc")
    ev = ws.add_evidence("premise", source_id="src-1",
                         observed_at="2026-09-01",
                         known_at="2026-09-02", basis="observed")
    proposal = ws.draft_experiment(
        "premise holds", metric="rate", predicted_value=0.5,
        cost_cap=0.0, stop_rule="stop", alternatives=["wait"],
        evidence_ids=[ev["id"]], what_would_change="rate < 0.2",
        failure_modes=["bias"], permissions_needed=["none"])
    ws.correct_evidence(ev["id"], reason="bad premise",
                        corrected_by="op")
    ws.review_experiment(proposal["id"], reviewer="op", approve=True,
                         acknowledge_stale=True)
    _rewrite_ledger(ws.path, lambda events:
                  events[-1].update(stale_premise=False))
    with pytest.raises(ValueError, match="stale_premise"):
        import_venture_workspace(Operator(str(tmp_path / "ops.db")),
                                 ws.path)


def test_import_repairs_artifact_without_linked_report(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    vid = op.create_venture("v1")
    expected = _expected_fields(ws.events, _loc_prefix(ws.path))
    row = expected[0]
    aid = op.store_artifact(
        vid, row["source_id"], locator=row["locator"],
        excerpt=row["excerpt"], observed_at=row["observed_at"],
        agent_id=IMPORT_AGENT)
    rep = import_venture_workspace(op, ws.path)
    assert rep["reused_artifacts"] >= 1
    linked = op.db.execute(
        "SELECT status,evidence FROM reports WHERE venture_id=?",
        (vid,)).fetchall()
    assert len(linked) == rep["total_events"]
    assert any(json.loads(item["evidence"]) == [aid]
               and item["status"] == "draft" for item in linked)
    assert reconcile(op, ws.path)["ok"] is True


def test_import_rejects_unexpected_and_mismatched_kernel_rows(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    import_venture_workspace(op, ws.path)
    vid = op.db.execute(
        "SELECT id FROM ventures WHERE name='v1'").fetchone()["id"]
    foreign_aid = op.store_artifact(
        vid, "foreign", locator=_loc_prefix(ws.path) + "unexpected",
        excerpt="not in ledger", agent_id=IMPORT_AGENT)
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["unexpected_artifacts"] == [foreign_aid]
    with pytest.raises(ValueError, match="unexpected artifacts"):
        import_venture_workspace(op, ws.path)


def test_import_rejects_malformed_or_nondraft_importer_report(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    import_venture_workspace(op, ws.path)
    rid = op.db.execute(
        "SELECT id FROM reports WHERE agent_id=? LIMIT 1",
        (IMPORT_AGENT,)).fetchone()["id"]
    op.db.execute("UPDATE reports SET status='verified' WHERE id=?",
                  (rid,))
    op.db.commit()
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["auto_verified_reports"] == 1
    assert rep["mismatched_reports"]
    with pytest.raises(ValueError, match="not drafts"):
        import_venture_workspace(op, ws.path)

    ws = _workspace(tmp_path / "malformed")
    op = Operator(str(tmp_path / "malformed.db"))
    import_venture_workspace(op, ws.path)
    rid = op.db.execute(
        "SELECT id FROM reports WHERE agent_id=? LIMIT 1",
        (IMPORT_AGENT,)).fetchone()["id"]
    op.db.execute("UPDATE reports SET evidence='oops' WHERE id=?",
                  (rid,))
    op.db.commit()
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["malformed_reports"] == [rid]
    with pytest.raises(ValueError, match="malformed imported reports"):
        import_venture_workspace(op, ws.path)


def test_import_rejects_malformed_artifact_and_report_hash(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    import_venture_workspace(op, ws.path)
    aid = op.db.execute("SELECT id FROM artifacts LIMIT 1").fetchone()["id"]
    op.db.execute("UPDATE artifacts SET content_hash='tampered' WHERE id=?",
                  (aid,))
    op.db.commit()
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["malformed_artifacts"] == [aid]
    with pytest.raises(ValueError, match="malformed imported artifacts"):
        import_venture_workspace(op, ws.path)

    ws = _workspace(tmp_path / "report-hash")
    op = Operator(str(tmp_path / "report-hash.db"))
    import_venture_workspace(op, ws.path)
    rid = op.db.execute("SELECT id FROM reports LIMIT 1").fetchone()["id"]
    op.db.execute("UPDATE reports SET content_hash='tampered' WHERE id=?",
                  (rid,))
    op.db.commit()
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["malformed_reports"] == [rid]


def test_report_linked_outside_ledger_fails_reconcile(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    import_venture_workspace(op, ws.path)
    vid = op.db.execute(
        "SELECT id FROM ventures WHERE name='v1'").fetchone()["id"]
    aid = op.store_artifact(
        vid, "other-ledger", locator="other.jsonl#abc",
        excerpt="outside", agent_id=IMPORT_AGENT)
    rid = op.submit_report(
        vid, IMPORT_AGENT, "outside claim", "missing", evidence=[aid])
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["unlinked_import_reports"] == 1
    assert rep["malformed_reports"] == []
    with pytest.raises(ValueError, match="foreign artifacts"):
        import_venture_workspace(op, ws.path)


def test_import_pair_rolls_back_on_report_insert_failure(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))

    def fail_report(*args, **kwargs):
        raise RuntimeError("report insert failed")

    op._insert_report = fail_report
    with pytest.raises(RuntimeError):
        import_venture_workspace(op, ws.path)
    assert op.db.execute("SELECT COUNT(*) c FROM artifacts").fetchone()["c"] == 0
    assert op.db.execute("SELECT COUNT(*) c FROM reports").fetchone()["c"] == 0


def test_reconcile_bounds_kernel_read_failures(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["venture"] == "v1"
    assert rep["venture_id"] is None
    assert rep["missing_artifacts"]

    op.db.close()
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert "kernel store unreadable" in rep["errors"][0]


def test_reconcile_detects_kernel_chain_tamper(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    import_venture_workspace(op, ws.path)
    op.db.execute("UPDATE events SET data='{\"tampered\":true}' WHERE id=1")
    op.db.commit()
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["event_chain"]["ok"] is False
    assert "kernel event chain invalid" in rep["errors"]


def test_ambiguous_kernel_venture_fails_closed(tmp_path):
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    op.create_venture("v1")
    op.create_venture("v1")
    with pytest.raises(ValueError, match="ambiguous"):
        import_venture_workspace(op, ws.path)
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["errors"]
