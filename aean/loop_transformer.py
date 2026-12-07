"""AEAN Loop Transformer — reference implementation of the operator's
loop-transformer architecture diagram (10B-class sparse MoE, 2026-11-26).

Structure (stored layers, 1-indexed in the diagram):

    PRELUDE  L1..L26   run once      DSA sparse attention + MoE FFN
    LOOP     L27..L54  weights shared, block executed TWICE
    CODA     L55..L78  run once      same layer shape

78 stored layers -> 26 + 2*28 + 24 = 106 effective layer-passes per token.

Per-layer pieces:

  * DSA sparse attention in MLA shape: queries/keys per head split into a
    NoPE part and a 64-d RoPE part (single shared k_rope projection); keys
    and values are up-projected from a low-rank KV latent (kv_lora_rank).
    A lightweight indexer (indexer_heads x indexer_dim) scores every key
    position per query and selects the top-indexer_topk keys; attention
    runs over the selected positions only. The indexer is present on the
    first two prelude layers and then on every indexer_group-th layer;
    the following layers reuse the most recent indexer's selection.
  * MoE FFN: sigmoid-routed fine-grained experts, top-k routing plus
    always-on shared experts, aux-loss-free bias balancing.

Loop block, per token:

  pass 1: indexer ACTIVE on group-leading layers -> indices I; each layer's
          KV latents are written to BANK A. Output h1 is written back
          through a damped gate x1 = x0 + beta1 * (h1 - x0),
          beta1 = sigmoid(Linear(RMSNorm(x0))) — a per-token scalar.
  pass 2: NO indexer (pass-1 indices reused, zero re-index cost). Each
          layer runs two-bank sparse MLA: ONE softmax over BANK A (pass-1
          KV latents at the positions selected by I) and BANK B (pass-2
          fresh KV inside a causal sliding window of window_size tokens).
          Overlapping positions are read twice — once as their pass-1
          (global-context) and once as their pass-2 (refined)
          representation, exactly as diagrammed. Output h2 is written back
          through the second damp gate x2 = x1 + beta2 * (h2 - x1).

This is a local reference network: clarity over kernel efficiency. The
sparse gather is materialized densely, so the tiny preset is for CPU
shape/causality/invariant tests only. The 10B-class preset is a design
target — dims the diagram does not pin (d_model, q_lora_rank, expert
hidden widths, vocab) are documented design choices, and final values
must come from an isoFLOP sweep, exactly as for the K3 backbone. No
weights are downloaded; a fresh model starts randomly initialized.

Design interpretations (the diagram is ambiguous here — each is marked
in docs/LOOP_TRANSFORMER.md):

  * "the 3 following layers reuse its indices" is implemented per section:
    every non-leader layer reuses the most recent leader's indices.
  * BANK B's "last 128 tokens" is a per-query CAUSAL sliding window
    (positions t-127..t); a global tail window would leak future tokens.
  * The coda restarts the indexer cadence aligned to its own first layer,
    the same grouping the loop block uses internally.
"""

import math
from dataclasses import dataclass

import torch
import torch.nn as nn
import torch.nn.functional as F

from .attention import RMSNorm, rotary, rope_cache

ARCHITECTURE = 'loop_transformer'


@dataclass
class LoopTFConfig:
    # --- vocabulary / embeddings ---
    vocab_size: int = 131072
    d_model: int = 1536

    # --- depth (stored layers; loop layers are executed loop_passes times) ---
    prelude_layers: int = 26
    loop_layers: int = 28
    coda_layers: int = 24
    loop_passes: int = 2          # 2 = the diagrammed architecture; 1 = ablation only

    # --- research ablation knobs (defaults = the architecture as diagrammed) ---
    pass2_two_bank: bool = True   # False: pass 2 reads its own fresh KV at the
                                  # reused positions — no pass-1 bank, no window
    damp_gates: bool = True       # False: x1 = h1, x2 = h2 write-through
    indexer_aux: bool = False     # collect indexer distillation loss during training
    indexer_gate: bool = False    # gradient path through attention: selected
                                  # keys' logits get log_sigmoid(indexer score)
                                  # + log 2 (zero at a neutral score), so the
                                  # indexer trains from the main loss; top-k
                                  # selection stays discrete, no new params
    # --- donor borrows (default off; all modules always constructed so
    # state dicts and parameter counts are uniform across ablation arms) ---
    embed_norm: bool = False      # Inkling borrow: RMSNorm right after the token
                                  # embedding lookup — bounds logit magnitude at
                                  # init by construction (measured defect: CE ~116
                                  # through the tied head with library-default init)
    router_mode: str = 'bias_update'  # 'bias_update': heuristic share-error feedback
                                  # (balance_lr knob). 'quantile': Kimi-K3-style
                                  # quantile balancing [external] — the bias
                                  # correction is derived from the margin
                                  # distribution so each expert's expected load
                                  # targets equality; no balancing hyperparameter.
    mtp: bool = False             # GLM-5.3 borrow: multi-token-prediction auxiliary
                                  # head predicting token t+2 from final hidden at
                                  # t — denser training signal per step. Training-
                                  # signal part only; no speculative-decode machinery.
    mtp_weight: float = 0.1
    attnres_mode: str = 'k3'      # 'k3': learned fixed pseudo-query per depth
                                  # (input-independent after training — K3 form).
                                  # 'dca': input-DEpendent query q = W_q x per
                                  # token (DeepCrossAttention form [external]):
                                  # the read becomes content-selective. The two
                                  # modes discriminate whether substrate-v2's
                                  # attnres NEUTRAL was depth-mixing being useless
                                  # or input-independence being the wrong variant.
    attnres: bool = False         # Kimi-K3 borrow adapted to the loop: in pass 2,
                                  # each loop layer's input becomes a learned
                                  # softmax mixture over {current input, the SAME
                                  # layer's pass-1 output} — pass 2 reads pass-1
                                  # hidden states, complementing the two-bank KV
                                  # read path. Pseudo-query per loop depth, zero
                                  # init -> uniform mixture at start (documented
                                  # interpretation; K3 trains this from scratch).
    short_convs: bool = False     # Inkling borrow: causal depthwise kernel-4
                                  # convs on the branch outputs (attention/MoE)
                                  # and on the KV latent sequence. Interpretation:
                                  # Inkling convolves K/V projections in standard
                                  # attention; in MLA shape the latent IS the KV,
                                  # so the conv applies to c_kv.
    dca: bool = False             # DeepCrossAttention borrow (Heddes et al. 2025,
                                  # arXiv:2502.06785) [external], adapted: attention
                                  # query and KV-latent inputs are GRN-v3 mixtures
                                  # over bounded depth slots [embedding, middle-sum,
                                  # last-2 block deltas] instead of the raw stream.
                                  # Adaptations documented in eval/substrate_upgrade_v4:
                                  # MLA forces one shared KV mixture (K and V cannot
                                  # differ), the FFN-input composition of the paper's
                                  # figure is not separately ablated and is not
                                  # implemented, and stored pass deltas are rescaled
                                  # by the damp-gate betas so the slot sum keeps
                                  # reconstructing the stream exactly.
    carve: bool = False           # Model Carving borrow (Zheng & Sharma 2026,
                                  # arXiv:2611.27962) [external], adapted: per-sublayer
                                  # scalar write gates with rms-normalized writes
                                  # z += g*(rms(z)/rms(y))*y (init 0.1, one gate per
                                  # sublayer per loop pass as the donor specifies)
                                  # plus L1/sum-bounded learned dense connections
                                  # across depth. The pressure/removal machinery is
                                  # NOT implemented — it cannot operate inside a
                                  # 120-step tiny run (donor: pressure starts update
                                  # 340, removal every 300, exponent fit ~1400).
    carve_gates: bool = False     # isolation arm: gated rms-normalized writes only
    carve_connections: bool = False  # isolation arm: bounded dense depth links only
    init_scheme: str = 'scaled'   # 'scaled': token embedding re-initialized
                                  # N(0, 0.02) after construction — library
                                  # default N(0,1) embeddings put logit std
                                  # ~sqrt(d_model) through the tied head
                                  # (measured init CE ~116 vs ln(512)=6.24),
                                  # contradicting the design goal that writes
                                  # keep activation norms sane. 'pytorch':
                                  # library defaults, bit-exact compat with
                                  # the loop-ablation-v1 training freeze.

    # --- DSA sparse attention (MLA shape) ---
    n_heads: int = 64
    qk_nope_dim: int = 128
    qk_rope_dim: int = 64
    v_head_dim: int = 128
    kv_lora_rank: int = 512
    q_lora_rank: int = 1024        # 0 = direct q projection
    # lightning indexer
    indexer_heads: int = 32
    indexer_dim: int = 128
    indexer_topk: int = 2048
    indexer_group: int = 4         # one indexer per this many layers
    # pass-2 bank B causal window
    window_size: int = 128

    # --- MoE FFN ---
    n_experts: int = 256
    moe_top_k: int = 8
    n_shared: int = 1
    expert_hidden: int = 64
    shared_hidden: int = 512
    moe_routed_scaling: float = 1.0

    # --- damp gates (per-token scalar write-back step size) ---
    beta1_init_bias: float = -4.0  # conservative first write at init
    beta2_init_bias: float = 0.0

    # --- vision tower (optional; exists only when vision=True) ---
    vision: bool = False
    vit_layers: int = 24
    vit_width: int = 768
    vit_heads: int = 12
    vit_patch: int = 16
    vit_max_patches: int = 4096

    # --- runtime ---
    max_seq_len: int = 1_048_576   # 1M-token design target; tests use far less
    rms_eps: float = 1e-6
    rope_theta: float = 10_000.0
    tie_lm_head: bool = True


def loop_tf_tiny() -> LoopTFConfig:
    """Tiny config that exercises every code path on CPU in seconds."""
    return LoopTFConfig(
        vocab_size=512, d_model=128,
        prelude_layers=3, loop_layers=4, coda_layers=3,
        n_heads=4, qk_nope_dim=16, qk_rope_dim=8, v_head_dim=16,
        kv_lora_rank=48, q_lora_rank=32,
        indexer_heads=4, indexer_dim=16, indexer_topk=16, indexer_group=2,
        window_size=8,
        n_experts=8, moe_top_k=2, n_shared=1, expert_hidden=24,
        shared_hidden=32,
        vision=True, vit_layers=2, vit_width=64, vit_heads=4, vit_patch=4,
        vit_max_patches=64,
        max_seq_len=1024)


def loop_tf_10b() -> LoopTFConfig:
    """The diagrammed 10B-class design target.

    Pinned by the operator's diagram: 26+28+24 stored layers with the loop
    block executed twice, MLA kv_lora_rank 512 / 64 heads / 64-d RoPE part,
    indexer 32 heads x d128 selecting top-2048 keys with one indexer per 4
    layers, 256 routed experts top-8 plus 1 shared, pass-2 window 128,
    1M-token context target, ViT-24 visual encoder. NOT pinned by the
    diagram (design choices, isoFLOP sweep required): d_model 1536,
    q_lora_rank 1024, qk_nope/v widths 128, expert_hidden 64,
    shared_hidden 512, vocab 131072. Constructing this allocates tens of
    GB — use loop_tf_spec()/estimate_parameters() for the numbers."""
    return LoopTFConfig(vision=True)


