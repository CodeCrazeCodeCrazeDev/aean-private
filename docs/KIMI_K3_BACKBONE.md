# AEAN compact Kimi K3-style backbone

AEAN now exposes its local text/structured-state network as `KimiK3Backbone`. `AEANModel` inherits that backbone and adds its existing entrepreneurial decision heads. The selected configuration name is `kimi_k3_compact`.

This is the **compact local architecture** requested for AEAN. It uses AEAN's existing reference implementations of Kimi Delta Attention, Gated MLA, attention residuals and latent sparse experts. It does not load Moonshot's pretrained Kimi K3 weights or claim implementation/weight parity with them. Making the component explicit does not by itself improve learned capability.

## Structure

```text
Text tokens ───────────────→ token embeddings
Typed AEAN state ──────────→ state encoder/pool → appended state tokens
                                      │
                                      ▼
                         Compact K3-style backbone
                         ├─ attention across layer depth
                         ├─ KDA / Gated MLA hybrid attention
                         ├─ dense initial feed-forward layer
                         └─ top-k latent MoE + shared experts
                                      │
                                      ▼
                              final normalization
                                      │
                     ┌────────────────┴──────────────────┐
                     ▼                                   ▼
              tied language head                 AEAN decision heads
                                              beliefs / actions / value
                                              regret / uncertainty output
                                              failure modes / reward
                                              world-model ensemble
```

The tiny configuration has eight layers: six KDA and two Gated MLA; one initial dense layer; seven latent-MoE layers with sixteen routed experts, four selected per token, and one shared expert. Existing growth/seed/mid/scale dimensions remain available. Parameter counts are reported from an instantiated local network, not inferred from the preset name.

## Use it

From `C:\Users\peterson\aean`:

```powershell
python -B scripts/backbone_info.py --preset tiny
python -B scripts/backbone_info.py --preset tiny --smoke
```

The first command reports configuration without allocating network weights. The second runs one bounded synthetic CPU forward pass with randomly initialized local weights. It does not train, download assets, call an inference service or spend money.

```python
import torch
from aean import AEANModel, KimiK3Backbone, kimi_k3_compact

cfg = kimi_k3_compact("tiny")
model = AEANModel(cfg).eval()
assert isinstance(model, KimiK3Backbone)

tokens = torch.tensor([[1, 2, 3, 4]], dtype=torch.long)
with torch.no_grad():
    hidden = model.backbone(tokens)  # [batch, tokens, hidden size]
    outputs = model(tokens)          # existing LM, policy and world-model heads
print(model.backbone_info())
```

Use `KimiK3Backbone(cfg)` directly when only normalized hidden states are needed. `return_prev=True` retains the existing depth-state interface used by contrastive decoding. Typed state has shape `[batch, state_steps, fields]` and uses the existing AEAN state encoder/pool.

Available presets: `tiny`, `mid`, `seed`, `growth`, `scale`. `tiny` is the default for the new factory and the smoke command. Large presets can require substantial local memory if instantiated; configuration inspection does not instantiate them. The CLI restricts smoke execution to tiny. Preset names are architecture/size targets, not evidence that a trained model of that capability exists.

## Compatibility

The backbone is factored through inheritance so the existing flat state-dictionary keys remain `embed.*`, `blocks.*`, `norm.*`, `state_encoder.*` and `state_pool.*`. There is no new `backbone.` key prefix. The tied embedding/language-head relationship and original initialization order are preserved. Existing `aean_*` factories, model output keys, retrieval calls, planner calls and checkpoint APIs remain available.

The configuration selector is appended to `AEANConfig`, preserving existing positional field order. Older serialized configuration objects can use the default selector. Unsupported architecture names, invalid dimensions and invalid expert routing are rejected before weight allocation. Runtime bounds include appended state tokens; the configured context length is not a claim of measured long-context quality or throughput.

No automatic checkpoint migration or training is performed. Different layer dimensions still require compatible weights. This module does not load a published Moonshot checkpoint into the compact model.

## Separation from authority and evidence

