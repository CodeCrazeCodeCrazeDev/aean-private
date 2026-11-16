"""AEAN on a pretrained Nanbeige4.1-3B backbone (backbone replacement).

`AEANModel` subclasses the local K3-inspired backbone; the pretrained
route is the parallel `AEANHFModel`, which wraps a HuggingFace
LlamaForCausalLM for hidden states and attaches the same EFM heads
(belief / action / value / regret / calibration / death / world-model /
reward) on top of d_model=2560.

Weights are never auto-downloaded: `weights_status()` reports what is
on disk and the wrapper fails closed until a local snapshot exists.
`trust_remote_code=True` is NOT used — the config is standard
LlamaForCausalLM, so transformers loads it natively.
"""

from __future__ import annotations

import json
import os

import torch
import torch.nn as nn
import torch.nn.functional as F

ARCHITECTURE = 'nanbeige4_1'
HF_MODEL_ID = 'Nanbeige/Nanbeige4.1-3B'

# Pinned from the published config.json — verify() refuses a drifted file.
EXPECTED_CONFIG = {
    'architectures': ['LlamaForCausalLM'],
    'hidden_size': 2560,
    'num_hidden_layers': 32,
    'num_attention_heads': 20,
    'num_key_value_heads': 4,
    'head_dim': 128,
    'intermediate_size': 10496,
    'vocab_size': 166144,
    'hidden_act': 'silu',
    'rms_norm_eps': 1e-05,
    'rope_theta': 70000000.0,
    'max_position_embeddings': 262144,
    'tie_word_embeddings': False,
    'bos_token_id': 166100,
    'eos_token_id': 166101,
    'pad_token_id': 0,
}

WEIGHT_FILES = ('model.safetensors.index.json',)


def backbone_spec(cfg) -> dict:
    """Validate/describe the nanbeige4_1 arch — no weight allocation."""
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
        'transformers': 'LlamaForCausalLM (native, no remote code)',
    }


def verify_config_file(path: str) -> list[str]:
    """Fail-closed check: a snapshot's config.json must match the pinned
    Nanbeige4.1 constants. Returns a list of drift strings ([] = ok)."""
    errors = []
    try:
        data = json.loads(open(path, encoding='utf-8').read())
    except (OSError, json.JSONDecodeError) as exc:
        return [f'config unreadable: {exc}']
    for key, want in EXPECTED_CONFIG.items():
        got = data.get(key)
        if got != want:
            errors.append(f'config.{key}: expected {want!r}, got {got!r}')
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
    """Nanbeige's LlamaTokenizer (vocab 166144) from the local snapshot.
    use_fast=False per the model card; never downloads."""
    d = getattr(cfg, 'hf_local_dir', None)
    if not d or not os.path.isdir(d) or not os.path.isfile(
            os.path.join(d, 'tokenizer_config.json')):
        raise FileNotFoundError(
            f'Nanbeige tokenizer files not present at {d}; fetch the '
            'snapshot explicitly — this helper never auto-downloads')
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(d, use_fast=False,
                                         trust_remote_code=False)


