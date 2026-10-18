"""AEAN model configuration.

Presets follow the AEAN design document: a Kimi-K3-derived "K3-mini" backbone
(~3B total / ~0.8B active) plus a tiny config for CPU smoke tests.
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
