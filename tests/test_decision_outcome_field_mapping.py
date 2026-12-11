import hashlib
import json
from pathlib import Path

from scripts.decision_corpus_validate import registry_source_ids

ROOT = Path("NEURAL_ARCHITECTURE_RESEARCH")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def test_field_mapping_covers_every_canonical_field_and_stays_zero_count():
    mapping = load_json(ROOT / "DECISION_OUTCOME_FIELD_MAPPING.json")
    assert mapping["frozen_gate"]["verified_eligible_decisions_across_all_sources"] == 0
    assert mapping["frozen_gate"]["verified_eligible_ventures_across_all_sources"] == 0
    assert mapping["sources"]
    for source_id, source in mapping["sources"].items():
        missing = [field for field in mapping["canonical_fields"]
                   if field not in source["field_mapping"]]
        assert not missing, f"{source_id} missing canonical fields: {missing}"
        assert source["verified_eligible_decisions"] == 0
        assert source["verified_eligible_ventures"] == 0


def test_causee_mapping_is_integrated_with_schema_audit_and_registry_alias():
    mapping = load_json(ROOT / "DECISION_OUTCOME_FIELD_MAPPING.json")
    registry = load_json(ROOT / "REAL_WORLD_EVIDENCE_REGISTRY.json")
    audit_path = ROOT / "CAUSEE_PUBLIC_SCHEMA_AUDIT.json"
    actual_sha = hashlib.sha256(audit_path.read_bytes()).hexdigest()
    causee = mapping["sources"]["causee_qut_2012"]
    assert causee["schema_audit"]["sha256"] == actual_sha
    assert causee["technical_action_outcome_linkage_not_qualifying"]["unique_timed_nascent_venture_action_instances"] > 500
    assert causee["verified_eligible_decisions"] == 0
    ids = registry_source_ids(str(ROOT / "REAL_WORLD_EVIDENCE_REGISTRY.json"))
    assert "causee-qut-2012" in ids
    assert "causee_qut_2012" in ids
    registry_causee = next(row for row in registry["sources"] if row["source_id"] == "causee-qut-2012")
    assert "causee_qut_2012" in registry_causee["source_id_aliases"]


def test_access_matrix_and_registry_do_not_overclaim_qualification():
    matrix = load_json(ROOT / "REAL_WORLD_ACCESS_LICENSE_MATRIX.json")
    registry = load_json(ROOT / "REAL_WORLD_EVIDENCE_REGISTRY.json")
    assert matrix["overall"]["verified_eligible_decisions_toward_frozen_gate"] == 0
    assert matrix["overall"]["any_source_currently_counts"] is False
    assert registry["audit_result"]["any_source_currently_counts_toward_frozen_gate"] is False
    assert registry["audit_result"]["verified_eligible_decisions_across_all_sources"] == 0