def quarantined_looptf_preset(cfg: LoopTFConfig) -> "str | None":
    """Quarantined design-target name if cfg is one, else None.

    LoopTFConfig() defaults ARE the 10B-class dims minus vision, so both
    default-constructed variants are refused at real allocation. Exact
    dataclass equality — a hand-rolled oversized config is a different
    hazard, not caught here."""
    if cfg == loop_tf_10b():
        return "loop_tf_10b"
    if cfg == LoopTFConfig():
        return "loop_tf_10b (default dims)"
    return None


def assert_looptf_instantiable(cfg: LoopTFConfig) -> None:
    """Refuse REAL weight allocation on quarantined loop presets.
    Meta-device construction (spec/param accounting) and
    AEAN_ALLOW_UNBUILDABLE=1 are the declared exemptions."""
    name = quarantined_looptf_preset(cfg)
    if name is None:
        return
    import os
    if os.environ.get("AEAN_ALLOW_UNBUILDABLE") == "1":
        return
    if torch.empty(0).device.type == "meta":
        return
    raise RuntimeError(
        f"preset {name!r} is a declared design target with no training "
        "path, no corpus and no met entry gate (owner brief: >=500 real "
        "dated decisions across >=20 ventures before any larger model). "
        "Spec/parameter accounting on torch.device('meta') is "
        "unaffected; override on capable hardware with "
        "AEAN_ALLOW_UNBUILDABLE=1")


def leader_offsets(section: str, n_layers: int, group: int) -> list:
    """Indexer-leader offsets within one section (0-based).

    prelude: layers 0 and 1 always lead (the diagram's "indexer present on
    L1, L2"), then every group-th layer counting from layer 1 — for the
    26-layer target: L1, L2, L6, L10, L14, L18, L22, L26 (1-indexed).
    loop/coda: aligned groups of `group` starting at the section's first
    layer — for the 28-layer loop target: 7 groups of 4, leaders at block
    offsets 0,4,...,24, exactly as diagrammed.
    """
    if section == 'prelude':
        leaders = {0} | set(range(1, n_layers, group))
    elif section in ('loop', 'coda'):
        leaders = set(range(0, n_layers, group))
    else:
        raise ValueError("section must be prelude, loop or coda")
    return sorted(leaders)


def leader_map(section: str, n_layers: int, group: int) -> list:
    """layer offset -> the leader offset whose indices it uses."""
    leaders = leader_offsets(section, n_layers, group)
    out = []
    for i in range(n_layers):
        out.append(max(l for l in leaders if l <= i))
    return out