The neural backbone produces representations and predictions. Its positive uncertainty-head output is not automatically a calibrated probability. It does not replace Perception Fabric, Memory System, Hypothesis Engine, business gates, consent controls, source verification or the kernel. A proposed action from the model still needs the applicable execution authorization and budget checks.

The current change makes an existing local architecture a named, validated, reusable component. It introduces no new pretrained knowledge, no native Moonshot vision encoder, no official production inference kernels and no independently established model-quality gain. AEAN's compact implementations remain approximations; exact numerical parity with Moonshot's full implementation has not been established.

## K3 parity options (added October 2026)

All options below are **opt-in config flags**; defaults reproduce the legacy compact model exactly (same parameter count, same checkpoint keys). They close the *mechanical* gap against Moonshot's published K3 configuration — not the weight, scale or training gap.

| Config flag | K3 equivalent | What it does |
| --- | --- | --- |
| `kda_conv_size` | `short_conv_kernel_size=4` | depthwise causal conv on q/k/v before the delta rule (+ SiLU) |
| `kda_full_rank_gate` | `use_full_rank_gate` | per-channel decay instead of per-head scalar; exact chunkwise UT transform (`_chunked_fr`) verified against the recurrent reference |
| `kda_gate_space='log'` | `gate_lower_bound=-5.0` | alpha = exp(clamp(g, lb, 0)) instead of sigmoid floor |
| `mla_q_lora_rank` | `q_lora_rank=1536` | low-rank q compression in GatedMLA |
| `qk_nope_dim` + `qk_rope_dim` | `qk_nope_head_dim`/`qk_rope_head_dim` | NoPE+RoPE head split with a shared rope key |
| `v_head_dim` | `v_head_dim=128` | independent value head width |
| `moe_router_act='sigmoid'` | `moe_router_activation_func` | sigmoid router; `router_bias` shifts selection only (bias-in-selection, score-in-weight) |
| `moe_group_topk`/`moe_topk_group` | `use_grouped_topk`/`topk_group` | grouped top-k routing |
| `moe_renormalize`/`routed_scaling` | `moe_renormalize`/`routed_scaling_factor` | weight renorm and scaling |
| `latent_moe_norm` | `latent_moe_use_norm` | RMSNorm on the latent before routing |
| `moe_aux_free` | `topk_method=noaux_tc` | drops the Switch aux loss; balancing is bias-only |
| `attn_res_block` | `attn_res_block_size=12` | pools previous block outputs into blocks for AttnRes |
| `untied_lm_head` | `tie_word_embeddings=false` | separate LM head weight |
| `media_encoders` | MoonViT-V2 (NOT a reproduction) | small local image/audio/video encoders feeding backbone tokens |

## Inference cache, generation, long documents

- `model.new_cache(batch, device)` → `BackboneCache`: KDA layers keep the recurrent memory `S` plus the short-conv tail; GatedMLA layers keep the `c_kv` latents (and rotated `k_rope` in split mode). Incremental decoding matches full forward to float32 tolerance (tested both legacy and full-parity configs). Full-NoPE MLA decode now uses the absorbed latent form (`qW_kᵀ c` and `W_v` after the weighted latent) instead of re-up-projecting every historical key/value; batch/device mismatched caches fail loudly.
- `model.generate(ids, max_new_tokens, temperature, eos_id)` (see `aean/generate.py`): prefill + cached decode; temperature 0 = greedy.
- `aean/longctx.py::encode_windows`: sliding-window encoding + pooling for documents beyond `max_seq_len`. This is windowed processing, not long-context attention.

## Agent tool calls and weights

