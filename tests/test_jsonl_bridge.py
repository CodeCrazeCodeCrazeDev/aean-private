"""JSONL -> SQLite venture bridge: provenance, idempotency, tamper
rejection, and the draft-only import invariant."""
import json
from datetime import date

import pytest

from aean.memory import VentureWorkspace
from ops import Operator
from ops.jsonl_bridge import import_venture_workspace, reconcile


def _workspace(tmp_path):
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
    """Cross-venture contamination class (same as sync_send_evidence):
    artifacts imported under a DIFFERENT kernel venture must not
    satisfy this venture's reconcile."""
    ws = _workspace(tmp_path)
    op = Operator(str(tmp_path / "ops.db"))
    # the file's evidence lands under kernel venture "other"
    import_venture_workspace(op, ws.path, venture_name="other")
    rep = reconcile(op, ws.path)
    assert rep["ok"] is False
    assert rep["missing_artifacts"]  # v1's own artifacts were never written
    # and once v1 itself imports, the same check passes
    import_venture_workspace(op, ws.path)
    rep2 = reconcile(op, ws.path)
    assert rep2["ok"] and rep2["missing_artifacts"] == []
    # a verified report on ANOTHER venture doesn't fail v1's check
    other_id = op.db.execute(
        "SELECT id FROM ventures WHERE name='other'").fetchone()["id"]
    op.db.execute(
        "UPDATE reports SET status='verified' WHERE venture_id=?",
        (other_id,))
    op.db.commit()
    assert reconcile(op, ws.path)["ok"] is True