class HFTokenizerAdapter:
    """ByteBPE-compatible surface over an HF backbone tokenizer — the
    shared base for every HF route (subclasses only override
    fingerprint()).

    The training pipeline calls tok.encode(text)->list[int],
    tok.decode(ids)->str, tok.vocab_size and the reserved-id properties
    action_token_start/belief_token_start. encode() uses
    add_special_tokens=False — corpus code supplies its own delimiters,
    matching ByteBPE semantics.

    IMPORTANT: the reserved-id properties exist for interface parity
    only — they are NOT valid input ids here. The pretrained embedding
    has exactly vocab_size rows, so raw ids >= vocab_size are out of
    range (`max_input_id` is the honest bound). Structured ids that must
    enter a sequence go through `encode_structured`/`decode_structured`,
    which translate them to sentinel marker TEXT — ordinary BPE ids the
    embedding accepts — instead of resizing the embedding.
    """

    # Sentinel marker text for structured ids — tokenizes as ordinary
    # text and decodes back verbatim (byte-level BPE is lossless on
    # strings), so structured ids share the pretrained vocab unmodified.
    # Corpus hygiene: a literal marker string in source text decodes to
    # a reserved id — keep these sentinels out of real corpora.
    ACTION_MARKER = '<' + '|aean_act_{:02d}|' + '>'
    BELIEF_MARKER = '<' + '|aean_bel_{:03d}|' + '>'
    MARKER_RE = '<' + r'\|aean_(act|bel)_(\d+)\|' + '>'

    def __init__(self, hf_tokenizer, vocab_size: int):
        from .tokenizer import N_ACTION_TOKENS
        self._n_action = N_ACTION_TOKENS
        self.tok = hf_tokenizer
        self.vocab_size = vocab_size

    @property
    def action_token_start(self) -> int:
        return self.vocab_size

    @property
    def belief_token_start(self) -> int:
        return self.vocab_size + self._n_action

    @property
    def max_input_id(self) -> int:
        """Largest id the pretrained embedding accepts (vocab_size - 1)."""
        return self.vocab_size - 1

    def encode(self, text: str) -> list:
        return self.tok.encode(text, add_special_tokens=False)

    def decode(self, ids: list) -> str:
        return self.tok.decode(list(ids))

    def marker_for(self, token_id: int) -> str | None:
        """Sentinel marker text for a reserved structured id, else None."""
        if self.action_token_start <= token_id < self.belief_token_start:
            return self.ACTION_MARKER.format(
                token_id - self.action_token_start)
        if token_id >= self.belief_token_start:
            return self.BELIEF_MARKER.format(
                token_id - self.belief_token_start)
        return None

    def encode_structured(self, ids) -> list:
        """Mixed id list -> valid input ids. Each reserved structured id
        (>= action_token_start) becomes its marker text encoded as
        ordinary BPE ids; real ids pass through. Anything else out of
        range raises — never silently clipped."""
        out = []
        for i in ids:
            m = self.marker_for(i)
            if m is None:
                if not 0 <= i <= self.max_input_id:
                    raise ValueError(
                        f'id {i} out of range: not a valid input id and '
                        'not a reserved structured id')
                out.append(i)
            else:
                out.extend(self.encode(m))
        return out

    def decode_structured(self, ids) -> list:
        """Inverse of encode_structured: decode to text, split on marker
        sentinels, re-encode each text span -> the original mixed id
        list. Exact round-trip for ids produced by encode()."""
        import re
        pat = re.compile(self.MARKER_RE)
        text = self.decode(ids)
        out, pos = [], 0
        for mt in pat.finditer(text):
            out.extend(self.encode(text[pos:mt.start()]))
            k = int(mt.group(2))
            out.append(self.action_token_start + k
                       if mt.group(1) == 'act'
                       else self.belief_token_start + k)
            pos = mt.end()
        out.extend(self.encode(text[pos:]))
        return out

    def fingerprint(self):
        """Checkpoint meta marker — the tokenizer lives in the snapshot."""
        return ARCHITECTURE


def load_pipeline_tokenizer(cfg) -> HFTokenizerAdapter:
    """The tokenizer the training pipeline consumes (cfg.vocab_size-aware)."""
    return HFTokenizerAdapter(load_tokenizer(cfg), cfg.vocab_size)