- `aean/toolcall.py`: parses ```` ```tool ```` JSON blocks from model text; `ToolRegistry`/`default_registry(root)` wires `ops.adapters` (`safe_calc`, `file_read`, `draft_write`, and new `run_python` — subprocess, jailed cwd, timeout; best-effort only, NOT an OS sandbox). Side-effect tools return `needs_approval` unless the caller records an approval; real permissions still belong to the kernel's `execute_tool()`.
- `aean/weights.py`: `save_checkpoint`/`load_checkpoint` for AEAN's own weights; `ExternalK3Provider` is a stub client that requires `AEAN_K3_ENDPOINT` and refuses otherwise — there is no local K3.

## Extracted from k3_tech_report.pdf (Oct 2026)

These flags implement the *exact* formulas from the tech report, replacing earlier approximations (all still opt-in; defaults unchanged):

- `glu_act='situ'` + `situ_beta1/beta2`: SiTU-GLU(x) = [β1·tanh(Wg x/β1)·σ(Wg x)] · [β2·tanh(Wu x/β2)], β1=4, β2=25 — bounded product (Eq.12)
- `moe_qb`: **Quantile Balancing** — bias = −(q+1)-th largest margin `s_ij − α_i` (α = Top-(k+1) cutoff), recentered, applied next step, frozen at inference (Eq.13–14)
- `shared_full_width`: shared experts run at full `d_model` width on x (Eq.11); `latent_moe_norm` now correctly RMSNorms the aggregated `u` *before* `W↑` (output side, not router input)
- `attn_res_mode='k3'` + `attn_res_block=S`: learned per-layer pseudo-query, RMSNorm'd keys, sources = embedding + block *sums* + current partial; the mixture **replaces** the residual stream (Eq.8–10)
- `kda_alpha_rank`: low-rank α projection W↑W↓ + per-head bias (Eq.2); `kda_gate_space='log'` now uses `g = g_min·σ(e^A z)` with learnable per-head A (Eq.5, g_min=−5)
- `kda_out_norm`: head-wise RMSNorm(õ) inside the output gate (Eq.6); `kda_l2q`: L2-norms q as well as k (Eq.2)
- `mla_full_nope`: **K3 applies NO positional encoding to any MLA layer** — position comes only from KDA layers (§2.1.2); `final_mla`: extra MLA as last layer
- `per_head_muon`: MuonClip orthogonalizes each head's q/k/v momentum block separately (§2.5)

Still not extractable: 2.8T weights, 1M context, production kernels, post-training.

**MoonViT-V2 (real pretrained weights)**: `aean/moonvit.py` is a weight-exact port of the vision tower + PatchMergerV2 projector (from `modeling_kimi_k3.py`). `scripts/download_moonvit.py` range-downloads only the ~168 `vision_tower.*`/`mm_projector.*` tensors from shards 95–96 (~400–800 MB, no full-shard fetch) into `data/moonvit_v2.safetensors`; `load_moonvit(path, out_dim)` loads them and appends an **untrained** adapter when `out_dim != 7168`. This is the first real K3 component that can run inside AEAN — pretrained visual features in, random projection out until the adapter is trained.

## Remaining gap vs Moonshot K3 (honest)

- **Weights and training**: 2.8T pretrained + post-trained weights; AEAN's are randomly initialized. No endpoint configured locally; nothing in this repo can produce K3-level outputs.
- **Scale**: 93 layers, 7168 hidden, 896 experts, 96 heads, 1M context vs AEAN's 8–44 layers and 128K unvalidated bound.
- **Vision fidelity**: real MoonViT-V2 (401M, trained); AEAN's media encoders are small untrained stand-ins.
- **Production kernels & serving**: flash-attention, fused KDA, MXFP4/MXFP8 QAT, vLLM/SGLang — none exist here.
- **Exact routing details**: `noaux_tc` update cadence, expert granularity (3072-dim experts), and numerical parity are not established.

## References

Moonshot's [official Kimi K3 repository](https://github.com/MoonshotAI/Kimi-K3) documents KDA, Attention Residuals and Stable LatentMoE in its full model. Its [published configuration](https://huggingface.co/moonshotai/Kimi-K3/blob/main/config.json) describes a different pretrained model shape. These are design references, not weights or code executed by this change.

## Verification

```powershell
python -B -m pytest tests/test_kimi_backbone.py -q -p no:cacheprovider
```

The checks cover actual module selection, causal behaviour, structured state, preserved decision-head shapes and weight tying, legacy configuration/checkpoint round trips, bounded contexts, and local execution without a model download. A separately captured pre-change synthetic fixture is used during this change to compare actual weights, output tensors and contrastive outputs before and after the refactor. These checks establish software compatibility, not general intelligence or customer benefit.
