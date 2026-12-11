import json

from scripts.prospective_decision_log import draft_template, load_rows, main
from ops.decision_corpus import validate_rows


def test_template_is_explicitly_not_evidence_or_active():
    template = draft_template()
    assert template["status"] == "template_only_not_evidence"
    assert template["independent_review_status"] == "not_started"
    assert template["approvals"]["operator_protocol_approval"] is False
    report = validate_rows([template], registry_sources={"aean-prospective-operator-ledger"})
    assert report["row_counts"]["accepted"] == 0
    assert report["row_counts"]["accepted"] + report["row_counts"]["pending"] + report["row_counts"]["rejected"] == 1


def test_cli_template_write_and_load_rows(tmp_path):
    out = tmp_path / "draft.json"
    assert main(["template", "--out", str(out)]) == 0
    rows = load_rows(str(out))
    assert len(rows) == 1
    assert rows[0]["schema"] == "prospective-decision-record-draft-v1"
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["instructions"]["activation"].startswith("do not use")


def test_protocol_artifact_is_draft_and_not_activated():
    protocol = json.loads(open("NEURAL_ARCHITECTURE_RESEARCH/PROSPECTIVE_EVIDENCE_PROTOCOL.json", encoding="utf-8").read())
    assert protocol["status"] == "draft_not_approved_not_activated"
    assert protocol["activation"]["activated"] is False
    assert all(value is False for value in protocol["activation"]["required_approvals"].values())
    assert protocol["frozen_gate_reminder"]["current_verified_eligible_decisions"] == 0
