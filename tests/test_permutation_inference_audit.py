import json
import math

from scripts.permutation_inference_audit import (
    audit_artifact,
    exact_signflip_p,
)


def test_exact_signflip_known_small_case():
    out = exact_signflip_p([1.0, 1.0, 1.0])
    assert out["n_nonzero"] == 3
    assert out["assignments"] == 8
    assert out["extreme_assignments"] == 2
    assert out["exact_p"] == 0.25


def test_exact_signflip_zero_tie_is_explicit_not_significant():
    out = exact_signflip_p([0.0, 0.0])
    assert out["structural_zero_tie"] is True
    assert math.isnan(out["exact_p"])


def test_audit_artifact_reconstructs_labels_without_mutating_input(tmp_path):
    src = tmp_path / "artifact.json"
    payload = {
        "protocol": {"id": "toy-source"},
        "deltas": {
            "arm": {
                "table": {
                    "delta_mean": 0.2,
                    "n_paired_cells": 3,
                    "p_raw": 0.01,
                    "p_holm": 0.01,
                    "significant_win": True,
                    "significant_loss": False,
                    "per_seed_deltas": [0.2, 0.2, 0.2],
                }
            }
        },
    }
    before = json.dumps(payload, sort_keys=True)
    src.write_text(json.dumps(payload), encoding="utf-8")
    out = audit_artifact(str(src))
    assert src.read_text(encoding="utf-8") == json.dumps(payload)
    assert json.dumps(payload, sort_keys=True) == before
    cell = out["cells"][0]
    assert cell["exact"]["assignments"] == 8
    assert cell["exact_p_raw"] == 0.25
    # Exact inference is less significant than the toy normal value and
    # therefore correctly flips this deliberately borderline toy cell off.
    assert cell["normal_significant_win"] is True
    assert cell["exact_significant_win"] is False
    assert cell["significance_label_flip"] is True
