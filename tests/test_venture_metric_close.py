"""venture-metric-close-v1 registry delegation + legacy outreach path."""
import datetime
import json

import pytest

from aean.memory import VentureWorkspace
from scripts import venture_metric_close as vmc

TODAY = datetime.date.today().isoformat()
STOP = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()


def _field(value, basis="observed"):
    return {"value": value, "basis": basis, "known_at": TODAY,
            "source_id": "src"}


def _venture(tmp_path, name="v"):
    return VentureWorkspace(str(tmp_path / f"{name}.jsonl"), name,
                            business_type="svc")


def _proposal(ws, metric="reply_rate", predicted=0.2):
    ev = ws.add_evidence("prior", "src", TODAY, TODAY,
                         basis="observed")
    return ws.draft_experiment(
        "replies come", metric, predicted, 0.0, "stop", ["alt"],
        [ev["id"]], what_would_change="x", failure_modes=["y"],
        permissions_needed=["email_send"])


def _registry(tmp_path, name, prop_id):
    spec = [{"id": "reply_rate", "proposal_id": prop_id,
             "numerator": {"field": "reply_class", "value": "human"},
             "denominator": {"field": "send_completed",
                             "value": "sent"},
             "support_above": 0.3, "weaken_below": 0.05,
             "min_n": 1, "stop_after": STOP}]
    path = tmp_path / f"{name}-metrics.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def _send_reply_evidence(ws):
    for i in range(2):
        ws.add_evidence(f"send {i}", f"r:{i}", TODAY, TODAY,
                        basis="observed",
                        fields={"send_completed": _field("sent")})
    ws.add_evidence("reply", "m:1", TODAY, TODAY,
                    basis="reported_by_source",
                    fields={"reply_class": _field("human",
                                                  "reported_by_source")})


def _run(tmp_path, metric="reply_rate", *extra):
    return vmc.main(["--venture", "v", "--metric", metric,
                     "--ventures-dir", str(tmp_path),
                     "--observed-at", TODAY, "--known-at", TODAY,
                     *extra])


def test_registry_mode_closes_through_ops_metrics(tmp_path, capsys):
    ws = _venture(tmp_path)
    prop = _proposal(ws)
    _registry(tmp_path, "v", prop["id"])
    _send_reply_evidence(ws)
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    assert _run(tmp_path) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mode"] == "registry"
    assert out["status"] == "closed"
    assert out["close"]["status"] == "closed"
    assert out["close"]["value"] == 0.5
    assert any(e.get("kind") == "result"
               and e.get("proposal_id") == prop["id"]
               for e in vmc._load_events(str(tmp_path / "v.jsonl")))


def test_registry_mode_dry_run_does_not_record(tmp_path, capsys):
    ws = _venture(tmp_path)
    prop = _proposal(ws)
    _registry(tmp_path, "v", prop["id"])
    _send_reply_evidence(ws)
    assert _run(tmp_path, "reply_rate", "--dry-run") == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "dry_run"
    assert out["due"] is True
    assert out["value"] == 0.5
    assert not any(e.get("kind") == "result" for e in ws.events)


