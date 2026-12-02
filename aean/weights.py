"""Checkpoint I/O for AEAN's own weights, and a stub for external models.

save_checkpoint/load_checkpoint store the config + flat state dict -- the
same layout training/pipeline.py already uses, exposed from the package.

ExternalK3Provider is an honest stub: AEAN cannot host Moonshot's 2.8T
weights, so "real K3 capability" can only arrive through an operator-
configured inference endpoint. Without AEAN_K3_ENDPOINT set it refuses --
it never fabricates a response and never falls back to the local model.
"""

import json
import os
import urllib.request

import torch

_MAX_RESPONSE = 16 * 1024 * 1024


def save_checkpoint(model, path: str, meta: dict | None = None):
    torch.save({"cfg": vars(model.cfg), "state": model.state_dict(),
                "meta": dict(meta or {})}, path)
    return path


def trusted_torch_load(path: str, map_location: str = "cpu"):
    """torch.load restricted to tensors + primitive containers
    (weights_only=True). Repository checkpoints are plain dicts of
    tensors and config primitives, so this covers them; anything else
    needs an explicit untrusted load by the caller."""
    return torch.load(path, map_location=map_location, weights_only=True)


def load_checkpoint(path: str, model=None, map_location: str = "cpu",
                    allow_untrusted: bool = False):
    """Return (model, meta). If `model` is None a fresh AEANModel is built
    from the stored config; otherwise weights load into the given model.

    Loads through the safe weights_only path by default. Pass
    allow_untrusted=True ONLY for checkpoints you produced and trust --
    an untrusted load runs unrestricted pickle code."""
    try:
        ckpt = trusted_torch_load(path, map_location)
    except Exception:
        if not allow_untrusted:
            raise RuntimeError(
                f"{path} failed the safe weights_only load; rerun with "
                "allow_untrusted=True only if this checkpoint is one "
                "you produced and trust")
        ckpt = torch.load(path, map_location=map_location,
                          weights_only=False)
    if model is None:
        from .config import AEANConfig
        from .model import build_model
        model = build_model(AEANConfig(**ckpt["cfg"]))
    model.load_state_dict(ckpt["state"])
    return model, ckpt.get("meta", {})


class ExternalK3Provider:
    """POSTs chat-completion requests to an operator-configured endpoint.

    env vars: AEAN_K3_ENDPOINT (required), AEAN_K3_KEY (optional bearer).
    This is a thin client -- no weights, no auth discovery, no retries.
    """

    def __init__(self, endpoint: str | None = None,
                 api_key: str | None = None, timeout: float = 60.0,
                 model: str | None = None):
        self.endpoint = endpoint or os.environ.get("AEAN_K3_ENDPOINT")
        self.api_key = api_key or os.environ.get("AEAN_K3_KEY")
        self.timeout = timeout
        # e.g. 'kimi-k3.1-pro' when the operator's endpoint supports it;
        # the model name is passed through, never validated locally.
        self.model = model or os.environ.get("AEAN_K3_MODEL", "kimi-k3")

    def available(self) -> bool:
        return bool(self.endpoint)

    def generate(self, prompt: str, max_tokens: int = 256,
                 effort: str | None = None) -> dict:
        if not self.endpoint:
            raise RuntimeError(
                "no external K3 endpoint configured; set AEAN_K3_ENDPOINT "
                "(operator approval required -- this sends data off-box)")
        body = json.dumps({"model": self.model, "max_tokens": max_tokens,
                           **({"effort": effort} if effort else {}),
                           "messages": [{"role": "user",
                                         "content": prompt}]}).encode()
        req = urllib.request.Request(
            self.endpoint, data=body,
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {self.api_key}"}
                        if self.api_key else {})})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = r.read(_MAX_RESPONSE + 1)
        if len(data) > _MAX_RESPONSE:
            raise ValueError("endpoint response exceeds the size bound")
        return json.loads(data)
