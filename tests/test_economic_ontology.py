"""Ontology layer tests: artifact integrity, constraint validation
semantics, coverage screen behavior. The ontology is DECLARED structure
with measured validation status - these tests pin the machinery, not
the truth of the ontology itself."""
import json
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ontology.validate import (ONTOLOGY, check_constraints, constraint_report,
                               edge_coverage, IDX)

torch.set_num_threads(1)


def test_artifact_is_well_formed():
    assert ONTOLOGY["protocol_id"] == "economic-ontology-v1"
    fields = ONTOLOGY["field_definitions"]
    assert len(fields) == 19
    # every causal edge references declared fields
    for e in ONTOLOGY["causal_edges"]:
        assert e["parent"] in fields, e
        assert e["child"] in fields, e
    # every entity field reference exists
    for ent, spec in ONTOLOGY["entity_types"].items():
        for f in spec.get("fields", []):
            assert f in fields, (ent, f)
    # epistemic honesty: artifact declares its own status
    assert "DECLARED" in ONTOLOGY["epistemic_status"]


def test_month_temporal_identity_holds_on_clean_step():
    # a clean mid-episode step: month up exactly 1/24, equity flat
    t = [0.0] * 19
    t1 = [0.0] * 19
    t[9], t1[9] = 5 / 24, 6 / 24
    violations = check_constraints(t, t1)
    assert not any(v[0] == "month_increments" for v in violations)


def test_month_violation_detected():
    t = [0.0] * 19
    t1 = [0.0] * 19
    t[9], t1[9] = 5 / 24, 5 / 24      # clock frozen mid-episode: violation
    violations = check_constraints(t, t1)
    assert any(v[0] == "month_increments" for v in violations)


def test_equity_increase_detected():
    t = [0.0] * 19
    t1 = [0.0] * 19
    t[9], t1[9] = 5 / 24, 6 / 24
    t[11], t1[11] = 0.5, 0.6          # equity rose: impossible (dilution only)
    violations = check_constraints(t, t1)
    assert any(v[0] == "equity_monotone_nonincreasing" for v in violations)


def test_bounds_violation_detected():
    t = [0.0] * 19
    t1 = [0.0] * 19
    t[9], t1[9] = 5 / 24, 6 / 24
    t1[1] = 1.5                        # product_quality 1.5 > 1 bound
    violations = check_constraints(t, t1)
    assert any(v[0] == "bounds" for v in violations)


def test_constraint_report_aggregates():
    pairs = []
    for i in range(10):
        t = [0.0] * 19
        t1 = [0.0] * 19
        t[9], t1[9] = i / 24, (i + 1) / 24
        pairs.append((t, 10, [0.0] * 4, 0.0, False, t1))
    rep = constraint_report(pairs)
    assert rep["transitions"] == 10
    assert rep["violation_counts"].get("month_increments", 0) == 0


def test_edge_coverage_screen_runs():
    # synthetic data where price strongly drives customer deltas
    import random
    rng = random.Random(0)
    pairs = []
    pi, ci = IDX["price"], IDX["customers"]
    for i in range(200):
        t = [rng.random() * 0.5 for _ in range(19)]
        t1 = list(t)
        t1[ci] = t[ci] - 0.3 * t[pi] + rng.gauss(0, 0.01)  # price anti-drives customers
        pairs.append((t, 0, [0.0] * 4, 0.0, False, t1))
    cov = edge_coverage(pairs)
    assert "per_child" in cov
    assert "customers" in cov["per_child"]
    # the injected price->customers effect should be detected as covered
    assert cov["per_child"]["customers"]["covered"] is True
