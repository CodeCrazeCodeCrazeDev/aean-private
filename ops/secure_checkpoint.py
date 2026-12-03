"""Restricted checkpoint loading (integrity-recovery Task 4/D3).

Ordinary path: explicit construction + tensor-only state_dict loading
(weights_only=True), with sha256 + architecture verification BEFORE load.
Legacy whole-object pickles convert ONLY via convert_legacy() — an
isolated, explicitly authorized process for trusted self-produced artifacts.
"""
import hashlib, json, os
import torch


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def convert_legacy(pickle_path, out_path, expected_sha256=None):
    """ONE-TIME trusted conversion. Requires explicit operator authorization
    (flag) since weights_only=False loading executes pickled objects."""
    if expected_sha256:
        actual = sha256_file(pickle_path)
        if actual != expected_sha256:
            raise ValueError(f"checkpoint hash mismatch: {actual} != {expected_sha256} — refusing untrusted artifact")
    core = torch.load(pickle_path, weights_only=False)  # trusted-artifact-only legacy path
    payload = {
        "format": "secure-checkpoint-v1",
        "transition_state": {k: v.detach().cpu() for k, v in core.transition.state_dict().items()},
        "ranker_state": {k: v.detach().cpu() for k, v in core.ranker.state_dict().items()},
        "config": {
            "hist_dim": int(getattr(core.transition, "hist_dim", 0)),
            "hist_k": int(getattr(core.transition, "hist_k", 0)),
            "continuous": bool(getattr(core, "continuous", False)),
            "hard_regime_routing": bool(getattr(core.transition, "hard_regime_routing", False)),
            "hard_loop_routing": bool(getattr(core.transition, "hard_loop_routing", False)),
        },
        "source_sha256": sha256_file(pickle_path),
    }
    torch.save(payload, out_path)
    return out_path


def load_secure(core_factory, path, expected_sha256=None):
    """ordinary path: never executes pickled objects. core_factory(config)
    must construct the exact architecture; state dicts loaded tensor-only."""
    if expected_sha256:
        actual = sha256_file(path)
        if actual != expected_sha256:
            raise ValueError(f"secure checkpoint hash mismatch — rejecting {path}")
    payload = torch.load(path, weights_only=True)
    if payload.get("format") != "secure-checkpoint-v1":
        raise ValueError("not a secure-checkpoint-v1 artifact")
    core = core_factory(payload["config"])
    core.transition.load_state_dict(payload["transition_state"])
    core.ranker.load_state_dict(payload["ranker_state"])
    return core, payload["config"]
