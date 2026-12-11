"""AEAN model configuration.

Presets select AEAN's local Kimi-K3-inspired compact backbone, plus a tiny
configuration for CPU smoke tests. They do not load Moonshot model weights.
Final dims for the real model must come from an isoFLOP sweep; the numbers
here are the design-doc starting point.
"""

from dataclasses import dataclass


@dataclass
class AEANConfig:
    # --- vocabulary / embeddings ---
    vocab_size: int = 80_000
    d_model: int = 2048

    # --- depth ---
    n_layers: int = 28            # layer 0 is dense; layers 1..n-1 are LatentMoE
    n_dense_layers: int = 1

    # --- attention mix (~3 KDA : 1 Gated-MLA) ---
    n_heads: int = 16
    head_dim: int = 128
    mla_period: int = 4           # layers where (idx % mla_period == mla_period-1) use GatedMLA
    kv_latent_dim: int = 512      # MLA KV compression rank
    kda_decay_floor: float = 0.9  # per-token decay gate lower bound
    kda_chunk_size: int = 64      # 0 = recurrent reference; >0 = UT-transform chunks

    # --- AttnRes (attention residuals across depth) ---
    attn_res_dim: int = 64        # compression rank for depth attention

    # --- LatentMoE ---
    latent_moe_dim: int = 1024
    n_experts: int = 64
    top_k: int = 6
    n_shared: int = 1
    expert_hidden: int = 320
    moe_aux_loss_coef: float = 0.01
    dense_ffn_hidden: int = 5632  # first dense layer FFN width

    # --- EFM-specific ---
    n_beliefs: int = 16           # explicit belief distributions over key unknowns
    n_death_modes: int = 10        # failure-manifold classes
    n_action_types: int = 11      # see actions.py
    n_action_params: int = 4      # continuous params per action
    wm_state_fields: int = 19     # world-model head: fields predicted in parallel
    wm_bins: int = 16             # quantization bins per field (env layout)
    n_wm_heads: int = 4           # ensemble size: head disagreement = epistemic

    # --- runtime ---
    max_seq_len: int = 131_072    # 128K design target; tests use far less
    rms_eps: float = 1e-6
    rope_theta: float = 10_000.0
    # Appended for compatibility with older positional constructors/checkpoints.
    backbone_architecture: str = 'kimi_k3_compact'

    # --- K3 parity options (opt-in; defaults reproduce the legacy compact
    # model bit-for-bit, so existing checkpoints keep loading) ---
    # KDA: short causal conv on q/k/v (K3 kernel size 4); 0 disables.
    kda_conv_size: int = 0
    # KDA: per-channel decay gate (K3 full-rank gate) instead of one scalar
    # decay per head.
    kda_full_rank_gate: bool = False
    # KDA gate parameterisation: 'sigmoid' uses kda_decay_floor in [0,1];
    # 'log' uses alpha = exp(g) with g clamped to [kda_log_gate_lb, 0]
    # (K3 gate_lower_bound = -5.0).
    kda_gate_space: str = 'sigmoid'
    kda_log_gate_lb: float = -5.0
    # MLA: q low-rank compression (K3 q_lora_rank=1536); 0 = direct projection.
    mla_q_lora_rank: int = 0
    # MLA: per-head qk width split into NoPE + RoPE parts
    # (K3: 128 nope + 64 rope). 0 = legacy full-dim RoPE.
    qk_nope_dim: int = 0
    qk_rope_dim: int = 0
    # MLA: value head width (K3 v_head_dim=128); 0 = same as head_dim.
    v_head_dim: int = 0
    # MoE routing: 'softmax' (legacy) or 'sigmoid' (K3 sigmoid router).
    moe_router_act: str = 'softmax'
    # DeepSeek/K3 grouped top-k: experts partitioned into moe_group_topk
    # groups, only the best moe_topk_group groups may supply experts.
    moe_group_topk: int = 0
    moe_topk_group: int = 0
    # Renormalise selected expert weights (K3 moe_renormalize=true).
    moe_renormalize: bool = True
    # Global scale on routed weights (K3 routed_scaling_factor).
    routed_scaling: float = 1.0
    # RMSNorm on the latent before routing (K3 latent_moe_use_norm).
    latent_moe_norm: bool = False
    # Auxiliary-loss-free balancing: keep the router_bias update, drop the
    # Switch aux-loss term entirely (K3 topk_method=noaux_tc).
    moe_aux_free: bool = False
    # AttnRes: pool previous block outputs into blocks of this many layers
    # (K3 attn_res_block_size=12); 0 = attend over every previous layer.
    attn_res_block: int = 0
    # Untied LM head (K3 tie_word_embeddings=false); legacy default ties.
    untied_lm_head: bool = False
    # Optional modality encoders (image/audio/video -> backbone tokens).
    # Off by default: no parameters exist unless enabled.
    media_encoders: bool = False
    media_patch: int = 8
    media_tokens: int = 4
    # Path to a filtered MoonViT-V2 safetensors file (see
    # scripts/download_moonvit.py); None = small local stand-in encoders.
    moonvit_path: str | None = None

    # --- Extracted K3 details (k3_tech_report.pdf, §2) ---
    # SiTU-GLU exact form (Eq.12): [b1*tanh(Wg x/b1) * sigmoid(Wg x)] *
    # [b2*tanh(Wu x/b2)], b1=4, b2=25. 'legacy' keeps the learnable
    # per-channel gate temperature.
    glu_act: str = 'legacy'
    situ_beta1: float = 4.0
    situ_beta2: float = 25.0
    # Quantile Balancing (Eq.13-14): per-batch bias = -(q+1)-th margin
    # quantile, recentered; replaces the incremental bias nudge.
    moe_qb: bool = False
    # Shared experts at full model width on x (Eq.11: E_shared: R^d->R^d),
    # instead of inside the latent space.
    shared_full_width: bool = False
    # AttnRes mode: 'add' = x + attention context (legacy); 'k3' = learned
    # pseudo-query, sources = embedding + block sums + current partial,
    # retrieved mixture replaces the residual stream (Eq.8-10).
    attn_res_mode: str = 'add'
    # KDA decay gate projection: 0 = full Linear; >0 = low-rank W_up W_down
    # plus per-head bias b_alpha (K3 Eq.2).
    kda_alpha_rank: int = 0
    # KDA: per-head log-scale A for the lower-bounded sigmoid decay
    # (K3 Eq.5: g = g_min * sigmoid(e^A z)); used when gate_space='log'.
    # KDA: head-wise RMSNorm on the recurrent output inside the output
    # gate (K3 Eq.6).
    kda_out_norm: bool = False
    # KDA: L2-normalize q as well as k (K3 Eq.2 normalizes both).
    kda_l2q: bool = False
    # MLA: NoPE on all MLA layers -- K3 applies NO positional encoding to
    # its global layers (§2.1.2); KDA layers carry the position signal.
    mla_full_nope: bool = False
    # K3 places an extra Gated MLA as the final backbone layer.
    final_mla: bool = False
    # Muon: orthogonalize per-head blocks of attention q/k/v projections
    # separately (K3 §2.5 Per-Head Muon); consumed by MuonClip.
    per_head_muon: bool = False

    # --- non-K3 backbone: pretrained HF model (backbone_architecture !=
    # 'kimi_k3_compact'). These fields describe the external backbone;
    # the K3-specific fields above are inert for it. ---
    n_kv_heads: int = 0            # GQA key/value heads (0 = same as n_heads)
    ffn_hidden: int = 0            # SwiGLU intermediate size
    hf_model_id: str | None = None  # e.g. 'Nanbeige/Nanbeige4.1-3B'
    hf_local_dir: str | None = None # local snapshot dir; weights are never auto-downloaded