def loop_tf_spec(cfg: LoopTFConfig) -> dict:
    """Validate and describe the architecture without allocating weights."""
    if not isinstance(cfg, LoopTFConfig):
        raise ValueError('expected a LoopTFConfig')
    for name in ('vocab_size', 'd_model', 'prelude_layers', 'loop_layers',
                 'coda_layers', 'loop_passes', 'n_heads', 'qk_nope_dim',
                 'v_head_dim', 'kv_lora_rank', 'indexer_heads', 'indexer_dim',
                 'indexer_topk', 'indexer_group', 'window_size', 'n_experts',
                 'moe_top_k', 'n_shared', 'expert_hidden', 'shared_hidden',
                 'vit_layers', 'vit_width', 'vit_heads', 'vit_patch',
                 'vit_max_patches', 'max_seq_len'):
        value = getattr(cfg, name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f'{name} must be a positive integer')
    for name in ('q_lora_rank',):
        value = getattr(cfg, name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f'{name} must be a nonnegative integer')
    for name in ('rms_eps', 'rope_theta', 'moe_routed_scaling'):
        value = getattr(cfg, name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or value <= 0:
            raise ValueError(f'{name} must be finite and positive')
    for name in ('beta1_init_bias', 'beta2_init_bias'):
        value = getattr(cfg, name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value):
            raise ValueError(f'{name} must be finite')
    if cfg.qk_rope_dim % 2:
        raise ValueError('qk_rope_dim must be even for rotary attention')
    if cfg.moe_top_k > cfg.n_experts:
        raise ValueError('moe_top_k exceeds expert count')
    if cfg.loop_passes not in (1, 2):
        raise ValueError('loop_passes must be 2 (the diagrammed architecture) or 1 (ablation)')
    if cfg.init_scheme not in ('pytorch', 'scaled'):
        raise ValueError("init_scheme must be 'pytorch' or 'scaled'")
    if cfg.router_mode not in ('bias_update', 'quantile'):
        raise ValueError("router_mode must be 'bias_update' or 'quantile'")
    if cfg.attnres_mode not in ('k3', 'dca'):
        raise ValueError("attnres_mode must be 'k3' or 'dca'")
    stored = cfg.prelude_layers + cfg.loop_layers + cfg.coda_layers
    effective = cfg.prelude_layers + cfg.loop_passes * cfg.loop_layers + cfg.coda_layers
    leaders = {s: leader_offsets(s, n, cfg.indexer_group)
               for s, n in (('prelude', cfg.prelude_layers),
                            ('loop', cfg.loop_layers),
                            ('coda', cfg.coda_layers))}
    spec = dict(
        architecture=ARCHITECTURE, family='loop transformer',
        implementation='AEAN local reference',
        pretrained_weights=False,
        hidden_size=cfg.d_model,
        stored_layers=stored,
        effective_layer_passes=effective,
        prelude_layers=cfg.prelude_layers, loop_layers=cfg.loop_layers,
        coda_layers=cfg.coda_layers, loop_passes=cfg.loop_passes,
        indexer_leaders={k: [l + 1 for l in v] for k, v in leaders.items()},
        indexer_groups_loop=cfg.loop_layers / cfg.indexer_group,
        mla=dict(kv_lora_rank=cfg.kv_lora_rank, heads=cfg.n_heads,
                 qk_nope_dim=cfg.qk_nope_dim, qk_rope_dim=cfg.qk_rope_dim,
                 v_head_dim=cfg.v_head_dim, q_lora_rank=cfg.q_lora_rank),
        indexer=dict(heads=cfg.indexer_heads, dim=cfg.indexer_dim,
                     topk=cfg.indexer_topk, group=cfg.indexer_group),
        two_bank=dict(bank_a='pass-1 KV latents at selected positions',
                      bank_b=f'pass-2 fresh KV, causal window {cfg.window_size}',
                      overlap='positions in both banks are read twice, one softmax'),
        damp_gates=dict(form='x + beta*(h - x), per-token scalar beta',
                        beta1_init_bias=cfg.beta1_init_bias,
                        beta2_init_bias=cfg.beta2_init_bias),
        moe=dict(routed_experts=cfg.n_experts, top_k=cfg.moe_top_k,
                 shared=cfg.n_shared, expert_hidden=cfg.expert_hidden,
                 shared_hidden=cfg.shared_hidden),
        configured_context_tokens=cfg.max_seq_len,
        context_validation='configuration bound; long-context quality and throughput not established',
        vision_tower=(f'ViT-{cfg.vit_layers} projected to d_model' if cfg.vision else None),
        estimated_parameters=estimate_parameters(cfg),
        limitations=[
            'Local reference implementation; sparse gather is materialized densely — not production kernels.',
            'Learned capability depends on separately trained weights; a new model starts randomly initialized.',
            'Dims the diagram does not pin are design choices; final values require an isoFLOP sweep.',
            'Incremental decoding cache implemented for inference (prefill/step/generate use_cache=True): prefill populates bank state from one ordinary forward, steps decode per token through a reference gather path — not a fused kernel, per-step cost is Python-loop bound.',
            'Top-k index selection is discrete: the indexer receives NO gradient through attention and needs the auxiliary distillation objective (indexer_distill_loss) — an architectural property, not an implementation bug.',
        ])
    return spec


def estimate_parameters(cfg: LoopTFConfig) -> dict:
    """Exact parameter accounting, computed analytically (no allocation)."""
    d = cfg.d_model
    qk = cfg.qk_nope_dim + cfg.qk_rope_dim
    # attention, per layer
    attn = d * cfg.kv_lora_rank + cfg.kv_lora_rank * cfg.n_heads * cfg.qk_nope_dim \
        + cfg.kv_lora_rank * cfg.n_heads * cfg.v_head_dim \
        + d * cfg.qk_rope_dim + cfg.n_heads * cfg.v_head_dim * d
    attn += (d * cfg.q_lora_rank + cfg.q_lora_rank * cfg.n_heads * qk) \
        if cfg.q_lora_rank else d * cfg.n_heads * qk
    idxr = d * cfg.indexer_heads * cfg.indexer_dim + d * cfg.indexer_dim \
        + d * cfg.indexer_heads
    moe = d * cfg.n_experts + 3 * cfg.n_experts * d * cfg.expert_hidden \
        + 3 * cfg.n_shared * d * cfg.shared_hidden
    norms = 2 * d
    convs = 4 * d + 4 * d + 4 * cfg.kv_lora_rank  # always-constructed depthwise
                                                  # kernel-4 convs (attn/moe/kv),
                                                  # behavioral flag only
    gates2 = 2                                    # gate_attn/gate_moe per-block
                                                  # scalar probe params (unwired;
                                                  # the wired carve path uses the
                                                  # per-execution carve_g rows)
    def section_count(section, n):
        leaders = leader_offsets(section, n, cfg.indexer_group)
        return n * (attn + moe + norms + convs + gates2) + len(leaders) * idxr
    blocks = section_count('prelude', cfg.prelude_layers) \
        + section_count('loop', cfg.loop_layers) \
        + section_count('coda', cfg.coda_layers)
    gates = 2 * (2 * d + 1)                       # RMSNorm + Linear(d,1)+bias
    embed = cfg.vocab_size * d
    head = 0 if cfg.tie_lm_head else cfg.vocab_size * d
    e_max = cfg.prelude_layers + 2 * cfg.loop_layers + cfg.coda_layers
    always = d                                    # embedding_norm (always constructed)
    always += d + cfg.loop_layers * d             # attnres_norm + attnres_q
    always += d * d                               # mtp_proj
    always += d * d                               # attnres_wq (dca-mode query)
    always += 2 * e_max * 2 * 4 * d               # dca_b + dca_w (exec, use, slot, feat)
    always += e_max * 2 + e_max * e_max           # carve_g + carve_c
    out = embed + head + blocks + gates + d + always   # final norm inside the +d
    vit = 0
    if cfg.vision:
        w = cfg.vit_width
        vit += 3 * w * cfg.vit_patch * cfg.vit_patch + w          # patch conv + bias
        vit += cfg.vit_max_patches * w                            # pos embedding
        per = 4 * w * w + 4 * w + 8 * w * w + 2 * w               # qkvo+biases + mlp(4x) + norms
        vit += cfg.vit_layers * per + w + w * d                   # final norm + bias-free projection
    total = out + vit
    active = embed + head + gates + d + vit
    per_layer_active = attn + d * cfg.n_experts \
        + 3 * cfg.moe_top_k * d * cfg.expert_hidden \
        + 3 * cfg.n_shared * d * cfg.shared_hidden + norms
    active += per_layer_active * (cfg.prelude_layers + cfg.coda_layers) \
        + cfg.loop_passes * per_layer_active * cfg.loop_layers
    return dict(total=total, vision=vit, transformer=out,
                active_per_token=active,
                note='active counts dense attention plus the top-k routed share; '
                     'loop layers are shared across passes but every pass computes')


class LightningIndexer(nn.Module):
    """DSA-style lightweight indexer: per-position shared key, per-head
    queries, score(t,s) = sum_j w[t,j] * relu(q[t,j] . k[s]).

    Returns causal top-indexer_topk key positions per query plus a validity
    mask (short causal prefixes pad with invalid entries). Content-only:
    no positional encoding inside the indexer.
    """

    def __init__(self, cfg: LoopTFConfig):
        super().__init__()
        self.h = cfg.indexer_heads
        self.dim = cfg.indexer_dim
        self.topk = cfg.indexer_topk
        self.q = nn.Linear(cfg.d_model, self.h * self.dim, bias=False)
        self.k = nn.Linear(cfg.d_model, self.dim, bias=False)
        self.w = nn.Linear(cfg.d_model, self.h, bias=False)

    def score_matrix(self, x: torch.Tensor) -> torch.Tensor:
        """Causal-masked index scores (B,T,S), differentiable. Selection
        itself is discrete — by default training the indexer requires an
        auxiliary objective on these scores (see indexer_distill_loss),
        exactly the problem DSA-style sparse attention solves by
        distilling the main attention distribution into the indexer. The
        optional indexer_gate path instead lets selected score values
        bias attention logits, opening a main-loss gradient path."""
        B, T, _ = x.shape
        q = self.q(x).view(B, T, self.h, self.dim)
        k = self.k(x)                                  # (B,T,dim)
        self.last_k = k                                # cache populate hook
        w = self.w(x)                                  # (B,T,h)
        scores = x.new_zeros(B, T, T)
        kt = k.transpose(-1, -2)                       # (B,dim,T)
        for j in range(self.h):
            dots = torch.relu(q[:, :, j] @ kt)         # (B,T,T)
            scores = scores + w[:, :, j].unsqueeze(-1) * dots
        causal = torch.full((T, T), float('-inf'), device=x.device).triu(1)
        return scores + causal

    def forward(self, x: torch.Tensor) -> tuple:
        B, T, _ = x.shape
        scores = self.score_matrix(x)
        self.last_scores = scores                      # distillation target path
        k_sel = min(self.topk, T)
        vals, idx = scores.topk(k_sel, dim=-1)         # (B,T,K)
        return idx, torch.isfinite(vals), vals

    def step(self, h: torch.Tensor, k_hist: torch.Tensor | None) -> tuple:
        """Single-position indexer step for the incremental cache.
        h (B,1,d) is this position's normed block input; k_hist (B,S,dim)
        caches every earlier position's indexer key (None before the first).
        Returns (idx (B,1,K), valid (B,1,K), k_all (B,S+1,dim)) — the caller
        stores k_all as the new history. Score math is identical to
        score_matrix restricted to the last query row. Also returns vals —
        the selected scores, the indexer_gate gradient path."""
        B = h.shape[0]
        q = self.q(h).view(B, 1, self.h, self.dim)
        w = self.w(h)                                       # (B,1,h)
        knew = self.k(h)                                    # (B,1,dim)
        k_all = torch.cat([k_hist, knew], dim=1) \
            if k_hist is not None else knew                 # (B,S+1,dim)
        dots = torch.einsum('bqhd,bsd->bqhs', q, k_all)     # (B,1,h,S+1)
        scores = (F.relu(dots) * w.unsqueeze(-1)).sum(2)    # (B,1,S+1)
        k_sel = min(self.topk, k_all.shape[1])
        vals, idx = scores.topk(k_sel, dim=-1)
        return idx, torch.isfinite(vals), k_all, vals


def causal_depthwise_conv(x: torch.Tensor, conv: nn.Conv1d) -> torch.Tensor:
    """x (B,T,C) -> causal depthwise conv: left-pad kernel-1 so position t
    sees only positions <= t. Output length T exactly."""
    k = conv.kernel_size[0]
    xp = torch.nn.functional.pad(x.transpose(1, 2), (k - 1, 0))
    return conv(xp).transpose(1, 2)


def window_indices(t: int, window: int, device) -> tuple:
    """Causal sliding-window positions for every query: row t holds
    positions t-window+1..t, invalid where negative. (T,W) index + mask."""
    offs = torch.arange(window, device=device)
    pos = torch.arange(t, device=device).unsqueeze(1) - (window - 1) + offs
    valid = pos >= 0
    return pos.clamp_min(0), valid


def _gather_positions(tensor: torch.Tensor, idx: torch.Tensor) -> torch.Tensor:
    """tensor (B,S,H,D), idx (B,T,N) -> (B,T,N,H,D). Index values must be
    valid positions; masking is the caller's job."""
    bidx = torch.arange(tensor.shape[0], device=tensor.device)[:, None, None]
    return tensor[bidx.expand_as(idx), idx]


def rope_at_positions(pos_ids: torch.Tensor, head_dim: int, theta: float,
                      device) -> tuple:
    """cos/sin for arbitrary absolute positions — the gathered-key RoPE the
    incremental cache needs (rope_cache only produces contiguous ranges).
    pos_ids: (B,N) long -> cos,sin (B,N,head_dim//2)."""
    inv = 1.0 / theta ** (torch.arange(0, head_dim, 2, device=device).float()
                         / head_dim)
    freqs = pos_ids.unsqueeze(-1).float() * inv          # (B,N,Dh/2)
    return freqs.cos(), freqs.sin()


def causal_conv_step(x: torch.Tensor, tail: torch.Tensor,
                     conv: nn.Conv1d) -> tuple:
    """Single-position causal depthwise conv, the incremental counterpart of
    causal_depthwise_conv. x (B,1,C) is the new raw input; tail (B,k-1,C)
    holds the previous raw inputs (zeros where history is missing — exactly
    the full conv's left zero-pad). Returns (out (B,1,C), new_tail)."""
    seq = torch.cat([tail, x], dim=1)                    # (B,k,C)
    y = conv(seq.transpose(1, 2)).transpose(1, 2)        # (B,1,C)
    return y, seq[:, 1:]


class SparseMLA(nn.Module):
    """MLA projections plus sparse gather attention over one or two KV banks.

    A bank is (keys, values, indices, valid): keys/values are per-position
    up-projected tensors (B,S,H,*), indices/valid select which positions
    each query reads. All banks share one softmax — overlapping positions
    simply appear as separate entries, which is the two-bank overlap the
    diagram specifies.
    """

    def __init__(self, cfg: LoopTFConfig):
        super().__init__()
        self.h = cfg.n_heads
        self.nope = cfg.qk_nope_dim
        self.rope_dim = cfg.qk_rope_dim
        self.qk = self.nope + self.rope_dim
        self.vd = cfg.v_head_dim
        self.lora = cfg.kv_lora_rank
        self.q_lora = cfg.q_lora_rank
        self.theta = cfg.rope_theta
        d = cfg.d_model
        if self.q_lora:
            self.q_down = nn.Linear(d, self.q_lora, bias=False)
            self.q_up = nn.Linear(self.q_lora, self.h * self.qk, bias=False)
        else:
            self.q_proj = nn.Linear(d, self.h * self.qk, bias=False)
        self.kv_down = nn.Linear(d, self.lora + self.rope_dim, bias=False)
        self.k_nope_up = nn.Linear(self.lora, self.h * self.nope, bias=False)
        self.v_up = nn.Linear(self.lora, self.h * self.vd, bias=False)
        self.out = nn.Linear(self.h * self.vd, d, bias=False)

    def project_q(self, x: torch.Tensor, pos: int = 0) -> torch.Tensor:
        B, T, _ = x.shape
        qh = self.q_up(self.q_down(x)) if self.q_lora else self.q_proj(x)
        qh = qh.view(B, T, self.h, self.qk)
        q_nope, q_rope = qh.split([self.nope, self.rope_dim], dim=-1)
        cos, sin = rope_cache(T, self.rope_dim, self.theta, x.device, pos)
        return torch.cat([q_nope, rotary(q_rope, cos, sin)], dim=-1)

    def project_kv(self, x: torch.Tensor) -> tuple:
        """Low-rank latents — the only thing a cache bank must store."""
        c = self.kv_down(x)
        return c[..., :self.lora], c[..., self.lora:]

    def upproject(self, c_kv: torch.Tensor, k_rope: torch.Tensor,
                  pos: int = 0) -> tuple:
        """Latents -> per-position keys (B,S,H,qk) and values (B,S,H,vd).
        Weights are shared across loop passes, so up-projecting pass-1
        latents reproduces pass-1 keys exactly."""
        B, S, _ = c_kv.shape
        k_nope = self.k_nope_up(c_kv).view(B, S, self.h, self.nope)
        cos, sin = rope_cache(S, self.rope_dim, self.theta, c_kv.device, pos)
        kr = rotary(k_rope.view(B, S, 1, self.rope_dim), cos, sin)
        k = torch.cat([k_nope, kr.expand(-1, -1, self.h, -1)], dim=-1)
        v = self.v_up(c_kv).view(B, S, self.h, self.vd)
        return k, v

    def attend(self, q: torch.Tensor, banks: list,
               gate: torch.Tensor | None = None) -> torch.Tensor:
        """One softmax over the concatenated entries of every bank.
        gate (B,T,G) — indexer_gate logit bias on the first bank's G
        (index-selected) entries; later banks (e.g. the pass-2 window)
        are ungated."""
        ks, vs, masks = [], [], []
        for k_all, v_all, idx, valid in banks:
            ks.append(_gather_positions(k_all, idx))
            vs.append(_gather_positions(v_all, idx))
            masks.append(valid)
        kcat = torch.cat(ks, dim=2)                    # (B,T,N,H,qk)
        vcat = torch.cat(vs, dim=2)                    # (B,T,N,H,vd)
        valid = torch.cat(masks, dim=2)                # (B,T,N)
        scores = torch.einsum('bthq,btnhq->bthn', q, kcat) / math.sqrt(self.qk)
        if gate is not None:
            scores[:, :, :, :gate.shape[-1]] += gate[:, :, None, :]
        scores = scores.masked_fill(~valid[:, :, None, :], float('-inf'))
        weights = torch.softmax(scores, dim=-1)
        return torch.einsum('bthn,btnhd->bthd', weights, vcat)

    def gather_upproject(self, c_kv: torch.Tensor, k_rope: torch.Tensor,
                         slot_ids: torch.Tensor,
                         abs_ids: torch.Tensor) -> tuple:
        """Up-project ONLY the gathered latent positions — the MLA decode
        trick the incremental cache lives on (the full forward up-projects
        every position, which is exactly the O(T) work caching avoids).
        c_kv (B,S,lora), k_rope (B,S,rope_dim); slot_ids/abs_ids (B,1,N)
        long — slot_ids index the buffer dim, abs_ids are the positions'
        absolute sequence indices for RoPE (they differ for the pass-2
        window bank, whose buffer is a rolling slice)."""
        B = c_kv.shape[0]
        N = slot_ids.shape[-1]
        flat = slot_ids.reshape(B, N)
        cidx = flat.unsqueeze(-1).expand(-1, -1, c_kv.shape[-1])
        ridx = flat.unsqueeze(-1).expand(-1, -1, k_rope.shape[-1])
        c_sel = torch.gather(c_kv, 1, cidx)                    # (B,N,lora)
        r_sel = torch.gather(k_rope, 1, ridx)                  # (B,N,rope)
        k_nope = self.k_nope_up(c_sel).view(B, N, self.h, self.nope)
        cos, sin = rope_at_positions(abs_ids.reshape(B, N), self.rope_dim,
                                     self.theta, c_kv.device)
        cos = cos.view(B, N, 1, self.rope_dim // 2)
        sin = sin.view(B, N, 1, self.rope_dim // 2)
        rr = r_sel.unsqueeze(2)                                # (B,N,1,rope)
        x1, x2 = rr.chunk(2, dim=-1)                           # (B,N,1,rope/2)
        kr = torch.cat([x1 * cos - x2 * sin, x2 * cos + x1 * sin],
                       dim=-1)                                 # (B,N,1,rope)
        kr = kr.expand(-1, -1, self.h, -1)                     # (B,N,H,rope)
        k = torch.cat([k_nope, kr], dim=-1)                    # (B,N,H,qk)
        v = self.v_up(c_sel).view(B, N, self.h, self.vd)
        return k, v

    def attend_rows(self, q: torch.Tensor, banks: list,
                    gate: torch.Tensor | None = None) -> torch.Tensor:
        """Single-position attention over pre-gathered banks — attend()
        without the gather step. q (B,1,H,qk); each bank is
        (k (B,N,H,qk), v (B,N,H,vd), valid (B,N)). gate (B,1,G) biases
        the first G (index-selected) positions. Returns (B,1,H,vd)."""
        ks = torch.cat([b[0] for b in banks], dim=1)           # (B,N,H,qk)
        vs = torch.cat([b[1] for b in banks], dim=1)           # (B,N,H,vd)
        valid = torch.cat([b[2] for b in banks], dim=1)        # (B,N)
        scores = torch.einsum('bthq,bnhq->bthn', q, ks) / math.sqrt(self.qk)
        if gate is not None:
            scores[:, :, :, :gate.shape[-1]] += gate[:, :, None, :]
        scores = scores.masked_fill(~valid[:, None, None, :], float('-inf'))
        weights = torch.softmax(scores, dim=-1)
        return torch.einsum('bthn,bnhd->bthd', weights, vs)

    def dense_scores(self, x: torch.Tensor, pos: int = 0) -> torch.Tensor:
        """Full causal q.k logits (B,T,H,S) — the indexer distillation
        target. Reference-scale only: this is exactly the quadratic work
        the sparse path exists to avoid."""
        q = self.project_q(x, pos)                     # (B,T,H,qk)
        c_kv, k_rope = self.project_kv(x)
        k, _ = self.upproject(c_kv, k_rope, pos)       # (B,S,H,qk)
        scores = torch.einsum('bthq,bshq->bths', q, k) / math.sqrt(self.qk)
        T = x.shape[1]
        causal = torch.full((T, T), float('-inf'), device=x.device).triu(1)
        return scores + causal[:, None, :]

    def forward(self, x: torch.Tensor, pos: int, banks: list) -> torch.Tensor:
        B, T, _ = x.shape
        o = self.attend(self.project_q(x, pos), banks)
        return self.out(o.reshape(B, T, self.h * self.vd))


def indexer_distill_loss(indexer_scores: torch.Tensor,
                         dense_scores: torch.Tensor) -> torch.Tensor:
    """Auxiliary indexer training signal (DSA-style warmup, simplified):
    the indexer's score distribution over key positions is pulled toward
    the main attention's head-summed distribution. The target is detached
    — the indexer is trained to imitate attention, never the reverse.

    indexer_scores: (B,T,S) causal-masked, requires grad.
    dense_scores:   (B,T,H,S) causal-masked, used as a constant target.
    """
    with torch.no_grad():
        target = torch.softmax(dense_scores.sum(dim=2), dim=-1)    # (B,T,S)
    log_pred = torch.log_softmax(indexer_scores, dim=-1)
    valid = torch.isfinite(indexer_scores)
    kl = target * (torch.log(target.clamp_min(1e-12)) - log_pred)
    kl = torch.where(valid, kl, torch.zeros_like(kl))
    return kl.sum(-1).mean()


class SwiGLU(nn.Module):
    def __init__(self, width: int, hidden: int):
        super().__init__()
        self.gate = nn.Linear(width, hidden, bias=False)
        self.up = nn.Linear(width, hidden, bias=False)
        self.down = nn.Linear(hidden, width, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.down(F.silu(self.gate(x)) * self.up(x))


class MoEFFN(nn.Module):
    """Fine-grained sigmoid-routed MoE: top-k routed experts plus always-on
    shared experts. Aux-loss-free: a per-expert bias nudged toward equal
    load shifts SELECTION only; weights come from the unbiased score."""

    def __init__(self, cfg: LoopTFConfig):
        super().__init__()
        self.n_experts = cfg.n_experts
        self.top_k = cfg.moe_top_k
        self.scaling = cfg.moe_routed_scaling
        self.router = nn.Linear(cfg.d_model, cfg.n_experts, bias=False)
        self.experts = nn.ModuleList(
            SwiGLU(cfg.d_model, cfg.expert_hidden) for _ in range(cfg.n_experts))
        self.shared = nn.ModuleList(
            SwiGLU(cfg.d_model, cfg.shared_hidden) for _ in range(cfg.n_shared))
        self.register_buffer('router_bias', torch.zeros(cfg.n_experts))
        self.balance_lr = 0.001

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, D = x.shape
        flat = x.reshape(B * T, D)
        s = torch.sigmoid(self.router(flat))
        sel = s + self.router_bias
        top_w, top_e = sel.topk(self.top_k, dim=-1)    # (BT,k)
        top_w = s.gather(1, top_e) * self.scaling
        top_w = top_w / top_w.sum(-1, keepdim=True).clamp_min(1e-9)
        out = torch.zeros_like(flat)
        for e in range(self.n_experts):
            mask = top_e == e
            tok_idx, slot = mask.nonzero(as_tuple=True)
            if tok_idx.numel() == 0:
                continue
            contrib = self.experts[e](flat[tok_idx]) * top_w[tok_idx, slot].unsqueeze(-1)
            out.index_add_(0, tok_idx, contrib)
        for sh in self.shared:
            out = out + sh(flat)
        if self.training:
            with torch.no_grad():
                if getattr(self, 'router_mode', 'bias_update') == 'quantile':
                    # Kimi-K3-style quantile balancing [external]: the margin of
                    # expert e on a token is its biased score minus the token's
                    # selection boundary. Shifting the bias by the negative of the
                    # (1 - k/n)-quantile of margins zeroes it, targeting selection
                    # probability k/n per expert — the correction is derived from
                    # the margin distribution, not a hand-tuned share-error gain.
                    # The 0.1 step is a fixed estimator-smoothing constant (tiny
                    # batches make the quantile noisy), not a balancing knob: it
                    # trades nothing against balance. Margins shift with the bias,
                    # so this is exact per-batch under frozen competitors and an
                    # expected-load approximation otherwise — same caveat K3 notes.
                    tau = sel.topk(self.top_k, dim=-1).values[:, -1:]
                    margins = sel - tau
                    q = torch.quantile(margins, 1.0 - self.top_k / self.n_experts, dim=0)
                    self.router_bias -= 0.1 * q
                else:
                    share = (top_e.flatten().bincount(minlength=self.n_experts)
                             .float() / (B * T * self.top_k))
                    self.router_bias -= self.balance_lr * (share - 1.0 / self.n_experts)
        return out.view(B, T, D)


def _rms_feat(t: torch.Tensor) -> torch.Tensor:
    """Per-token root-mean-square over the feature dim: (B,T,d) -> (B,T,1).
    The normalization unit both depth borrows are written in."""
    tf = t if t.dtype in (torch.float32, torch.float64) else t.float()
    return tf.pow(2).mean(-1, keepdim=True).sqrt()


def _carve_write(stream: torch.Tensor, branch: torch.Tensor,
                 gate: torch.Tensor) -> torch.Tensor:
    """Carving gated write with a zero-safe denominator. Outside the tiny
    clamp region this is stream + gate*(rms(stream)/rms(branch))*branch;
    an exactly-zero branch contributes zero instead of inf*0 -> NaN."""
    branch_rms = _rms_feat(branch)
    scale = torch.where(
        branch_rms != 0,
        _rms_feat(stream) / branch_rms.clamp_min(1e-12),
        torch.zeros_like(branch_rms))
    out = stream + gate * scale * branch
    return out if out.dtype == stream.dtype else out.to(stream.dtype)


def carve_row_project(c: torch.Tensor) -> torch.Tensor:
    """Model-Carving connection-row constraints [external], applied at use
    time in the donor's order: a row with L1 norm above one is rescaled to
    norm one, then a row with signed sum above 0.95 is rescaled to 0.95.
    Rows already inside the bounds pass through unchanged."""
    l1 = c.abs().sum()
    if l1 > 1.0:
        c = c / l1
    ssum = c.sum()
    if ssum > 0.95:
        c = c * (0.95 / ssum)
    return c


class LoopTFBlock(nn.Module):
    """Pre-norm block: sparse DSA attention + MoE FFN. The indexer submodule
    exists only on group-leading layers."""

    def __init__(self, cfg: LoopTFConfig, has_indexer: bool):
        super().__init__()
        self.norm1 = RMSNorm(cfg.d_model, cfg.rms_eps)
        self.norm2 = RMSNorm(cfg.d_model, cfg.rms_eps)
        self.attn = SparseMLA(cfg)
        self.indexer = LightningIndexer(cfg) if has_indexer else None
        self.moe = MoEFFN(cfg)
        self.moe.router_mode = getattr(cfg, 'router_mode', 'bias_update')
        self.conv_attn = nn.Conv1d(cfg.d_model, cfg.d_model, 4,
                                   groups=cfg.d_model, bias=False)
        self.conv_moe = nn.Conv1d(cfg.d_model, cfg.d_model, 4,
                                  groups=cfg.d_model, bias=False)
        self.conv_kv = nn.Conv1d(cfg.kv_lora_rank, cfg.kv_lora_rank, 4,
                                 groups=cfg.kv_lora_rank, bias=False)
        self._convs_on = getattr(cfg, 'short_convs', False)
        self._carve_on = getattr(cfg, 'carve', False)
        self.gate_attn = nn.Parameter(torch.ones(1))
        self._idx_gate_on = getattr(cfg, 'indexer_gate', False)
        self.gate_moe = nn.Parameter(torch.ones(1))
        self.aux_indexer = getattr(cfg, 'indexer_aux', False)

    def forward(self, x: torch.Tensor, pos: int, indices, valid,
                bank_a: tuple | None = None, window: tuple | None = None,
                run_indexer: bool = False, need_kv: bool = False,
                q_in: torch.Tensor | None = None,
                kv_in: torch.Tensor | None = None,
                write_gates: tuple | None = None,
                pop_out: dict | None = None,
                gate: torch.Tensor | None = None) -> tuple:
        """indices/valid: sparse key positions for single-bank attention (or
        bank A when bank_a is given). bank_a: (c_kv, k_rope) latents from
        pass 1; window: (idx, valid) for pass-2 bank B. gate: the
        index-selected bank's indexer_gate logit bias (B,T,K) — supplied by
        the leader for follower/pass-2 executions reusing its selection.
        Returns (x, entry) with entry carrying the indices used and
        optionally this pass's latents.

        q_in/kv_in: DCA-composed replacement inputs for the query and
        KV-latent projections [external-adapted]; the indexer, the
        distillation target and the MoE input keep reading the plain stream.
        write_gates: (g_attn, g_moe) scalar Model-Carving write gates —
        writes become z += g*(rms(z)/rms(y))*y instead of z += y.
        pop_out: decode-cache populate hook — when a dict is passed the
        block records the tensors the incremental cache needs (post-conv
        latents, leader indexer keys, raw conv tails). Bookkeeping only:
        no math changes."""
        h = self.norm1(x)
        hq = self.norm1(q_in) if q_in is not None else h
        hkv = self.norm1(kv_in) if kv_in is not None else h
        if run_indexer:
            if self.indexer is None:
                raise ValueError('run_indexer on a layer without an indexer')
            indices, valid, vals = self.indexer(h)
            # indexer_gate: the selected scores bias the selected keys'
            # attention logits — log_sigmoid + log2 is zero at a neutral
            # score, removing the constant across-bank bias a raw
            # log-sigmoid gate would introduce. Random-init scores are
            # nonzero, so the flag is not logits-identical at
            # initialization (pinned by test). Gradients flow into the
            # indexer from the main loss even though top-k selection
            # itself stays discrete.
            gate = F.logsigmoid(vals) + math.log(2) \
                if self._idx_gate_on else None
            # aux_loss is only touched when the indexer runs: pass-2 loop
            # iterations must not wipe the pass-1 losses of the shared
            # loop blocks before indexer_aux_loss() collects them.
            if self.training and getattr(self, 'aux_indexer', False):
                dense = self.attn.dense_scores(h, pos)
                self.aux_loss = indexer_distill_loss(self.indexer.last_scores,
                                                     dense)
            else:
                self.aux_loss = None
        convs = getattr(self, '_convs_on', False)
        c_kv, k_rope = self.attn.project_kv(hkv)
        if pop_out is not None and convs:
            pop_out['tails'] = {}
        if convs:
            # Inkling-interpreted: the MLA latent IS the KV — convolve it before
            # upprojection. Bank-A pass-1 latents were already convolved when
            # computed in pass 1, so they are reused as-is.
            if pop_out is not None:
                pop_out['tails']['kv'] = c_kv[:, -3:].detach()
            c_kv = causal_depthwise_conv(c_kv, self.conv_kv)
        k_new, v_new = self.attn.upproject(c_kv, k_rope, pos)
        banks = []
        if bank_a is not None:
            k_a, v_a = self.attn.upproject(bank_a[0], bank_a[1], pos)
            banks.append((k_a, v_a, indices, valid))
            banks.append((k_new, v_new, window[0], window[1]))
        else:
            banks.append((k_new, v_new, indices, valid))
        q = self.attn.project_q(hq, pos)
        o = self.attn.attend(q, banks, gate=gate)
        B, T, _ = x.shape
        attn_out = self.attn.out(o.reshape(B, T, -1))
        if pop_out is not None and convs:
            pop_out['tails']['attn'] = attn_out[:, -3:].detach()
        if convs:
            attn_out = causal_depthwise_conv(attn_out, self.conv_attn)
        if write_gates is not None:
            # Model-Carving gated write: the gate alone sets the size of the
            # write relative to the stream (rms-normalized, per token).
            x = _carve_write(x, attn_out, write_gates[0])
        else:
            x = x + attn_out
        moe_out = self.moe(self.norm2(x))
        if pop_out is not None and convs:
            pop_out['tails']['moe'] = moe_out[:, -3:].detach()
        if convs:
            moe_out = causal_depthwise_conv(moe_out, self.conv_moe)
        if write_gates is not None:
            x = _carve_write(x, moe_out, write_gates[1])
        else:
            x = x + moe_out
        if pop_out is not None:
            # the incremental cache stores post-conv latents — the same
            # tensors bank A reuses — plus leader indexer key history.
            pop_out['latents'] = (c_kv.detach(), k_rope.detach())
            if run_indexer:
                pop_out['idx_k'] = self.indexer.last_k.detach()
        entry = dict(indices=indices, valid=valid, gate=gate,
                     kv=(c_kv, k_rope) if need_kv else None)
        return x, entry


class DampGate(nn.Module):
    """Per-token scalar write-back: out = x + beta * (h - x),
    beta = sigmoid(Linear(RMSNorm(x))). Zeroed weights plus a configurable
    bias set the initial step size; the trained division of labor
    (conservative pass-1 writes, open pass-2 writes) is a learning outcome,
    not a hard-coded constant."""

    def __init__(self, cfg: LoopTFConfig, init_bias: float):
        super().__init__()
        self.norm = RMSNorm(cfg.d_model, cfg.rms_eps)
        self.lin = nn.Linear(cfg.d_model, 1, bias=True)
        nn.init.zeros_(self.lin.weight)
        nn.init.constant_(self.lin.bias, init_bias)

    def forward(self, x: torch.Tensor, h: torch.Tensor) -> tuple:
        beta = torch.sigmoid(self.lin(self.norm(x)))   # (B,T,1)
        return x + beta * (h - x), beta


class LoopTFVision(nn.Module):
    """ViT visual encoder: patch embed -> vit_layers pre-norm transformer
    layers -> projection to d_model. Video is frames through the same
    tower; 'file' inputs are a text-side concern and out of scope here."""

    def __init__(self, cfg: LoopTFConfig):
        super().__init__()
        w = cfg.vit_width
        self.patch = cfg.vit_patch
        self.embed = nn.Conv2d(3, w, cfg.vit_patch, stride=cfg.vit_patch, bias=True)
        self.pos = nn.Parameter(torch.randn(1, cfg.vit_max_patches, w) * 0.02)
        self.layers = nn.ModuleList(self._layer(cfg) for _ in range(cfg.vit_layers))
        self.norm = RMSNorm(w, cfg.rms_eps)
        self.proj = nn.Linear(w, cfg.d_model, bias=False)

    @staticmethod
    def _layer(cfg):
        w = cfg.vit_width
        return nn.ModuleDict(dict(
            norm1=RMSNorm(w, cfg.rms_eps),
            attn=nn.MultiheadAttention(w, cfg.vit_heads, batch_first=True),
            norm2=RMSNorm(w, cfg.rms_eps),
            mlp=nn.Sequential(nn.Linear(w, 4 * w, bias=False), nn.GELU(),
                              nn.Linear(4 * w, w, bias=False))))

    def forward(self, img: torch.Tensor) -> torch.Tensor:
        if img.ndim != 4 or img.shape[1] != 3:
            raise ValueError('image input must be (batch, 3, H, W)')
        if img.shape[2] % self.patch or img.shape[3] % self.patch:
            raise ValueError('image dims must be multiples of vit_patch')
        t = self.embed(img).flatten(2).transpose(1, 2)   # (B,N,w)
        if t.shape[1] > self.pos.shape[1]:
            raise ValueError('image produces more patches than vit_max_patches')
        t = t + self.pos[:, :t.shape[1]]
        for layer in self.layers:
            h = layer['norm1'](t)
            t = t + layer['attn'](h, h, h, need_weights=False)[0]
            t = t + layer['mlp'](layer['norm2'](t))
        return self.proj(self.norm(t))                   # (B,N,d_model)


class LoopTransformer(nn.Module):
    """Token/vision embeddings -> prelude -> two-pass damped loop block ->
    coda -> LM head. forward() is full-sequence; prefill()/step()/
    generate(use_cache=True) run the incremental two-bank cache — latents
    only, gathered-then-up-projected, windowed bank B, reused index
    selections — inference only."""

    def __init__(self, cfg: LoopTFConfig):
        super().__init__()
        loop_tf_spec(cfg)
        assert_looptf_instantiable(cfg)
        self.cfg = cfg
        self.embed = nn.Embedding(cfg.vocab_size, cfg.d_model)
        self.embedding_norm = RMSNorm(cfg.d_model, cfg.rms_eps)
        def blocks(section, n):
            leaders = set(leader_offsets(section, n, cfg.indexer_group))
            return nn.ModuleList(LoopTFBlock(cfg, i in leaders) for i in range(n))
        self.prelude = blocks('prelude', cfg.prelude_layers)
        self.loop = blocks('loop', cfg.loop_layers)
        self.coda = blocks('coda', cfg.coda_layers)
        self.damp1 = DampGate(cfg, cfg.beta1_init_bias)
        self.damp2 = DampGate(cfg, cfg.beta2_init_bias)
        self.norm = RMSNorm(cfg.d_model, cfg.rms_eps)
        self.mtp_proj = nn.Linear(cfg.d_model, cfg.d_model, bias=False)
        self._mtp_loss = None
        self.attnres_q = nn.Parameter(torch.zeros(cfg.loop_layers, cfg.d_model))
        self.attnres_norm = RMSNorm(cfg.d_model, cfg.rms_eps)
        self.attnres_wq = nn.Linear(cfg.d_model, cfg.d_model, bias=False)
        # --- depth-borrow parameters (donor-faithful deterministic inits, so
        # cross-arm init pairing holds without consuming RNG draws; always
        # constructed, flags behavioral). Rows are indexed by EXECUTION
        # position — loop layers re-executed in pass 2 get their own rows,
        # matching the donor rule of one gate set per loop. Sized for the
        # maximum execution count (loop_passes <= 2). ---
        e_max = cfg.prelude_layers + 2 * cfg.loop_layers + cfg.coda_layers
        # DCA GRN-v3: per execution, per use (0=query, 1=kv), per slot
        # (0=embedding, 1=middle-sum, 2=second-last delta, 3=last delta) a
        # dimension-dependent weight vector b (ones: init reproduces the
        # unrolled residual sum) and an input-dependent score vector w
        # (zeros: no input dependence at init) [external].
        self.dca_b = nn.Parameter(torch.ones(e_max, 2, 4, cfg.d_model))
        self.dca_w = nn.Parameter(torch.zeros(e_max, 2, 4, cfg.d_model))
        # Model Carving: per-execution sublayer write gates (0=attention,
        # 1=MoE) at the donor's 0.1 start, and dense connection rows —
        # row k reads the stream states left by earlier executions, entries
        # init to a uniform row sum of 0.5 [external].
        self.carve_g = nn.Parameter(torch.full((e_max, 2), 0.1))
        cc = torch.zeros(e_max, e_max)
        for k in range(1, e_max):
            cc[k, :k] = 0.5 / k
        self.carve_c = nn.Parameter(cc)
        if cfg.tie_lm_head:
            self.lm_head = None
        else:
            self.lm_head = nn.Linear(cfg.d_model, cfg.vocab_size, bias=False)
        self.vision_tower = LoopTFVision(cfg) if cfg.vision else None
        self._leader_maps = {s: leader_map(s, n, cfg.indexer_group)
                             for s, n in (('prelude', cfg.prelude_layers),
                                          ('loop', cfg.loop_layers),
                                          ('coda', cfg.coda_layers))}
        if cfg.init_scheme == 'scaled':
            with torch.no_grad():
                self.embed.weight.normal_(0.0, 0.02)

    # --- depth-borrow runtime (DCA composition + Carving gates/connections) ---

    def _depth_rt(self, x):
        """Per-forward runtime state for the depth borrows; None when both
        are off so the runners cost nothing."""
        if not (getattr(self.cfg, 'dca', False)
                or getattr(self.cfg, 'carve', False)
                or getattr(self.cfg, 'carve_gates', False)
                or getattr(self.cfg, 'carve_connections', False)):
            return None
        return dict(x0=x, deltas=[], states=[], e=0)

    def _grn_mix(self, rt, use):
        """DCA GRN-v3 composition [external] adapted: slots are the embedding
        output, the folded sum of middle block deltas, and the last two
        deltas; missing slots at shallow execution positions contribute
        nothing. With b init ones and w init zeros the mixture reproduces
        the unrolled residual sum (up to float reassociation) — the donor's
        init-equivalence. Input-dependent term wbar_j = relu(<w_j, G_j>),
        one scalar per token broadcast over features (documented parse of
        the paper's w-bar equation). use: 0 = query input, 1 = KV input."""
        e = rt['e']
        d = rt['deltas']
        slots = [rt['x0'], None,
                 d[-2] if len(d) >= 2 else None,
                 d[-1] if len(d) >= 1 else None]
        if len(d) > 2:
            mid = d[0]
            for t in d[1:-2]:
                mid = mid + t
            slots[1] = mid
        b = self.dca_b[e, use]                         # (4, d)
        w = self.dca_w[e, use]                         # (4, d)
        out = None
        for j, s in enumerate(slots):
            if s is None:
                continue
            wbar = torch.relu((w[j] * s).sum(-1, keepdim=True))   # (B,T,1)
            contrib = (b[j] + wbar) * s
            out = contrib if out is None else out + contrib
        return out

    def _carve_connect(self, rt, x):
        """Model-Carving learned dense connections [external] adapted: after
        each execution, h += rms(h) * sum_j c_j (N(x_j) - N(h)) where x_j are
        the recorded post-execution stream states and the row is constrained
        at use time (L1 <= 1, signed sum <= 0.95). Reads states as computed;
        the damp write-back rescaling is not retro-applied — N() removes
        uniform scale and the per-token beta interaction is out of scope for
        the tiny experiment. No-op at the first execution."""
        k = len(rt['states'])
        if k == 0:
            return x
        c = carve_row_project(self.carve_c[rt['e'], :k])
        nh = x / _rms_feat(x).clamp_min(1e-12)
        mix = None
        for j in range(k):
            term = c[j] * (
                rt['states'][j]
                / _rms_feat(rt['states'][j]).clamp_min(1e-12) - nh)
            mix = term if mix is None else mix + term
        out = x + _rms_feat(x) * mix
        return out if out.dtype == x.dtype else out.to(x.dtype)

    def _exec_prep(self, rt):
        """Per-execution extras for the block call plus the stream snapshot
        needed for the delta record."""
        extra = {}
        if rt is None:
            return extra
        e = rt['e']
        if getattr(self.cfg, 'dca', False):
            extra['q_in'] = self._grn_mix(rt, 0)
            extra['kv_in'] = self._grn_mix(rt, 1)
        if (getattr(self.cfg, 'carve', False)
                or getattr(self.cfg, 'carve_gates', False)):
            extra['write_gates'] = (self.carve_g[e, 0], self.carve_g[e, 1])
        return extra

    def _exec_close(self, rt, xin, x):
        """Record the execution: block delta (pre-connection) feeds the DCA
        slots, the connection write applies to the stream, and the resulting
        state is what later executions read."""
        if rt is None:
            return x
        rt['deltas'].append(x - xin)
        if (getattr(self.cfg, 'carve', False)
                or getattr(self.cfg, 'carve_connections', False)):
            x = self._carve_connect(rt, x)
        rt['states'].append(x)
        rt['e'] += 1
        return x

    # --- section runners ---

    def _run_section(self, blocks, x, section, pos, detail, rt=None,
                     pop=None):
        group_cache = {}
        leaders = self._leader_maps[section]
        pop_key = {'prelude': 'pre', 'coda': 'cod'}[section]
        for i, block in enumerate(blocks):
            lead = leaders[i]
            fresh = block.indexer is not None
            idx, valid, gate = (None, None, None) if fresh \
                else group_cache[lead]
            extra = self._exec_prep(rt)
            xin = x
            x, entry = block(x, pos, idx, valid, run_indexer=fresh,
                             pop_out=None if pop is None
                             else pop[(pop_key, i)], gate=gate, **extra)
            x = self._exec_close(rt, xin, x)
            if fresh:
                group_cache[i] = (entry['indices'], entry['valid'],
                                  entry['gate'])
            if detail is not None:
                detail['layer_passes'] += 1
                detail['indexer_calls'] += int(fresh)
        return x

    def _run_loop(self, x, pos, pass1: bool, stored: dict | None, detail,
                  rt=None, pop=None):
        leaders = self._leader_maps['loop']
        latents = {}
        group_cache = {}
        win = None
        two_bank = self.cfg.pass2_two_bank
        if not pass1 and two_bank:
            widx, wvalid = window_indices(x.shape[1], self.cfg.window_size, x.device)
            win = (widx.unsqueeze(0).expand(x.shape[0], -1, -1),
                   wvalid.unsqueeze(0).expand(x.shape[0], -1, -1))
        h1 = {}
        attnres = getattr(self.cfg, 'attnres', False)
        for i, block in enumerate(self.loop):
            lead = leaders[i]
            fresh = pass1 and block.indexer is not None
            if fresh or pass1:
                idx, valid, gate = (None, None, None) if fresh \
                    else group_cache[lead]
            else:
                idx, valid, gate = stored['indices'][lead]
            bank_a = None if (pass1 or not two_bank) else stored['latents'][i]
            if not pass1 and attnres:
                # Kimi-K3 AttnRes adapted to the loop [external]: learned
                # pseudo-query scores normalized sources, softmax mixture.
                # Sources: the current pass-2 stream and THIS layer's pass-1
                # output — the read path complementing two-bank KV reuse.
                v0 = x
                v1 = stored['h1'][i]
                if getattr(self.cfg, 'attnres_mode', 'k3') == 'dca':
                    # input-dependent query: content-selective depth read (DCA)
                    qq = self.attnres_wq(x)                    # (B,T,d)
                    s0 = (self.attnres_norm(v0) * qq).sum(-1, keepdim=True)
                    s1 = (self.attnres_norm(v1) * qq).sum(-1, keepdim=True)
                else:
                    q = self.attnres_q[i]                      # (d,)
                    s0 = (self.attnres_norm(v0) @ q).unsqueeze(-1)   # (B,T,1)
                    s1 = (self.attnres_norm(v1) @ q).unsqueeze(-1)
                a = torch.softmax(torch.cat([s0, s1], dim=-1), dim=-1)
                x = a[..., 0:1] * v0 + a[..., 1:2] * v1
            extra = self._exec_prep(rt)
            xin = x
            x, entry = block(x, pos, idx, valid, bank_a=bank_a, window=win,
                             run_indexer=fresh,
                             need_kv=pass1 and two_bank
                             and self.cfg.loop_passes >= 2,
                             pop_out=None if pop is None
                             else pop[('l1' if pass1 else 'l2', i)],
                             gate=gate, **extra)
            x = self._exec_close(rt, xin, x)
            if pass1:
                latents[i] = entry['kv']
                h1[i] = x
                if fresh:
                    group_cache[i] = (entry['indices'], entry['valid'],
                                      entry['gate'])
            if detail is not None:
                detail['layer_passes'] += 1
                detail['indexer_calls'] += int(fresh)
        if pass1:
            # non-leader layers share their group leader's indices
            stored = dict(latents=latents, indices=group_cache, h1=h1)
        return x, stored

    # --- top-level ---

    def encode(self, input_ids: torch.Tensor, media: dict | None = None,
               return_detail: bool = False, pop_outs: dict | None = None):
        """Token/media input -> final normalized hidden states (B,T,d_model).

        This is the feature path used when the substrate is wrapped by a
        task-specific ranker head; forward() applies the LM head on top."""
        if input_ids.ndim != 2 or not input_ids.shape[0] or not input_ids.shape[1]:
            raise ValueError('input_ids must have nonempty batch and token dimensions')
        x = self.embed(input_ids)
        if self.cfg.embed_norm:
            x = self.embedding_norm(x)
        if media is not None:
            if self.vision_tower is None:
                raise ValueError('media input requires vision=True')
            vt = self.vision_tokens(media, x.shape[0])
            x = torch.cat([vt.to(x.dtype), x], dim=1)
        if x.shape[1] > self.cfg.max_seq_len:
            raise ValueError('input exceeds configured context bound')
        detail = dict(layer_passes=0, indexer_calls=0) if return_detail else None
        pos = 0
        rt = self._depth_rt(x)
        x = self._run_section(self.prelude, x, 'prelude', pos, detail, rt,
                              pop=pop_outs)
        x0 = x
        damp = self.cfg.damp_gates
        n_pre = len(rt['deltas']) if rt is not None else 0
        h1, stored = self._run_loop(x0, pos, pass1=True, stored=None,
                                    detail=detail, rt=rt, pop=pop_outs)
        x1, beta1 = self.damp1(x0, h1) if damp else (h1, None)
        if rt is not None and damp:
            # x1 = x0 + beta1*(h1 - x0) and h1 - x0 IS the sum of the pass-1
            # deltas, so rescaling exactly those deltas keeps the DCA slot
            # sum reconstructing the true stream (adaptation documented on
            # the dca flag). beta1 is per-token, matching the delta layout.
            for i in range(n_pre, len(rt['deltas'])):
                rt['deltas'][i] = rt['deltas'][i] * beta1
        if self.cfg.loop_passes >= 2:
            n_pre = len(rt['deltas']) if rt is not None else 0
            h2, _ = self._run_loop(x1, pos, pass1=False, stored=stored,
                                   detail=detail, rt=rt, pop=pop_outs)
            x2, beta2 = self.damp2(x1, h2) if damp else (h2, None)
            if rt is not None and damp:
                for i in range(n_pre, len(rt['deltas'])):
                    rt['deltas'][i] = rt['deltas'][i] * beta2
        else:
            x2, beta2 = x1, None
        x = self._run_section(self.coda, x2, 'coda', pos, detail, rt,
                              pop=pop_outs)
        x = self.norm(x)
        if return_detail:
            detail.update(beta1=beta1, beta2=beta2,
                          loop_indices=stored['indices'])
            return x, detail
        return x

    def forward(self, input_ids: torch.Tensor, media: dict | None = None,
                return_detail: bool = False, pop_outs: dict | None = None):
        """pop_outs: internal decode-cache populate hook (prefill) — a dict
        keyed (exec-kind, layer) filled with the per-execution tensors the
        incremental cache stores. Bookkeeping only; identical output."""
        x, detail = self.encode(input_ids, media=media, return_detail=True,
                                pop_outs=pop_outs)
        if (self.training and getattr(self.cfg, 'mtp', False) and media is None and input_ids.shape[1] >= 3):
            h = F.silu(self.mtp_proj(x))
            if self.cfg.tie_lm_head:
                ml = h @ self.embed.weight.transpose(-1, -2)
            else:
                ml = h @ self.lm_head.weight.transpose(-1, -2) if hasattr(self.lm_head, 'weight') else self.lm_head(h)
            self._mtp_loss = F.cross_entropy(
                ml[:, :-2].reshape(-1, ml.shape[-1]),
                input_ids[:, 2:].reshape(-1))
        else:
            self._mtp_loss = None
        if self.cfg.tie_lm_head:
            logits = x @ self.embed.weight.transpose(-1, -2)
        else:
            logits = self.lm_head(x)
        if return_detail:
            return logits, detail
        return logits

    # --- incremental decoding cache -------------------------------------
    #
    # The two-bank design makes caching cheap: every execution stores only
    # MLA latents (c_kv, k_rope) — prelude/coda/loop-pass-1 keep full
    # history (sparse indices can point anywhere), loop pass-2 keeps a
    # rolling window_size slice for bank B while bank A reads pass-1's
    # latents. Indexer leaders cache their (B,S,indexer_dim) key history;
    # followers reuse leader selections exactly as the full forward does.
    # Depth borrows (dca/carve/attnres) are per-position row operations, so
    # they carry over with (B,1,d) state instead of (B,T,d). prefill() does
    # not step the prompt position-by-position: it runs one ordinary
    # forward with pop_out hooks armed, so cached state is exactly the
    # tensors the reference path computes — parity by construction, robust
    # to future forward-math changes. Inference only: generate() falls back
    # to full re-encoding in training mode because per-token MoE bias
    # updates would otherwise see a different token count per step.

    def _exec_plan(self) -> dict:
        """Execution schedule for the cache: pre -> loop pass1 -> loop
        pass2 (if loop_passes==2) -> coda. Each entry mirrors one
        LoopTFBlock.forward call; 'e' is the global execution ordinal that
        indexes dca_b/dca_w/carve_g/carve_c rows exactly as rt['e'] does
        in the full forward."""
        plan = {'pre': [], 'l1': [], 'l2': [], 'cod': []}
        e = 0
        for kind, sec in (('pre', 'prelude'), ('l1', 'loop'),
                          ('l2', 'loop'), ('cod', 'coda')):
            if kind == 'l2' and self.cfg.loop_passes < 2:
                continue
            blocks = getattr(self, sec)
            leaders = self._leader_maps[sec]
            for i, block in enumerate(blocks):
                lead = leaders[i]
                if kind == 'l2':
                    bank = 'two' if self.cfg.pass2_two_bank else 'fresh'
                    lookup = ('l1', lead)      # pass-1 indices, always
                else:
                    bank = 'single'
                    lookup = (kind, lead)
                plan[kind].append(dict(
                    e=e, kind=kind, layer=i, block=block, leader=lead,
                    is_leader=block.indexer is not None, bank=bank,
                    lookup=lookup,
                    bankA_e=None))
                e += 1
        n_pre, n_l1 = len(plan['pre']), len(plan['l1'])
        for j, pe in enumerate(plan['l2']):
            if pe['bank'] == 'two':
                pe['bankA_e'] = n_pre + j       # same layer's pass-1 exec
        return plan

    def _new_exec_cache(self, pe: dict) -> dict:
        cfg = self.cfg
        return dict(kind=pe['kind'], bank=pe['bank'],
                    c_kv=None, k_rope=None, idx_k=None,
                    w_c=None, w_r=None, wstart=0,
                    conv={} if cfg.short_convs else None)

    def _ensure_exec_cache(self, c: dict, B: int) -> None:
        """Lazy device/dtype-correct allocation — batch size is only known
        once the first row arrives."""
        if c['bank'] == 'two' and c['w_c'] is None:
            dev, dt = self.embed.weight.device, self.embed.weight.dtype
            W = self.cfg.window_size
            c['w_c'] = torch.zeros(B, W, self.cfg.kv_lora_rank,
                                   device=dev, dtype=dt)
            c['w_r'] = torch.zeros(B, W, self.cfg.qk_rope_dim,
                                   device=dev, dtype=dt)
        if c['conv'] is not None and not c['conv']:
            dev, dt = self.embed.weight.device, self.embed.weight.dtype
            c['conv'] = {k: torch.zeros(B, 3, w, device=dev, dtype=dt)
                         for k, w in (('attn', self.cfg.d_model),
                                      ('moe', self.cfg.d_model),
                                      ('kv', self.cfg.kv_lora_rank))}

    def reset_cache(self) -> None:
        """(Re)build the incremental-decoding cache. Inference only."""
        plan = self._exec_plan()
        self._plan = plan
        self._cache = dict(
            pos=0, device=self.embed.weight.device,
            execs=[self._new_exec_cache(pe)
                   for pe in plan['pre'] + plan['l1'] + plan['l2']
                   + plan['cod']])

    def _win_put(self, c: dict, c_kv: torch.Tensor,
                 k_rope: torch.Tensor, pos: int) -> None:
        """Append this position's pass-2 latents to the rolling bank-B
        window. pos advances by one per row, so at most one column drops."""
        W = self.cfg.window_size
        if pos - c['wstart'] >= W:
            c['w_c'] = torch.cat([c['w_c'][:, 1:], c_kv], dim=1)
            c['w_r'] = torch.cat([c['w_r'][:, 1:], k_rope], dim=1)
            c['wstart'] += 1
        else:
            col = pos - c['wstart']
            c['w_c'][:, col:col + 1] = c_kv
            c['w_r'][:, col:col + 1] = k_rope

    def _gather_bank(self, block: 'SparseMLA', c: dict,
                     idx: torch.Tensor, valid: torch.Tensor) -> tuple:
        """Full-history bank: gather this exec's latents at absolute
        positions idx (which are also the buffer slots)."""
        k, v = block.gather_upproject(c['c_kv'], c['k_rope'], idx, idx)
        return k, v, valid.reshape(idx.shape[0], -1)

    def _gather_window(self, block: 'SparseMLA', c: dict,
                       pos: int, B: int) -> tuple:
        """Bank B: pass-2 fresh KV inside the causal sliding window —
        positions pos-W+1..pos mapped into the rolling buffer."""
        W = self.cfg.window_size
        dev = c['w_c'].device
        offs = torch.arange(W, device=dev)
        raw = pos - (W - 1) + offs                               # (W,)
        valid = (raw >= 0).view(1, 1, W).expand(B, 1, W)
        abs_ids = raw.clamp_min(0).view(1, 1, W).expand(B, 1, W)
        slot = (abs_ids - c['wstart']).clamp(0, W - 1)
        k, v = block.gather_upproject(c['w_c'], c['w_r'], slot, abs_ids)
        return k, v, valid.reshape(B, -1)

    def _step_exec(self, pe: dict, x: torch.Tensor, pos: int,
                   rt, ctx: dict) -> torch.Tensor:
        """One cached block execution for a single token row (B,1,d)->(B,1,d).
        Mirrors LoopTFBlock.forward exactly, reading/writing this exec's
        cache entries; depth-borrow state rides on rt/ctx rows."""
        cfg = self.cfg
        block = pe['block']
        c = self._cache['execs'][pe['e']]
        B = x.shape[0]
        self._ensure_exec_cache(c, B)
        # attnres: pass-2 loop layers read {current stream, same layer's
        # pass-1 output row} — a per-position mixture, row-safe.
        if pe['kind'] == 'l2' and getattr(cfg, 'attnres', False):
            v0, v1 = x, ctx['h1'][pe['layer']]
            if getattr(cfg, 'attnres_mode', 'k3') == 'dca':
                qq = self.attnres_wq(x)
                s0 = (self.attnres_norm(v0) * qq).sum(-1, keepdim=True)
                s1 = (self.attnres_norm(v1) * qq).sum(-1, keepdim=True)
            else:
                q = self.attnres_q[pe['layer']]
                s0 = (self.attnres_norm(v0) @ q).unsqueeze(-1)
                s1 = (self.attnres_norm(v1) @ q).unsqueeze(-1)
            a = torch.softmax(torch.cat([s0, s1], dim=-1), dim=-1)
            x = a[..., 0:1] * v0 + a[..., 1:2] * v1
        h = block.norm1(x)
        # indexer: leaders in indexing passes only (pass 2 reuses pass-1
        # selections — zero re-index cost, same as the full forward).
        if pe['is_leader'] and pe['kind'] in ('pre', 'l1', 'cod'):
            idx, valid, k_all, vals = block.indexer.step(h, c['idx_k'])
            c['idx_k'] = k_all
            gate = F.logsigmoid(vals) + math.log(2) \
                if getattr(cfg, 'indexer_gate', False) else None
            ctx['idx'][pe['lookup']] = (idx, valid, gate)
        idx, valid, gate = ctx['idx'][pe['lookup']]
        extra = self._exec_prep(rt)
        xin = x
        hq = block.norm1(extra['q_in']) if extra.get('q_in') is not None else h
        hkv = block.norm1(extra['kv_in']) if extra.get('kv_in') is not None else h
        c_kv, k_rope = block.attn.project_kv(hkv)
        convs = getattr(block, '_convs_on', False)
        if convs:
            c_kv, c['conv']['kv'] = causal_conv_step(
                c_kv, c['conv']['kv'], block.conv_kv)
        # own latents join the cache BEFORE the gather so self is visible
        if pe['bank'] == 'two':
            self._win_put(c, c_kv, k_rope, pos)
        else:
            c['c_kv'] = c_kv if c['c_kv'] is None \
                else torch.cat([c['c_kv'], c_kv], dim=1)
            c['k_rope'] = k_rope if c['k_rope'] is None \
                else torch.cat([c['k_rope'], k_rope], dim=1)
        banks = []
        if pe['bank'] == 'two':
            src = self._cache['execs'][pe['bankA_e']]
            banks.append(self._gather_bank(block.attn, src, idx, valid))
            banks.append(self._gather_window(block.attn, c, pos, B))
        else:
            banks.append(self._gather_bank(block.attn, c, idx, valid))
        q = block.attn.project_q(hq, pos)
        o = block.attn.attend_rows(q, banks, gate=gate)
        attn_out = block.attn.out(o.reshape(B, 1, -1))
        if convs:
            attn_out, c['conv']['attn'] = causal_conv_step(
                attn_out, c['conv']['attn'], block.conv_attn)
        wg = extra.get('write_gates')
        if wg is not None:
            x = _carve_write(x, attn_out, wg[0])
        else:
            x = x + attn_out
        moe_out = block.moe(block.norm2(x))
        if convs:
            moe_out, c['conv']['moe'] = causal_conv_step(
                moe_out, c['conv']['moe'], block.conv_moe)
        if wg is not None:
            x = _carve_write(x, moe_out, wg[1])
        else:
            x = x + moe_out
        x = self._exec_close(rt, xin, x)
        if pe['kind'] == 'l1':
            ctx['h1'][pe['layer']] = x
        return x

    def _step_row(self, row: torch.Tensor) -> torch.Tensor:
        """One token position through every execution; returns logits
        (B,1,V). row is the (already embedded/normalized) d_model input —
        callers handle embedding lookup so vision rows can ride the same
        path."""
        cfg = self.cfg
        x = row
        pos = self._cache['pos']
        rt = self._depth_rt(x)
        ctx = {'idx': {}, 'h1': {}}
        for kind in ('pre', 'l1', 'l2', 'cod'):
            for pe in self._plan[kind]:
                x = self._step_exec(pe, x, pos, rt, ctx)
            if kind == 'pre':
                x0 = x
            elif kind == 'l1':
                h1 = x
                damp = cfg.damp_gates
                x1, beta1 = self.damp1(x0, h1) if damp else (h1, None)
                if rt is not None and damp:
                    for i in range(len(self._plan['pre']),
                                   len(rt['deltas'])):
                        rt['deltas'][i] = rt['deltas'][i] * beta1
                x = x1
            elif kind == 'l2' and self._plan['l2']:
                h2 = x
                if cfg.damp_gates:
                    x2, beta2 = self.damp2(x1, h2)
                    if rt is not None:
                        n = len(self._plan['pre']) + len(self._plan['l1'])
                        for i in range(n, len(rt['deltas'])):
                            rt['deltas'][i] = rt['deltas'][i] * beta2
                    x = x2
                else:
                    x = h2
        x = self.norm(x)
        if cfg.tie_lm_head:
            logits = x @ self.embed.weight.transpose(-1, -2)
        else:
            logits = self.lm_head(x)
        self._cache['pos'] += 1
        return logits

    @torch.no_grad()
    def prefill(self, input_ids: torch.Tensor,
                media: dict | None = None) -> torch.Tensor:
        """Run the prompt through ONE ordinary forward — the vectorized
        path, not per-position steps — while each block execution stashes
        the tensors the cache needs. Correct by construction: the cached
        state is literally what the reference forward computes, so parity
        cannot drift when new flags change forward math. Returns the last
        position's logits (B,1,V). Vision tokens (when media is given)
        occupy the leading cache positions, exactly as the forward lays
        them out."""
        if input_ids.ndim != 2 or not input_ids.shape[0] \
                or not input_ids.shape[1]:
            raise ValueError('input_ids must have nonempty batch and token dimensions')
        if self.training:
            raise RuntimeError('prefill/step are inference-only — the cache '
                               'does not run training-side updates (router '
                               'bias, aux losses); eval() first')
        self.reset_cache()
        execs = self._plan['pre'] + self._plan['l1'] + self._plan['l2'] \
            + self._plan['cod']
        bags = {(pe['kind'], pe['layer']): {} for pe in execs}
        logits = self.forward(input_ids, media=media, pop_outs=bags)
        T = logits.shape[1]                     # laid-out length incl. vision
        W = self.cfg.window_size
        for pe in execs:
            c = self._cache['execs'][pe['e']]
            bag = bags[(pe['kind'], pe['layer'])]
            c_kv, k_rope = bag['latents']
            B = c_kv.shape[0]
            if pe['bank'] == 'two':
                # rolling bank-B window: last min(W,T) positions,
                # left-aligned; wstart = absolute position of slot 0.
                keep = min(W, T)
                c['w_c'] = c_kv.new_zeros(B, W, c_kv.shape[-1])
                c['w_r'] = k_rope.new_zeros(B, W, k_rope.shape[-1])
                c['w_c'][:, :keep] = c_kv[:, -keep:]
                c['w_r'][:, :keep] = k_rope[:, -keep:]
                c['wstart'] = T - keep
            else:
                c['c_kv'], c['k_rope'] = c_kv, k_rope
            if 'idx_k' in bag:
                c['idx_k'] = bag['idx_k']
            if c['conv'] is not None:
                tails = bag.get('tails', {})
                for key, width in (('attn', self.cfg.d_model),
                                   ('moe', self.cfg.d_model),
                                   ('kv', self.cfg.kv_lora_rank)):
                    t = c_kv.new_zeros(B, 3, width)
                    raw = tails.get(key)
                    if raw is not None:
                        t[:, -min(3, raw.shape[1]):] = raw[:, -3:]
                    c['conv'][key] = t
        self._cache['pos'] = T                  # total positions incl. vision
        self._cache['batch'] = input_ids.shape[0]
        return logits[:, -1:]

    @torch.no_grad()
    def step(self, token_ids: torch.Tensor) -> torch.Tensor:
        """One decode step after prefill(): token_ids (B,1) -> next-token
        logits (B,1,V)."""
        if getattr(self, '_cache', None) is None:
            raise RuntimeError('call prefill() before step()')
        if self.training:
            raise RuntimeError('prefill/step are inference-only — eval() first')
        if token_ids.ndim != 2 or token_ids.shape[1] != 1 \
                or not token_ids.shape[0]:
            raise ValueError('token_ids must be (B,1) — one token per step')
        if self._cache.get('batch', token_ids.shape[0]) != token_ids.shape[0]:
            raise ValueError('token batch does not match the prefilled cache')
        if self._cache.get('device') != self.embed.weight.device:
            raise RuntimeError('model moved devices since the cache was '
                               'populated — reset_cache() and prefill() again')
        # same guard the KimiK3 backbone carries: pos counts every token
        # already processed, so pos + new tokens is the absolute sequence
        # length — without this a manual decode loop runs rope positions
        # past the trained bound silently (generate() breaks instead).
        if self._cache['pos'] + token_ids.shape[1] > self.cfg.max_seq_len:
            raise ValueError('sequence exceeds configured context bound')
        x = self.embed(token_ids)
        if self.cfg.embed_norm:
            x = self.embedding_norm(x)
        return self._step_row(x)

    @staticmethod
    def _pick_next(logits_row: torch.Tensor,
                   temperature: float | None) -> torch.Tensor:
        """logits_row (B,V) -> (B,1) token ids. temperature None/0 = greedy
        argmax — bitwise identical between decode paths; >0 samples
        softmax(logits/T) via torch.multinomial (consumes RNG)."""
        if temperature:
            probs = torch.softmax(logits_row / temperature, -1)
            return torch.multinomial(probs, 1)
        return logits_row.argmax(-1, keepdim=True)

    @torch.no_grad()
    def _generate_cached(self, input_ids: torch.Tensor,
                         max_new_tokens: int,
                         media: dict | None = None,
                         eos_token_id: int | None = None,
                         temperature: float | None = None) -> torch.Tensor:
        ids = input_ids
        logits = self.prefill(input_ids, media)
        for _ in range(max_new_tokens):
            if self._cache['pos'] >= self.cfg.max_seq_len:
                break
            nxt = self._pick_next(logits[:, -1], temperature)
            ids = torch.cat([ids, nxt], dim=1)
            if eos_token_id is not None \
                    and bool((nxt == eos_token_id).all()):
                break
            logits = self.step(nxt)
        return ids

    def carve_gates(self):
        """All sublayer gates, ordered prelude/loop/coda per block as
        (attn, moe) — Model-Carving probe surface [external]."""
        out = []
        for section in (self.prelude, self.loop, self.coda):
            for block in section:
                out.append((block.gate_attn, block.gate_moe))
        return out

    def mtp_loss(self):
        """GLM-5.3-borrowed MTP auxiliary loss for the last training forward
        [external]; None when mtp is disabled or the last forward was eval."""
        return self._mtp_loss

    def vision_tokens(self, media: dict, batch: int) -> torch.Tensor:
        blocks = []
        if 'image' in media:
            img = media['image']
            if img.ndim == 5:
                img = img[:, 0]
            blocks.append(self.vision_tower(img))
        if 'video' in media:
            vid = media['video']
            if vid.ndim != 5:
                raise ValueError('video input must be (batch, frames, 3, H, W)')
            B, Fr, C, H, W = vid.shape
            blocks.append(self.vision_tower(vid.reshape(B * Fr, C, H, W))
                          .reshape(B, -1, self.cfg.d_model))
        if not blocks:
            raise ValueError('media dict has no image/video entries')
        out = torch.cat(blocks, dim=1)
        if out.shape[0] != batch:
            raise ValueError('media batch must match token batch')
        return out

    @torch.no_grad()
    def generate(self, input_ids: torch.Tensor, max_new_tokens: int,
                 media: dict | None = None,
                 use_cache: bool = True,
                 eos_token_id: int | None = None,
                 temperature: float | None = None) -> torch.Tensor:
        """Decoding. use_cache=True (default) runs the incremental
        two-bank cache — each step costs O((topk+window)·heads) gathers
        instead of re-encoding the full sequence; it wins clearly on
        longer decodes but is overhead-bound below ~20-30 new tokens on
        this box, where use_cache=False can be marginally faster
        `[MEASURED]`. The cache is inference only; in training mode
        generate() falls back to full re-encoding because per-token MoE
        bias updates would see a different token count per step.
        temperature: None/0 = greedy argmax (identical on both paths);
        >0 samples softmax(logits/T). eos_token_id: stop early once
        every row emits it (the eos token is kept in the output)."""
        if temperature is not None and temperature < 0:
            raise ValueError('temperature must be >= 0')
        if use_cache and not self.training:
            return self._generate_cached(input_ids, max_new_tokens, media,
                                         eos_token_id, temperature)
        ids = input_ids
        for _ in range(max_new_tokens):
            if ids.shape[1] >= self.cfg.max_seq_len:
                break
            logits = self(ids, media=media)[:, -1]
            nxt = self._pick_next(logits, temperature)
            ids = torch.cat([ids, nxt], dim=1)
            if eos_token_id is not None and bool((nxt == eos_token_id).all()):
                break
        return ids

    def indexer_aux_loss(self) -> torch.Tensor:
        """Sum of per-leader indexer distillation losses collected during
        the last training forward (empty when indexer_aux=False or eval).
        Selection is discrete — with indexer_gate off this auxiliary
        objective is the indexer's only training signal."""
        losses = [b.aux_loss for sec in (self.prelude, self.loop, self.coda)
                  for b in sec if getattr(b, 'aux_loss', None) is not None]
        if not losses:
            return self.embed.weight.new_zeros(())
        return torch.stack(losses).sum()

    def layer_pass_count(self) -> int:
        c = self.cfg
        return c.prelude_layers + c.loop_passes * c.loop_layers + c.coda_layers