def test_registry_dry_run_censors_evidence_known_after_observed_at(
        tmp_path, capsys):
    ws = _venture(tmp_path)
    prop = _proposal(ws)
    _registry(tmp_path, "v", prop["id"])
    _send_reply_evidence(ws)
    observed = (datetime.date.today()
                - datetime.timedelta(days=1)).isoformat()
    assert vmc.main(["--venture", "v", "--metric", "reply_rate",
                     "--ventures-dir", str(tmp_path),
                     "--observed-at", observed, "--known-at", TODAY,
                     "--dry-run"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["n"] == 0
    assert out["k"] == 0
    assert out["evidence_as_of"] == observed
    assert out["censored_ledger_evidence_count"] == 4
    assert out["evidence_censoring_basis"] == (
        "close_observed_at_not_preregistered_stop_rule")


def test_close_rejects_inconsistent_dates_before_dry_run(tmp_path, capsys):
    ws = _venture(tmp_path)
    prop = _proposal(ws)
    _registry(tmp_path, "v", prop["id"])
    assert vmc.main(["--venture", "v", "--metric", "reply_rate",
                     "--ventures-dir", str(tmp_path),
                     "--observed-at", TODAY, "--known-at", "2020-01-01",
                     "--dry-run"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert "observed_at <= known_at" in out["error"]


def test_registry_mode_blocked_until_operator_review(tmp_path, capsys):
    ws = _venture(tmp_path)
    prop = _proposal(ws)
    _registry(tmp_path, "v", prop["id"])
    _send_reply_evidence(ws)
    assert _run(tmp_path) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "blocked"
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    assert _run(tmp_path) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "closed"


def test_malformed_ledger_fails_closed_before_metric(tmp_path, capsys):
    ws = _venture(tmp_path)
    prop = _proposal(ws)
    _registry(tmp_path, "v", prop["id"])
    _send_reply_evidence(ws)
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    with open(ws.path, "a", encoding="utf-8") as f:
        f.write("{not-json\n")
    assert _run(tmp_path, "reply_rate", "--dry-run") == 1
    out = json.loads(capsys.readouterr().out)
    assert out["error"] == "venture ledger untrusted"
    assert out["chain_ok"] is False
    assert out["semantic_ok"] is False
    assert not any(e.get("kind") == "result" for e in ws.events)


def test_lifecycle_invalid_ledger_fails_closed_before_metric(
        tmp_path, capsys):
    ws = _venture(tmp_path)
    prop = _proposal(ws)
    _registry(tmp_path, "v", prop["id"])
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    ws._append("review", proposal_id="ghost", reviewer="operator",
               approved=True, approved_budget=0.0,
               basis="operator_input")
    assert _run(tmp_path, "reply_rate", "--dry-run") == 1
    out = json.loads(capsys.readouterr().out)
    assert out["error"] == "venture ledger untrusted"
    assert out["chain_ok"] is True
    assert out["semantic_ok"] is False
    assert "missing proposal" in out["verification_error"]


def test_signed_venture_identity_must_match_requested_venture(
        tmp_path, capsys):
    ws = VentureWorkspace(str(tmp_path / "v.jsonl"), "other",
                          business_type="svc")
    prop = _proposal(ws)
    _registry(tmp_path, "v", prop["id"])
    assert _run(tmp_path, "reply_rate", "--dry-run") == 1
    out = json.loads(capsys.readouterr().out)
    assert out["error"] == "venture ledger identity mismatch"
    assert out["ledger_venture"] == "other"


def test_close_writer_rejects_changed_ledger_snapshot(tmp_path):
    ws = _venture(tmp_path)
    prop = _proposal(ws)
    verified = ws.events
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    with pytest.raises(ValueError, match="ledger changed"):
        vmc._write_workspace(ws.path, "v", verified)


def test_legacy_outreach_mode_still_closes_reply_rate(tmp_path, capsys):
    ws = _venture(tmp_path, "reply-time")
    prop = _proposal(ws)
    ws.add_evidence("send", "outreach-1-send", TODAY, TODAY,
                    basis="observed")
    ws.add_evidence("reply", "outreach-1", TODAY, TODAY,
                    basis="reported_by_source")
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    assert vmc.main([
        "--venture", "reply-time", "--metric", "reply_rate",
        "--ventures-dir", str(tmp_path),
        "--observed-at", TODAY, "--known-at", TODAY]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mode"] == "outreach"
    assert out["status"] == "closed"
    assert out["value"] == 1.0


def test_no_registry_rejects_unsupported_metric(tmp_path, capsys):
    ws = _venture(tmp_path, "reply-time")
    _proposal(ws)
    assert vmc.main([
        "--venture", "reply-time", "--metric", "problem_confirm_rate",
        "--ventures-dir", str(tmp_path),
        "--observed-at", TODAY, "--known-at", TODAY]) == 1
    out = json.loads(capsys.readouterr().out)
    assert "unsupported outreach metric" in out["error"]


def test_orphan_reply_cannot_inflate_reply_rate(tmp_path, capsys):
    """A reply keyed outreach-N with no outreach-N-send is not a
    contacted alias -- it must not enter the numerator (and must be
    disclosed in provenance), else k can exceed n / overstate."""
    ws = _venture(tmp_path, "reply-time")
    prop = _proposal(ws)
    for i in (1, 2, 3):
        ws.add_evidence("send", f"outreach-{i}-send", TODAY, TODAY,
                        basis="observed")
    ws.add_evidence("reply", "outreach-1", TODAY, TODAY,
                    basis="reported_by_source")
    ws.add_evidence("reply", "outreach-2", TODAY, TODAY,
                    basis="reported_by_source")
    ws.add_evidence("reply", "outreach-4", TODAY, TODAY,
                    basis="reported_by_source")
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    assert vmc.main([
        "--venture", "reply-time", "--metric", "reply_rate",
        "--ventures-dir", str(tmp_path),
        "--observed-at", TODAY, "--known-at", TODAY]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["k"] == 2 and out["n"] == 3
    assert out["value"] == pytest.approx(2 / 3)
    assert "no matching send" in out["provenance"]
    assert "'4'" in out["provenance"]