def aean_3b() -> AEANConfig:
    """AEAN-Growth: the ~3B-total / ~0.8B-active K3-mini configuration."""
    return AEANConfig()


def aean_seed() -> AEANConfig:
    """AEAN-Seed ~1.5B: edge/screening tier. Same architecture, shallower
    and narrower, fewer experts."""
    return AEANConfig(
        d_model=1536, n_layers=20, n_heads=12, head_dim=128,
        kv_latent_dim=384, attn_res_dim=48,
        latent_moe_dim=768, n_experts=48, top_k=4, expert_hidden=256,
        dense_ffn_hidden=4224, n_beliefs=16, n_death_modes=10)


def aean_scale() -> AEANConfig:
    """AEAN-Scale ~30B MoE: deep planning tier. Wider, deeper, more experts."""
    return AEANConfig(
        d_model=3072, n_layers=44, n_heads=24, head_dim=128,
        kv_latent_dim=768, attn_res_dim=96,
        latent_moe_dim=1536, n_experts=160, top_k=8, expert_hidden=512,
        dense_ffn_hidden=8448, n_beliefs=32, n_death_modes=10)


def aean_mid() -> AEANConfig:
    """~10M midpoint for the scale-fidelity curve: does the world model's
    action-ranking correlation grow with capacity? Measured, not assumed."""
    return AEANConfig(
        vocab_size=1024,
        d_model=256,
        n_layers=12,
        n_heads=8,
        head_dim=32,
        mla_period=4,
        kv_latent_dim=96,
        attn_res_dim=32,
        latent_moe_dim=128,
        n_experts=24,
        top_k=4,
        n_shared=1,
        expert_hidden=64,
        dense_ffn_hidden=704,
        n_beliefs=8,
        n_death_modes=10,
        max_seq_len=1024,
    )


