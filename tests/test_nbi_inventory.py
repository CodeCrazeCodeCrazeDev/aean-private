"""NBI inventory regression: committed checkpoints must stay
weights_only-loadable with finite tensors, and the measured inventory
artifact must record the two neural routes."""
import json
import os

import pytest
import torch


@pytest.mark.parametrize("path", ["data/ranker_v2.pt", "data/ranker_v3.pt"])
def test_ranker_checkpoint_integrity(path):
    ck = torch.load(path, map_location="cpu", weights_only=True)
    assert "ranker_state" in ck
    for name, t in ck["ranker_state"].items():
        assert torch.is_tensor(t), name
        if t.is_floating_point():
            assert torch.isfinite(t).all(), f"non-finite {name}"


@pytest.mark.skipif(not os.path.exists("data/nbi_inventory_v1.json"),
                    reason="inventory artifact not generated")
def test_inventory_artifact_records_routes():
    d = json.load(open("data/nbi_inventory_v1.json"))
    assert d["world_model"]["n_params"] > 0
    assert d["world_model"]["forward"]["median_ms"] > 0
    for r in d["checkpoints"]:
        assert r.get("non_finite", 1) == 0, r["path"]
        assert r.get("weights_only_ok") is True
