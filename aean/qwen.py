"""AEAN on a pretrained Qwen3.5-2B backbone (designated HF backbone).

`AEANModel` subclasses the local K3-inspired backbone; the pretrained
routes wrap a HuggingFace checkpoint for hidden states and attach the
same EFM heads (belief / action / value / regret / calibration / death /
world-model / reward) on top of d_model=2048. `AEANHFModel` here
subclasses the nanbeige route's model — only the backbone module and
the arch spec differ.

Qwen3.5-2B is a multimodal `Qwen3_5ForConditionalGeneration`: a hybrid
text stack (Gated-DeltaNet linear attention : full attention = 3:1)
plus a vision tower AEAN does not exercise yet. transformers >=5.x
loads it natively — `trust_remote_code` is NOT used.

Weights are never auto-downloaded: `weights_status()` reports what is
on disk and the wrapper fails closed until a local snapshot exists.
"""

from __future__ import annotations

import json
import os

import torch
import torch.nn as nn

from . import nanbeige as _nb

ARCHITECTURE = 'qwen3_5_2b'
HF_MODEL_ID = 'Qwen/Qwen3.5-2B'

# Pinned from the published config.json (Qwen/Qwen3.5-2B, sha 15852e8).
# Nested dicts are checked recursively — only listed keys pin.
EXPECTED_CONFIG = {
    'architectures': ['Qwen3_5ForConditionalGeneration'],
    'model_type': 'qwen3_5',
    'image_token_id': 248056,
    'video_token_id': 248057,
    'vision_start_token_id': 248053,
    'vision_end_token_id': 248054,
    'text_config': {
        'hidden_size': 2048,
        'num_hidden_layers': 24,
        'num_attention_heads': 8,
        'num_key_value_heads': 2,
        'head_dim': 256,
        'intermediate_size': 6144,
        'vocab_size': 248320,
        'hidden_act': 'silu',
        'rms_norm_eps': 1e-06,
        'max_position_embeddings': 262144,
        'tie_word_embeddings': True,
        'eos_token_id': 248044,
        'full_attention_interval': 4,
        'linear_key_head_dim': 128,
        'linear_num_key_heads': 16,
        'linear_num_value_heads': 16,
        'linear_value_head_dim': 128,
        'linear_conv_kernel_dim': 4,
        'rope_parameters': {'rope_theta': 10000000},
    },
    'vision_config': {
        'model_type': 'qwen3_5',
        'hidden_size': 1024,
        'depth': 24,
    },
}


def backbone_spec(cfg) -> dict:
    """Validate/describe the qwen3_5_2b arch — no weight allocation."""
    if getattr(cfg, 'backbone_architecture', None) != ARCHITECTURE:
        raise ValueError(f'supported external backbone: {ARCHITECTURE}')
    for name in ('vocab_size', 'd_model', 'n_layers', 'n_heads',
                 'n_kv_heads', 'head_dim', 'ffn_hidden', 'max_seq_len'):
        v = getattr(cfg, name, 0)
        if isinstance(v, bool) or not isinstance(v, int) or v < 1:
            raise ValueError(f'{name} must be a positive integer')
    for name in ('rms_eps', 'rope_theta'):
        v = getattr(cfg, name)
        if not isinstance(v, (int, float)) or v <= 0:
            raise ValueError(f'{name} must be positive')
    if not cfg.hf_model_id:
        raise ValueError('hf_model_id is required for an HF backbone')
    return {
        'architecture': ARCHITECTURE,
        'hf_model_id': cfg.hf_model_id,
        'vocab_size': cfg.vocab_size, 'd_model': cfg.d_model,
        'n_layers': cfg.n_layers, 'n_heads': cfg.n_heads,
        'n_kv_heads': cfg.n_kv_heads, 'head_dim': cfg.head_dim,
        'ffn_hidden': cfg.ffn_hidden, 'max_seq_len': cfg.max_seq_len,
        'transformers': 'Qwen3_5ForConditionalGeneration (native, no '
                        'remote code; vision tower reachable via '
                        'pixel_values/mm kwargs — AEAN heads are '
                        'modality-agnostic, vision-conditioned '
                        'decisions unmeasured)',
    }


def _drift(expected: dict, got: dict, prefix: str,
           errors: list) -> None:
    for key, want in expected.items():
        sub = got.get(key) if isinstance(got, dict) else None
        path = f'{prefix}.{key}' if prefix else key
        if isinstance(want, dict):
            if not isinstance(sub, dict):
                errors.append(f'config.{path}: expected object, '
                              f'got {sub!r}')
            else:
                _drift(want, sub, path, errors)
        elif sub != want:
            errors.append(f'config.{path}: expected {want!r}, '
                          f'got {sub!r}')


def verify_config_file(path: str) -> list[str]:
    """Fail-closed check: a snapshot's config.json must match the pinned
    Qwen3.5-2B constants (nested text/vision sections included).
    Returns a list of drift strings ([] = ok)."""
    errors: list = []
    try:
        data = json.loads(open(path, encoding='utf-8').read())
    except (OSError, json.JSONDecodeError) as exc:
        return [f'config unreadable: {exc}']
    _drift(EXPECTED_CONFIG, data, '', errors)
    return errors


