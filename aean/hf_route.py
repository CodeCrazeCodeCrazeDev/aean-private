"""Registry of pretrained-HF backbone routes.

`build_model` and the training pipeline dispatch on
`cfg.backbone_architecture` through this table. Every route keeps
weights in a local snapshot dir only — nothing auto-downloads. Adding
a pretrained backbone = one row here + a module exposing
`backbone_spec` / `weights_status` / `load_tokenizer` /
`load_pipeline_tokenizer` / `AEANHFModel` + a config factory.
"""

from __future__ import annotations

from importlib import import_module

# arch -> (config module, factory name, backbone module)
ROUTES = {
    "nanbeige4_1": ("aean.config", "nanbeige4_1", "aean.nanbeige"),
    "qwen3_5_2b": ("aean.config", "qwen3_5_2b", "aean.qwen"),
}


def is_hf_backbone(cfg) -> bool:
    """True when cfg selects a pretrained-HF backbone route."""
    return getattr(cfg, "backbone_architecture", None) in ROUTES


def module_for(arch: str):
    if arch not in ROUTES:
        raise ValueError(f"unsupported HF backbone_architecture: {arch}")
    return import_module(ROUTES[arch][2])


def config_for(arch: str):
    if arch not in ROUTES:
        raise ValueError(f"unsupported HF backbone_architecture: {arch}")
    return getattr(import_module(ROUTES[arch][0]), ROUTES[arch][1])()


def load_pipeline_tokenizer_for(cfg_or_hid):
    """HFTokenizerAdapter for a cfg, or for a checkpoint's
    `hf_tokenizer_id` marker (fingerprint == arch)."""
    cfg = config_for(cfg_or_hid) if isinstance(cfg_or_hid, str) \
        else cfg_or_hid
    return module_for(cfg.backbone_architecture).load_pipeline_tokenizer(cfg)
