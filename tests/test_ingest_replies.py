"""ingest_replies: operator-declared reply ingest idempotency."""
import datetime

from aean.memory import VentureWorkspace
from scripts import ingest_replies

TODAY = datetime.date.today().isoformat()


def test_rerun_does_not_duplicate_outcome_events(tmp_path, capsys):
    """Reply evidence dedups on source_id; the outcomes record must
    dedup the same way or a re-run misrepresents one observation as
    two."""
    path = str(tmp_path / "v.jsonl")
    ws = VentureWorkspace(path, "v", business_type="svc")
    ev = ws.add_evidence("prior", "src", TODAY, TODAY,
                         basis="observed")
    prop = ws.draft_experiment(
        "replies come", "reply_rate", 0.2, 0.0, "stop", ["alt"],
        [ev["id"]], what_would_change="x", failure_modes=["y"],
        permissions_needed=[])
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    rep_file = tmp_path / "replies.txt"
    rep_file.write_text("outreach-1 | sounds useful | lost_work=no\n",
                        encoding="utf-8")
    argv = ["--venture", "v", "--dir", str(tmp_path), "--sends", "5",
            "--replies", str(rep_file), "--observed-at", TODAY,
            "--known-at", TODAY]
    ingest_replies.main(argv)
    ingest_replies.main(argv)
    capsys.readouterr()
    outs = [e for e in VentureWorkspace(path, "v").events
            if e["kind"] == "outcomes"]
    assert len(outs) == 1
    evs = [e for e in VentureWorkspace(path, "v").events
           if e["kind"] == "evidence"]
    assert len(evs) == 2  # prior + outreach-1, not a duplicate