def weights_status(cfg) -> dict:
    """Honest on-disk status — never downloads."""
    d = getattr(cfg, 'hf_local_dir', None)
    if not d or not os.path.isdir(d):
        return {'status': 'missing', 'dir': d, 'weights_bytes': 0,
                'config_drift': [], 'tokenizer_present': False}
    drift = verify_config_file(os.path.join(d, 'config.json')) \
        if os.path.isfile(os.path.join(d, 'config.json')) else \
        ['config.json missing']
    total = 0
    for f in os.listdir(d):
        if f.endswith(('.safetensors', '.bin')):
            total += os.path.getsize(os.path.join(d, f))
    tok = os.path.isfile(os.path.join(d, 'tokenizer_config.json')) or \
        os.path.isfile(os.path.join(d, 'tokenizer.json'))
    return {'status': 'present' if total > 0 and not drift else
            ('incomplete' if total > 0 else 'missing'),
            'dir': d, 'weights_bytes': total,
            'config_drift': drift, 'tokenizer_present': tok}


def load_tokenizer(cfg):
    """Qwen's BPE tokenizer (vocab 248320) from the local snapshot —
    built from vocab.json/merges.txt (the repo ships no tokenizer.json).
    Never downloads."""
    d = getattr(cfg, 'hf_local_dir', None)
    if not d or not os.path.isdir(d) or not os.path.isfile(
            os.path.join(d, 'tokenizer_config.json')):
        raise FileNotFoundError(
            f'Qwen tokenizer files not present at {d}; fetch the '
            'snapshot explicitly — this helper never auto-downloads')
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(d, trust_remote_code=False)


class HFTokenizerAdapter(_nb.HFTokenizerAdapter):
    """ByteBPE-compatible surface over the Qwen HF tokenizer — same
    contract as the nanbeige adapter. Raw ids >= vocab_size are out of
    range for the pretrained embedding; structured ids go through the
    base class's encode_structured/decode_structured marker path."""

    def fingerprint(self):
        """Checkpoint meta marker — the tokenizer lives in the snapshot."""
        return ARCHITECTURE


def load_pipeline_tokenizer(cfg) -> HFTokenizerAdapter:
    """The tokenizer the training pipeline consumes (cfg.vocab_size-aware)."""
    return HFTokenizerAdapter(load_tokenizer(cfg), cfg.vocab_size)


class Qwen35Backbone(nn.Module):
    """HF Qwen3_5ForConditionalGeneration as AEAN's hidden-state producer.

    The HF model is loaded from a local snapshot dir only — absent
    weights raise at load(), never silently substitute a random init.
    Text-only forward: the vision tower stays idle.
    """

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.hf = None  # populated by load()

    @property
    def d_model(self) -> int:
        return self.cfg.d_model

    def load(self, torch_dtype=torch.float32):
        """Load pretrained weights from cfg.hf_local_dir. Fail-closed."""
        st = weights_status(self.cfg)
        if st['status'] != 'present':
            raise FileNotFoundError(
                f'Qwen3.5-2B weights not present at '
                f'{st["dir"]} (status={st["status"]}, '
                f'drift={st["config_drift"]}); download the snapshot '
                f'explicitly — this wrapper never auto-downloads')
        from transformers import Qwen3_5ForConditionalGeneration
        self.hf = Qwen3_5ForConditionalGeneration.from_pretrained(
            self.cfg.hf_local_dir, torch_dtype=torch_dtype,
            trust_remote_code=False)
        text_cfg = getattr(self.hf.config, 'text_config', None)
        if text_cfg is not None:
            text_cfg.use_cache = False
        return self

    def forward(self, input_ids: torch.Tensor,
                attention_mask: torch.Tensor | None = None,
                **kw) -> torch.Tensor:
        if self.hf is None:
            raise RuntimeError('load() must be called first — weights '
                               'are never auto-downloaded')
        # **kw passes vision inputs straight through to the VLM:
        # pixel_values/image_grid_thw/mm_token_type_ids (and the video
        # twins) reach Qwen3_5ForConditionalGeneration unchanged.
        out = self.hf(input_ids=input_ids,
                      attention_mask=attention_mask,
                      output_hidden_states=True, **kw)
        return out.hidden_states[-1]

    def backbone_info(self) -> dict:
        info = backbone_spec(self.cfg)
        info['weights'] = weights_status(self.cfg)
        info['total_model_parameters'] = (
            sum(p.numel() for p in self.hf.parameters())
            if self.hf is not None else None)
        return info


class AEANHFModel(_nb.AEANHFModel):
    """AEAN = pretrained Qwen3.5-2B backbone + AEAN's decision heads.

    Same head surface as the nanbeige route (d_model=2048 inputs) —
    the shared `_init_efm_heads` keeps head names/shapes identical.
    LM head is the pretrained model's own (tied, vocab 248320)."""

    def __init__(self, cfg):
        nn.Module.__init__(self)
        backbone_spec(cfg)  # this module's spec — not the nanbeige one
        self.cfg = cfg
        self.backbone_net = Qwen35Backbone(cfg)
        self._init_efm_heads(cfg)
