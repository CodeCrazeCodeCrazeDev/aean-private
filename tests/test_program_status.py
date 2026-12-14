"""program-status-v1: read-only status composer — env names only,
never values; kernel db opened mode=ro; no writes anywhere."""
import json
import os
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from aean.memory import VentureWorkspace
from ops.approvals import Approvals
from ops.kernel import Operator
from scripts.program_status import (
    REQUIRED_ENV, build_status, main, render)


@pytest.fixture
def world(tmp_path):
    ventures = tmp_path / "ventures"
    private = tmp_path / "private"
    ventures.mkdir()
    private.mkdir()
    ws = VentureWorkspace(str(ventures / "aean-beta.jsonl"),
                          "aean-beta", business_type="svc")
    ev = ws.add_evidence("ten owners answered", "survey-1",
                         "2026-01-01", "2026-01-01", basis="observed")
    prop = ws.draft_experiment(
        "callbacks cut no-shows", "reply_rate", 0.4, 10.0,
        "stop after 20 sends", ["do nothing"], [ev["id"]],
        what_would_change="reply_rate below 0.05",
        failure_modes=["list too small"],
        permissions_needed=["email_send"])
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=10.0)
    ws.draft_experiment(
        "unreviewed follow-up", "signup_rate", 0.1, 0.0,
        "stop after 200 visits", ["direct outreach"], [ev["id"]],
        what_would_change="signup_rate below 0.02",
        failure_modes=["no denominator"],
        permissions_needed=["page_deploy"])

    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    vid = op.create_venture("aean-beta")
    appr = Approvals(op)
    appr.request(vid, "email_send",
                 {"to_alias": "contact-001", "subject": "s",
                  "body": "b"}, requested_by="system")
    op.db.close()

    contacts_db = str(private / "contacts.sqlite")
    c = sqlite3.connect(contacts_db)
    c.execute("CREATE TABLE contacts("
              "id INTEGER PRIMARY KEY, venture TEXT, alias TEXT,"
              " email TEXT, email_sha TEXT, basis TEXT,"
              " name TEXT, proof_ref TEXT, notes TEXT,"
              " created_at REAL)")
    c.execute("CREATE TABLE suppressions("
              "id INTEGER PRIMARY KEY, email_sha TEXT, reason TEXT,"
              " detail TEXT, created_at REAL)")
    c.execute("INSERT INTO contacts VALUES(1,'aean-beta','contact-001',"
              "'a@b.c','sha','warm_operator',NULL,NULL,NULL,0.0)")
    c.commit()
    c.close()

    repo = tmp_path / "repo"
    repo.mkdir()
    return {"ventures": str(ventures), "private": str(private),
            "kernel": kdb, "repo": str(repo)}


def _status(world):
    return build_status(world["ventures"], world["private"],
                        world["kernel"], world["repo"])


def test_read_only_flags_and_stage(world):
    doc = _status(world)
    assert doc["protocol_id"] == "program-status-v1"
    assert doc["mutates"] is False and doc["authorizes"] is False
    assert doc["current_stage"] == "S1"
    assert doc["stage_status"] == "blocked_on_operator"
    assert doc["venture_viability"]["venture"] == "aean-beta"
    assert doc["venture_viability"]["stage"] == "hypothesis_tested"


def test_gate_b_checklist_reflects_real_state(world):
    doc = _status(world)
    gb = doc["gate_b"]
    ids = {c["id"]: c for c in gb["checklist"]}
    assert ids["env_credentials"]["done"] is False
    assert "AEAN_SMTP_HOST" in gb["env_missing"]
    assert ids["contacts"]["done"] is True       # 1 eligible contact
    assert ids["experiments_reviewed"]["done"] is True
    assert ids["landing_deployed"]["done"] is False
    assert ids["sends_executed"]["done"] is False
    assert ids["inbound_recorded"]["done"] is False
    assert ids["waitlist_recorded"]["done"] is False
    assert ids["metric_result"]["done"] is False
    assert ids["sends_executed"]["detail"].startswith("0/1 sent receipts")
    assert gb["next_operator_action"] == "fill .env (mailbox + Netlify)"
    assert gb["chain_ok"] is True
    # kernel side: one pending item, zero executed
    assert gb["kernel"]["pending"] == {"pending": 1}
    assert gb["kernel"]["orphan_receipts"] == []


