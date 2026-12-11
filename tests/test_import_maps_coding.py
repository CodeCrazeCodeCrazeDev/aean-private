"""import-maps-coding-v1 — operator desktop coding lands in the ledger
hash-chained, idempotent, aliased. The bridge never closes the metric;
closure stays the operator's separate gated act."""
import json

import pytest

from aean.memory import VentureWorkspace
from scripts.import_maps_coding import import_sheet

TODAY = "2026-11-28"


def _setup(tmp_path, rows):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    ws = VentureWorkspace(str(vdir / "review-gap.jsonl"), "review-gap",
                          business_type="svc")
    sheet = tmp_path / "coding.json"
    sheet.write_text(json.dumps(rows), encoding="utf-8")
    return vdir, ws, sheet


def _row(name="Acme Plumbing", coded=3, unanswered=2):
    return {"business": name, "profile_url": "maps.google.com/x",
            "negatives_coded": coded, "unanswered": unanswered}


def test_import_lands_evidence_with_provenance(tmp_path):
    vdir, ws, sheet = _setup(tmp_path, [_row()])
    out = import_sheet(vdir, "review-gap", sheet,
                       observed_at=TODAY, known_at=TODAY)
    assert out["imported"] == 1
    ws2 = VentureWorkspace(str(vdir / "review-gap.jsonl"), "review-gap")
    ev = [e for e in ws2.events if e.get("kind") == "evidence"]
    assert len(ev) == 1
    f = ev[0]["fields"]
    assert f["negatives_coded"]["value"] == 3
    assert f["unanswered"]["value"] == 2
    assert "business_key" in f
    for cell in f.values():
        assert cell["basis"] and cell["source_id"] and cell["known_at"]


def test_business_name_never_enters_ledger(tmp_path):
    vdir, ws, sheet = _setup(tmp_path, [_row(name="Acme Plumbing LLC")])
    import_sheet(vdir, "review-gap", sheet,
                 observed_at=TODAY, known_at=TODAY)
    raw = (vdir / "review-gap.jsonl").read_text(encoding="utf-8")
    assert "Acme" not in raw


def test_idempotent_reimport_skips(tmp_path):
    vdir, ws, sheet = _setup(tmp_path, [_row()])
    import_sheet(vdir, "review-gap", sheet,
                 observed_at=TODAY, known_at=TODAY)
    out = import_sheet(vdir, "review-gap", sheet,
                       observed_at=TODAY, known_at=TODAY)
    assert out["imported"] == 0
    assert out["skipped_existing"] == 1


def test_example_row_never_imported(tmp_path):
    vdir, ws, sheet = _setup(
        tmp_path, [{"business": "EXAMPLE — delete me",
                    "profile_url": "maps.google.com/...",
                    "negatives_coded": 3, "unanswered": 2}])
    out = import_sheet(vdir, "review-gap", sheet,
                       observed_at=TODAY, known_at=TODAY)
    assert out["imported"] == 0
    assert out["skipped_placeholder"] == 1


def test_dry_run_writes_nothing(tmp_path):
    vdir, ws, sheet = _setup(tmp_path, [_row()])
    before = (vdir / "review-gap.jsonl").read_bytes()
    out = import_sheet(vdir, "review-gap", sheet,
                       observed_at=TODAY, known_at=TODAY, dry_run=True)
    assert out["imported"] == 1  # would import
    assert out["ok"] is True
    assert out["ledger"]["chain_ok"] is True
    assert out["ledger"]["semantic_ok"] is True
    assert out["ledger"]["verification_error"] is None
    assert (vdir / "review-gap.jsonl").read_bytes() == before


def test_malformed_ledger_refuses_import(tmp_path):
    vdir, ws, sheet = _setup(tmp_path, [_row()])
    with open(ws.path, "a", encoding="utf-8") as f:
        f.write("{not-json\n")
    out = import_sheet(vdir, "review-gap", sheet,
                       observed_at=TODAY, known_at=TODAY)
    assert out["ok"] is False
    assert out["imported"] == 0
    assert out["error"] == "venture ledger untrusted"
    assert out["ledger"]["chain_ok"] is False


def test_lifecycle_invalid_ledger_refuses_import(tmp_path):
    vdir, ws, sheet = _setup(tmp_path, [_row()])
    ws._append("review", proposal_id="ghost", reviewer="operator",
               approved=True, approved_budget=0.0,
               basis="operator_input")
    out = import_sheet(vdir, "review-gap", sheet,
                       observed_at=TODAY, known_at=TODAY)
    assert out["ok"] is False
    assert out["imported"] == 0
    assert out["ledger"]["chain_ok"] is True
    assert out["ledger"]["semantic_ok"] is False


def test_signed_venture_identity_must_match(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    VentureWorkspace(str(vdir / "review-gap.jsonl"), "other",
                     business_type="svc")
    sheet = tmp_path / "coding.json"
    sheet.write_text(json.dumps([_row()]), encoding="utf-8")
    out = import_sheet(vdir, "review-gap", sheet,
                       observed_at=TODAY, known_at=TODAY)
    assert out["ok"] is False
    assert out["error"] == "venture ledger identity mismatch"
    assert out["ledger_venture"] == "other"


def test_sheet_must_be_a_list(tmp_path):
    vdir, ws, sheet = _setup(tmp_path, [])
    sheet.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
    out = import_sheet(vdir, "review-gap", sheet,
                       observed_at=TODAY, known_at=TODAY)
    assert out["ok"] is False
    assert out["error"] == "coding sheet must be a list"


def test_import_writer_rejects_changed_ledger_snapshot(tmp_path):
    from scripts.import_maps_coding import _write_workspace
    vdir, ws, sheet = _setup(tmp_path, [])
    verified = ws.events
    ws.add_evidence("changed", "src", TODAY, TODAY, basis="observed")
    with pytest.raises(ValueError, match="ledger changed"):
        _write_workspace(str(vdir / "review-gap.jsonl"), "review-gap",
                         verified)


def test_invalid_venture_id_refused_before_path_build(tmp_path):
    vdir, ws, sheet = _setup(tmp_path, [_row()])
    out = import_sheet(vdir, "../escape", sheet,
                       observed_at=TODAY, known_at=TODAY)
    assert out["ok"] is False
    assert "invalid venture id" in out["error"]