class NanbeigeBackbone(nn.Module):
    """HF LlamaForCausalLM as AEAN's hidden-state producer.

    The HF model is loaded from a local snapshot dir only — absent
    weights raise at load(), never silently substitute a random init.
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
                f'Nanbeige4.1-3B weights not present at '
                f'{st["dir"]} (status={st["status"]}, '
                f'drift={st["config_drift"]}); download the snapshot '
                f'explicitly — this wrapper never auto-downloads')
        from transformers import AutoModelForCausalLM
        self.hf = AutoModelForCausalLM.from_pretrained(
            self.cfg.hf_local_dir, torch_dtype=torch_dtype,
            trust_remote_code=False)
        self.hf.config.use_cache = False
        return self

    def forward(self, input_ids: torch.Tensor,
                attention_mask: torch.Tensor | None = None,
                **_) -> torch.Tensor:
        if self.hf is None:
            raise RuntimeError('load() must be called first — weights '
                               'are never auto-downloaded')
        out = self.hf(input_ids=input_ids,
                      attention_mask=attention_mask,
                      output_hidden_states=True)
        return out.hidden_states[-1]

    def backbone_info(self) -> dict:
        info = backbone_spec(self.cfg)
        info['weights'] = weights_status(self.cfg)
        info['total_model_parameters'] = (
            sum(p.numel() for p in self.hf.parameters())
            if self.hf is not None else None)
        return info


class AEANHFModel(nn.Module):
    """AEAN = pretrained Nanbeige backbone + AEAN's decision heads.

    Mirror of AEANModel's head surface (same names/shapes, d_model=2560
    inputs): downstream consumers that read heads keep working. LM head
    is the pretrained model's own (untied, vocab 166144)."""

    def __init__(self, cfg):
        super().__init__()
        backbone_spec(cfg)
        self.cfg = cfg
        self.backbone_net = NanbeigeBackbone(cfg)
        self._init_efm_heads(cfg)

    def _init_efm_heads(self, cfg):
        """The EFM head surface every HF-backbone route shares —
        subclasses (e.g. the qwen3_5_2b route) swap `backbone_net` and
        call this to keep identical head names/shapes."""
        d = cfg.d_model
        self.belief_head = nn.Linear(d, 2 * cfg.n_beliefs)
        self.action_head = nn.Linear(d, cfg.n_action_types)
        self.action_param_head = nn.Linear(
            d, cfg.n_action_types * cfg.n_action_params)
        self.value_head = nn.Linear(d, 1)
        self.regret_head = nn.Linear(d, 1)
        self.calibration_head = nn.Linear(d, 1)
        self.death_head = nn.Linear(d, cfg.n_death_modes)
        self.wm_head = nn.Linear(d, cfg.wm_state_fields * cfg.wm_bins)
        self.wm_ensemble_heads = nn.ModuleList(
            nn.Linear(d, cfg.wm_state_fields * cfg.wm_bins)
            for _ in range(max(0, cfg.n_wm_heads - 1)))
        self.reward_head = nn.Linear(d, 1)

    def load_pretrained(self, torch_dtype=torch.float32):
        self.backbone_net.load(torch_dtype=torch_dtype)
        # EFM heads are built fp32 — a bf16 backbone's hidden states
        # would then hit "mat1/mat2 dtype" errors on every head.
        self.to(dtype=torch_dtype)
        return self

    def forward(self, input_ids: torch.Tensor,
                attention_mask: torch.Tensor | None = None,
                **kw) -> dict:
        # **kw forwards to the backbone: ignored on text-only routes,
        # consumed by the qwen VLM route (pixel_values/image_grid_thw/
        # mm_token_type_ids ...).
        h = self.backbone_net(input_ids, attention_mask=attention_mask,
                              **kw)
        last = h[:, -1]
        n = self.cfg.n_beliefs
        beliefs_raw = self.belief_head(last)
        wm_logits = self.wm_head(last).view(
            -1, self.cfg.wm_state_fields, self.cfg.wm_bins)
        return {
            "logits": self.lm_head(h),                                  # (B,T,V)
            "last_hidden": last,                                        # (B,d)
            "belief_mean": beliefs_raw[..., :n],
            "belief_logvar": beliefs_raw[..., n:].clamp(-8, 8),
            "action_logits": self.action_head(last),                    # (B,A)
            "action_params": torch.sigmoid(
                self.action_param_head(last)).view(-1, *self._ap_shape()),
            "value": self.value_head(last).squeeze(-1),
            "regret": self.regret_head(last).squeeze(-1),
            "uncertainty": F.softplus(self.calibration_head(last)).squeeze(-1),
            "death_logits": self.death_head(last),                      # (B,K)
            "reward_pred": self.reward_head(last).squeeze(-1),
            "wm_logits": wm_logits,                                    # (B,F,bins)
            "wm_ensemble": torch.stack(
                [head(last) for head in self.wm_ensemble_heads], 1).view(
                    -1, max(0, self.cfg.n_wm_heads - 1),
                    self.cfg.wm_state_fields, self.cfg.wm_bins)
            if self.wm_ensemble_heads else None,
        }

    def _ap_shape(self):
        return (self.cfg.n_action_types, self.cfg.n_action_params)

    def generate(self, input_ids: torch.Tensor,
                 max_new_tokens: int = 16, temperature: float = 1.0,
                 eos_id: int | None = None, **_) -> torch.Tensor:
        """Delegated to the HF model's KV-cached generate — the K3
        BackboneCache path in aean.generate does not apply here."""
        hf = self.backbone_net.hf
        if hf is None:
            raise RuntimeError('load_pretrained() first')
        eos = eos_id
        if eos is None:
            # text-only checkpoints keep eos at top level; VLM configs
            # (qwen3_5_2b) nest it inside text_config
            eos = getattr(hf.config, 'eos_token_id', None)
            if eos is None:
                eos = getattr(getattr(hf.config, 'text_config', None),
                              'eos_token_id', None)
        return hf.generate(
            input_ids, max_new_tokens=max_new_tokens,
            do_sample=temperature > 0, temperature=max(temperature, 1e-6),
            eos_token_id=eos, **_)

    def act(self, input_ids: torch.Tensor,
            temperature: float = 1.0) -> dict:
        """Sample a structured action + read out beliefs/aux heads —
        same surface as AEANModel.act."""
        from .actions import ACTION_NAMES
        out = self.forward(input_ids)
        logits = out["action_logits"] / max(temperature, 1e-6)
        a = torch.distributions.Categorical(logits=logits).sample()
        return {
            "action": ACTION_NAMES[a.item()],
            "action_idx": a.item(),
            "params": out["action_params"][0, a.item()].tolist(),
            "value": out["value"].item(),
            "regret": out["regret"].item(),
            "uncertainty": out["uncertainty"].item(),
            "belief_mean": out["belief_mean"].tolist(),
            "death_probs": torch.softmax(out["death_logits"], -1).tolist(),
        }

    @property
    def lm_head(self):
        """The pretrained model's untied LM head (vocab 166144)."""
        if self.backbone_net.hf is None:
            raise RuntimeError('load_pretrained() first')
        return self.backbone_net.hf.lm_head

    def backbone(self, input_ids: torch.Tensor,
                 attention_mask: torch.Tensor | None = None
                 ) -> torch.Tensor:
        """Probe parity with AEANModel.backbone: (B,T,d) hidden states —
        the eval track's hidden-state forecast probe calls this."""
        return self.backbone_net(input_ids, attention_mask=attention_mask)

    def moe_aux_loss(self):
        return torch.zeros(())

    def backbone_info(self) -> dict:
        return self.backbone_net.backbone_info()

    def state_dict(self, *args, **kwargs):
        """AEAN checkpoints carry only the EFM heads — backbone weights
        live in the HF snapshot, never duplicated into .pt files."""
        return {k: v for k, v in super().state_dict(*args, **kwargs)
                .items() if not k.startswith("backbone_net.")}

    def load_state_dict(self, state_dict, strict=True):
        filtered = {k: v for k, v in state_dict.items()
                    if not k.startswith("backbone_net.")}
        return super().load_state_dict(filtered, strict=False)