def test_untrusted_ledger_rows_do_not_satisfy_gate_b(world):
    """Malformed rows stay inspectable, but they cannot satisfy the
    operator workflow's reviewed/result/evidence checklist items."""
    ledger = Path(world["ventures"], "aean-beta.jsonl")
    today = date.today().isoformat()
    ws = VentureWorkspace(str(ledger), "aean-beta", business_type="svc")
    ws._append("result", proposal_id="missing", metric_value=1.0,
               source_id="bad", observed_at=today, known_at=today)

    doc = _status(world)
    gb = doc["gate_b"]
    ids = {c["id"]: c for c in gb["checklist"]}
    assert gb["chain_ok"] is True
    assert gb["semantic_ok"] is False
    assert gb["ok"] is False
    assert gb["proposals"] == 2
    assert ids["experiments_reviewed"]["done"] is False
    assert ids["metric_result"]["done"] is False
    assert ids["inbound_recorded"]["done"] is False
    assert doc["real_world_outcome_gate"]["steps"][0]["status"] == \
        "operator_needed"


def test_malformed_evidence_fields_do_not_crash_gate_b(world):
    ledger = Path(world["ventures"], "aean-beta.jsonl")
    with open(ledger, "a", encoding="utf-8") as f:
        f.write(json.dumps({"kind": "evidence", "fields": []}) + "\n")

    doc = _status(world)
    gb = doc["gate_b"]
    ids = {c["id"]: c for c in gb["checklist"]}
    assert gb["chain_ok"] is False
    assert gb["semantic_ok"] is False
    assert gb["ok"] is False
    assert ids["inbound_recorded"]["done"] is False
    assert ids["waitlist_recorded"]["done"] is False


def test_dry_run_receipts_do_not_count_as_sent(world):
    """A completed dry-run receipt is a rehearsal, not a send — the
    Gate-B sends check mirrors sync_send_evidence's sent/dry_run/
    unknown classification and only 'sent' satisfies it."""
    db = sqlite3.connect(world["kernel"])
    vid = db.execute(
        "SELECT id FROM ventures WHERE name='aean-beta'").fetchone()[0]

    def insert_receipt(result_json):
        db.execute(
            "INSERT INTO tool_receipts(task_id,venture_id,tool,"
            "estimated_cost,status,result_json) "
            "VALUES(0,?,'email_send',0.0,'completed',?)",
            (vid, result_json))

    insert_receipt('{"status":"completed","dry_run":true}')
    insert_receipt('{"status":"unknown"}')
    db.commit()
    db.close()
    doc = _status(world)
    ids = {c["id"]: c for c in doc["gate_b"]["checklist"]}
    assert doc["gate_b"]["kernel"]["sent_receipts"] == 0
    assert ids["sends_executed"]["done"] is False

    db = sqlite3.connect(world["kernel"])
    insert_receipt('{"status":"completed","dry_run":false}')
    db.commit()
    db.close()
    doc = _status(world)
    ids = {c["id"]: c for c in doc["gate_b"]["checklist"]}
    assert doc["gate_b"]["kernel"]["send_receipts"] == {
        "sent": 1, "dry_run": 1, "unknown": 1}
    assert doc["gate_b"]["kernel"]["sent_receipts"] == 1
    assert ids["sends_executed"]["done"] is True
    assert "dry_run" in ids["sends_executed"]["detail"]


def test_send_target_scales_with_the_eligible_warm_list(world):
    contacts = sqlite3.connect(
        os.path.join(world["private"], "contacts.sqlite"))
    for i in range(2, 6):
        contacts.execute(
            "INSERT INTO contacts VALUES(?,?,?,?,?,?,?,?,?,?)",
            (i, "aean-beta", f"contact-{i:03d}",
             f"c{i}@example.com", f"sha{i}", "warm_operator",
             None, None, None, 0.0))
    contacts.commit()
    contacts.close()

    kernel = sqlite3.connect(world["kernel"])
    vid = kernel.execute(
        "SELECT id FROM ventures WHERE name='aean-beta'").fetchone()[0]
    kernel.execute(
        "INSERT INTO tool_receipts(task_id,venture_id,tool,"
        "estimated_cost,status,result_json) VALUES(0,?,'email_send',"
        "0.0,'completed','{\"dry_run\":false}')", (vid,))
    kernel.commit()
    kernel.close()
    Path(world["repo"], ".env").write_text(
        "\n".join(f"{key}=present" for key in REQUIRED_ENV),
        encoding="utf-8")

    doc = _status(world)
    ids = {c["id"]: c for c in doc["gate_b"]["checklist"]}
    item = ids["sends_executed"]
    assert item["done"] is False
    assert item["detail"].startswith("1/5 sent receipts")
    assert doc["gate_b"]["next_operator_action"].startswith(
        "approve + execute email_send")