def aean_tiny() -> AEANConfig:
    """Tiny config that exercises every code path on CPU in seconds."""
    return AEANConfig(
        vocab_size=512,
        d_model=128,
        n_layers=8,
        n_heads=4,
        head_dim=32,
        mla_period=4,
        kv_latent_dim=48,
        attn_res_dim=16,
        latent_moe_dim=64,
        n_experts=16,
        top_k=4,
        n_shared=1,
        expert_hidden=40,
        dense_ffn_hidden=352,
        n_beliefs=6,
        n_death_modes=10,
        max_seq_len=1024,
    )


def nanbeige4_1() -> AEANConfig:
    """Nanbeige4.1-3B pretrained backbone (LlamaForCausalLM).

    Dims pinned from the published config.json (Nov 2025): GQA 20q/4kv,
    32 layers, SwiGLU 10496, vocab 166144, untied head, rope_theta 7e7.
    Weights live in a local HF snapshot dir (`data/nanbeige4_1/`); they
    are never auto-downloaded. K3-specific fields are inert here."""
    return AEANConfig(
        vocab_size=166_144, d_model=2560,
        n_layers=32, n_heads=20, n_kv_heads=4, head_dim=128,
        ffn_hidden=10_496, rms_eps=1e-5, rope_theta=70_000_000.0,
        max_seq_len=262_144, untied_lm_head=True,
        backbone_architecture='nanbeige4_1',
        hf_model_id='Nanbeige/Nanbeige4.1-3B',
        hf_local_dir='data/nanbeige4_1')


def kimi_k3_compact(preset: str = 'tiny') -> AEANConfig:
    """Select the local K3-style architecture. Tiny is the CPU-safe default.

    Larger presets describe dimensions; constructing them allocates weights.
    Existing aean_* factories and checkpoint layouts remain supported.

    The K3-style preset enables the production components it names:
    SiTU-GLU activation and aux-loss-free quantile balancing. The raw
    aean_* factories keep their legacy defaults for comparison.
    """
    import dataclasses
    presets={'tiny':aean_tiny,'mid':aean_mid,'seed':aean_seed,'growth':aean_3b,'scale':aean_scale}
    if preset not in presets:raise ValueError('preset must be tiny, mid, seed, growth or scale')
    return dataclasses.replace(
        presets[preset](), glu_act='situ',
        moe_qb=True, moe_router_act='sigmoid',
        moe_aux_free=True, attn_res_mode='k3',
        # K3-style detail options named in the audit — were present
        # but disabled; the compact preset now selects them all
        kda_full_rank_gate=True, kda_conv_size=4, kda_l2q=True,
        kda_out_norm=True, mla_full_nope=True,
        shared_full_width=True, per_head_muon=True)


# --- quarantine-v1: design-target presets that cannot run on this host ---

_QUARANTINE_REASON = (
    "a declared design target with no training path, no corpus and no "
    "met entry gate (owner brief: >=500 real dated decisions across "
    ">=20 ventures before any larger model). Spec/parameter accounting "
    "on torch.device('meta') is unaffected; override on capable "
    "hardware with AEAN_ALLOW_UNBUILDABLE=1")


def _quarantined_k3() -> dict:
    """name -> config for every K3 preset that cannot be instantiated
    here. Includes both the raw factories and the kimi_k3_compact
    variants — an agent selecting a preset hits either path."""
    return {
        "aean_seed": aean_seed(),
        "aean_3b/growth": aean_3b(),
        "aean_scale": aean_scale(),
        "kimi_k3_compact:seed": kimi_k3_compact("seed"),
        "kimi_k3_compact:growth": kimi_k3_compact("growth"),
        "kimi_k3_compact:scale": kimi_k3_compact("scale"),
    }


def quarantined_preset(cfg) -> "str | None":
    """Quarantined design-target name if cfg is one, else None.
    Detection is exact dataclass equality against the factory outputs —
    a hand-rolled oversized config is a different (smaller) hazard, not
    caught here."""
    if isinstance(cfg, AEANConfig):
        for name, q in _quarantined_k3().items():
            if cfg == q:
                return name
    return None


def assert_instantiable(cfg) -> None:
    """Refuse REAL weight allocation on quarantined presets. Meta-device
    construction (spec/param accounting) and AEAN_ALLOW_UNBUILDABLE=1
    are the declared exemptions."""
    name = quarantined_preset(cfg)
    if name is None:
        return
    import os
    if os.environ.get("AEAN_ALLOW_UNBUILDABLE") == "1":
        return
    import torch
    if torch.empty(0).device.type == "meta":
        return
    raise RuntimeError(f"preset {name!r} is {_QUARANTINE_REASON}")
