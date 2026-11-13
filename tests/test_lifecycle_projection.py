"""lifecycle-projection-v1 — canonical read-only lifecycle view across
workflow state vocabularies (EOS-04)."""

import json

from ops.lifecycle_projection import (CANONICAL_STAGES, MAPS, PROTOCOL,
                                      canonical_stage, project,
                                      project_item, scan_json_catalog)


def test_every_mapped_state_lands_in_canonical_vocab():
    for etype, table in MAPS.items():
        for raw, stage in table.items():
            got, mapped = canonical_stage(etype, raw)
            assert mapped and got == stage
            assert got in CANONICAL_STAGES


def test_unmapped_and_unknown_type_fail_closed():
    assert canonical_stage("package", "teleported") == ("unmapped", False)
    import pytest
    with pytest.raises(ValueError):
        canonical_stage("not_a_type", "x")


def test_project_aggregates_stages_and_flags_unmapped():
    items = [
        project_item("package", "p1", "listed", venture_id=1),
        project_item("quote", "q1", "issued"),
        project_item("work_order", "w1", "settled"),
        project_item("connector", "c1", "mystery_state"),
    ]
    doc = project(items)
    assert doc["protocol"] == PROTOCOL
    assert doc["mutates"] is False
    assert doc["coordinates_writes"] is False
    s = doc["summary"]
    assert s["by_stage"]["execution"] == 1   # package listed
    assert s["by_stage"]["approval"] == 1    # quote issued
    assert s["by_stage"]["settlement"] == 1  # work_order settled
    assert s["unmapped"] == [{
        "entity_type": "connector", "entity_id": "c1",
        "raw_state": "mystery_state"}]


def test_scan_json_catalog_reads_state_collection(tmp_path):
    doc = {"contract": "work-order-v1",
           "orders": {"wo-1": {"state": "executing", "created_at": 5,
                               "customer": "c"},
                      "wo-2": {"state": "quoted"}},
           "idempotency": {"k": "wo-1"}}
    p = tmp_path / "wo.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    items = scan_json_catalog(p)
    assert len(items) == 2
    assert {i["entity_id"] for i in items} == {"wo-1", "wo-2"}
    assert all(i["entity_type"] == "work_order" for i in items)
    assert all(i["detail"]["collection_key"] == "orders" for i in items)
    stages = {i["entity_id"]: i["canonical_stage"] for i in items}
    assert stages == {"wo-1": "execution", "wo-2": "intake"}
    assert scan_json_catalog(tmp_path / "missing.json") == []