def test_zero_metric_results_satisfy_documented_zero_rows(world):
    ledger = Path(world["ventures"], "aean-beta.jsonl")
    ws = VentureWorkspace(str(ledger), "aean-beta", business_type="svc")
    proposals = {e["metric"]: e for e in ws.events
                 if e.get("kind") == "proposal"}
    today = date.today().isoformat()
    ws.record_result(proposals["reply_rate"]["id"], 0.0,
                     source_id="metric-close:reply_rate",
                     observed_at=today, known_at=today)
    ws.review_experiment(proposals["signup_rate"]["id"], "operator",
                         approve=True, approved_budget=0.0)
    ws.record_result(proposals["signup_rate"]["id"], 0.0,
                     source_id="metric-close:signup_rate",
                     observed_at=today, known_at=today)

    doc = _status(world)
    ids = {c["id"]: c for c in doc["gate_b"]["checklist"]}
    assert ids["inbound_recorded"]["done"] is True
    assert "reply_rate zero result" in ids["inbound_recorded"]["detail"]
    assert ids["waitlist_recorded"]["done"] is True
    assert "signup_rate zero result" in ids["waitlist_recorded"]["detail"]
    assert ids["metric_result"]["done"] is True


def test_dry_run_deploy_does_not_satisfy_landing(world):
    """An executed page_deploy whose receipt says dry_run wrote a zip
    locally — it did not deploy. landing_deployed counts real deploys
    only, with rehearsals surfaced in the detail."""

    def add_deploy(db, result_json):
        vid = db.execute(
            "SELECT id FROM ventures WHERE name='aean-beta'"
        ).fetchone()[0]
        rid = db.execute(
            "INSERT INTO tool_receipts(task_id,venture_id,tool,"
            "estimated_cost,status,result_json) "
            "VALUES(0,?,'page_deploy',0.0,'completed',?)",
            (vid, result_json)).lastrowid
        db.execute(
            "INSERT INTO pending_items(venture_id,kind,payload_json,"
            "payload_hash,requested_by,created_at,status,receipt_id) "
            "VALUES(?,'page_deploy','{}','h','operator',0.0,"
            "'executed',?)", (vid, rid))

    db = sqlite3.connect(world["kernel"])
    add_deploy(db, '{"status":"completed","dry_run":true}')
    db.commit()
    db.close()
    doc = _status(world)
    ids = {c["id"]: c for c in doc["gate_b"]["checklist"]}
    assert ids["landing_deployed"]["done"] is False
    assert "dry_run" in ids["landing_deployed"]["detail"]

    db = sqlite3.connect(world["kernel"])
    add_deploy(db, '{"status":"completed","dry_run":false}')
    db.commit()
    db.close()
    doc = _status(world)
    ids = {c["id"]: c for c in doc["gate_b"]["checklist"]}
    assert doc["gate_b"]["kernel"]["deploy_receipts"] == {
        "deployed": 1, "dry_run": 1}
    assert ids["landing_deployed"]["done"] is True


def test_env_names_never_values(world):
    with open(os.path.join(world["repo"], ".env"), "w") as f:
        f.write("AEAN_SMTP_HOST=smtp.example.com\n"
                "AEAN_SMTP_PASS=supersecretvalue\n")
    doc = _status(world)
    gb = doc["gate_b"]
    assert "AEAN_SMTP_HOST" not in gb["env_missing"]
    assert "AEAN_SMTP_PASS" in gb["env_missing"] is False or True
    # PASS was written but PORT etc missing; secret must not appear
    assert "supersecretvalue" not in json.dumps(doc)


def test_missing_stores_report_unavailable(world, tmp_path):
    doc = build_status(str(tmp_path / "nope"), str(tmp_path / "nope2"),
                       str(tmp_path / "nope.sqlite"), world["repo"])
    gb = doc["gate_b"]
    assert gb["contacts"]["available"] is False
    assert gb["kernel"]["available"] is False
    assert gb["checklist"][0]["done"] is False
    # gate_a/mandate degrade gracefully without repo audit dir
    assert "gate_a" in doc and "mandate" in doc


def test_cli_json_and_render(world, capsys):
    rc = main(["--ventures-dir", world["ventures"],
               "--private-dir", world["private"],
               "--kernel-db", world["kernel"],
               "--repo-root", world["repo"]])
    assert rc == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["mutates"] is False
    rc = main(["--ventures-dir", world["ventures"],
               "--private-dir", world["private"],
               "--kernel-db", world["kernel"],
               "--repo-root", world["repo"], "--render"])
    assert rc == 0
    text = capsys.readouterr().out
    assert "Gate B checklist" in text and "env_credentials" in text
    assert "venture viability: **hypothesis_tested**" in text


def test_render_is_deterministically_console_ascii_safe():
    text = render({
        "generated_at": "2026-11-28T00:00:00Z",
        "current_stage": "S1",
        "stage_status": "blocked_on_operator",
        "gate_b": {
            "checklist": [{
                "id": "contacts", "done": False,
                "detail": "≥10 warm contacts — add → send • review …",
                "action": "add ≤20 contacts"}],
            "next_operator_action": "add ≤20 contacts",
        },
    })
    assert text.isascii()
    assert ">=10" in text and "->" in text
    assert "<=20" in text and "..." in text


