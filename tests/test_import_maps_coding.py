"""import-maps-coding-v1 — operator desktop coding lands in the ledger
hash-chained, idempotent, aliased. The bridge never closes the metric;
closure stays the operator's separate gated act."""
import json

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
    assert (vdir / "review-gap.jsonl").read_bytes() == before