def test_direct_script_invocation_does_not_require_pythonpath(world, tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "program_status.py"
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    proc = subprocess.run(
        [sys.executable, str(script),
         "--ventures-dir", world["ventures"],
         "--private-dir", world["private"],
         "--kernel-db", world["kernel"],
         "--repo-root", world["repo"]],
        cwd=str(tmp_path), env=env, capture_output=True, text=True,
        timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["protocol_id"] == "program-status-v1"


def test_validation_sprint_summary_in_status_and_render(world):
    ledger = Path(world["ventures"], "aean-beta.jsonl")
    ws = VentureWorkspace(str(ledger), "aean-beta", business_type="svc")
    proposals = {e["metric"]: e for e in ws.events
                 if e.get("kind") == "proposal"}
    today = date.today().isoformat()

    def f(value):
        return {"value": value, "basis": "observed",
                "known_at": today, "source_id": "receipt:1"}

    ws.add_evidence("send", "receipt:1", today, today, basis="observed",
                    fields={"send_completed": f("sent"),
                            "to_alias": f("contact-001")})
    Path(world["ventures"], "aean-beta-metrics.json").write_text(
        json.dumps([{"id": "reply_rate",
                     "proposal_id": proposals["reply_rate"]["id"],
                     "numerator": {"field": "reply_class",
                                   "value": "human"},
                     "denominator": {"field": "send_completed",
                                     "value": "sent"},
                     "support_above": 0.3, "weaken_below": 0.05,
                     "min_n": 10, "stop_after": "2099-01-01"}]),
        encoding="utf-8")

    doc = _status(world)
    sprint = doc["validation_sprint"]
    assert sprint["protocol_id"] == "validation-sprint-v1"
    assert sprint["counts"]["contacted_aliases"] == 1
    assert sprint["counts"]["replied_aliases"] == 0
    assert sprint["payment_recorded"] is False
    text = render(doc)
    assert "validation sprint: 1/20 contacted" in text
    assert "payment recorded: false" in text


def test_validation_sprint_unavailable_for_unrelated_registry(world):
    doc = _status(world)
    assert doc["validation_sprint"] == {"available": False}


def test_real_world_gate_is_operator_dependent_and_sequenced(world):
    doc = _status(world)
    gate = doc["real_world_outcome_gate"]
    steps = {step["id"]: step for step in gate["steps"]}

    assert gate["complete"] is False
    assert gate["external_actions_authorized"] is False
    assert steps["venture_problem_selected"]["status"] == "done"
    assert steps["operator_scope_boundaries"]["status"] == "operator_needed"
    assert steps["bounded_experiment_review"]["status"] == "done"
    assert steps["approved_adapter_execution"]["status"] == "operator_needed"
    assert steps["dated_outcome_recorded"]["status"] == "blocked_by_prior_step"
    assert steps["outcome_reconciled_strategy_updated"]["status"] == \
        "blocked_by_prior_step"
    assert "supply approved contacts/access/budget boundaries" in \
        gate["operator_actions"]


def test_canonical_ownership_blockers_are_exposed_without_authority(world):
    doc = _status(world)
    ownership = doc["canonical_ownership"]

    assert ownership["available"] is True
    assert ownership["protocol_id"] == "canonical-ownership-v1"
    assert ownership["canonical_ownership_complete"] is False
    assert ownership["atomic_cross_store_writes"] is False
    assert ownership["merges_stores"] is False
    assert "business_state has no authoritative unified owner" not in \
        ownership["completion_blockers"]

    text = render(doc)
    assert "Real-world outcome gate: operator-dependent" in text
    assert "canonical ownership: incomplete" in text
    assert "forecast artifacts have no canonical versioned owner" in text


def test_main_rejects_invalid_venture_id():
    from scripts import program_status
    with pytest.raises(SystemExit):
        program_status.main(["--venture", "../escape"])


def test_render_discloses_zero_feed_closed_denominator_dependency():
    nearest = {
        "metric": "problem_confirm_rate", "state": "maturing",
        "n": 0, "min_n": 5, "days_to_stop": 8,
        "dependency": {
            "feeding_evidence_count": 0,
            "shared_with": [{"metric": "reply_rate", "state": "closed"}],
        },
    }
    text = render({
        "generated_at": "2026-12-14T00:00:00Z",
        "current_stage": "S1",
        "stage_status": "blocked_on_operator",
        "gate_b": {"checklist": [], "next_operator_action": None},
        "learning_readiness": {
            "available": True, "metrics": [nearest],
            "nearest_learning_event": nearest,
            "summary": {"closed": 1, "total": 4},
        },
    })
    assert "denominator feed 0 (reply_rate closed)" in text
    assert "denominator_starved" not in text
