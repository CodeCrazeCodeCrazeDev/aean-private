# AEAN Model Research & Foundation Backbone Record

Status: **active evidence record** (2026-11-25). Separates `[MEASURED]`
repository observations from `[REPO]` code facts, `[EST]` resource
estimates, and `[NOT RUN]` hypotheses.

## 1. Initial Foundation Backbone: Qwen3.5-2B

### Verified Specifications `[REPO]` (`aean/qwen.py`, `scripts/qwen_snapshot.py`)

- **Model identity:** `Qwen/Qwen3.5-2B`, pinned `config.json` revision
  `15852e8`.
- **Architecture:** `Qwen3_5ForConditionalGeneration` (native in
  `transformers >= 5.x`, no `trust_remote_code`). Hybrid text stack:
  24 layers, `d_model=2048`, `intermediate_size=6144`, 8 attention heads /
  2 KV heads (`head_dim=256`), 3:1 Gated-DeltaNet linear attention to full
  attention (`full_attention_interval=4`), tied embeddings,
  `vocab_size=248320`, `max_position_embeddings=262144`, bundled vision
  tower (`hidden_size=1024`, `depth=24`, unused by AEAN text path).
- **License:** Apache-2.0 (verify against local `LICENSE` upon snapshot
  fetch).
- **Tokenizer & chat template:** BPE (`vocab.json` + `merges.txt` +
  `tokenizer_config.json` + `chat_template.jinja`).
- **Disk & RAM footprint:** ~4.24 GiB BF16 safetensors (`4,548,221,488 B`);
  CPU BF16/FP32 forward requires ~5.5+ GiB free RAM (`scripts/qwen_snapshot.py`).
  On the target 8 GB RAM / no-GPU laptop, quantized inference (e.g., GGUF
  Q4 via an OpenAI-compatible local server) is required for interactive use
  `[EST]`.
- **Snapshot policy:** Weights are never auto-downloaded. On this fresh VM
  clone, `scripts/qwen_snapshot.py status` reports `status: "missing"`
  `[MEASURED]`.

### Real-Weight Baseline Measurements Already Committed `[MEASURED]`

From `docs/84_RHI_002_V1.md`, `evaluation/rhi002/`, and `evaluation/rhi003/`:

- **`rhi-002` (82 greedy BF16 generations, Colab CPU, 17,444s wall):**
  - Raw-text prompting produced 40/64 dev and 18/18 heldout malformed JSON
    drafts. `verified_success` collapsed to 0.125 (dev) / 0.167 (heldout).
- **`rhi-003-quick` (18 greedy BF16 generations, Colab T4 GPU, 1,478s wall,
  `use_chat_template=True`):**
  - Malformed heldout drafts dropped from 100% to ~75% (4/6 arm-a, 5/6
    arm-b).
  - Harness separation returned: minimal arm-a dropped to `0.000`
    `verified_success` with 6 unsupported claims and 1 constraint
    violation, while engineered arm-b held `0.167` with `0` unsupported
    claims.
  - **Conclusion:** Format adherence was the first-order blocker; selection
    and reasoning accuracy at 2B is the second-order bottleneck.
    `LocalQwenProvider` retains `use_chat_template=True` as default.

### Why Qwen3.5-2B Is Retained (ADR Summary)

1. Already integrated and fail-closed pinned in `aean/qwen.py` +
   `aean/hf_route.py` with committed real-weight receipts (`rhi-002`/`rhi-003`).
2. Small enough (2B parameters) to run quantized on modest hardware while
   preserving pretrained language/tool capabilities.
3. Wrapped behind `aean/efm_provider.py` (`ModelProvider`), so AEAN's
   economic tools, SQLite world state, and policy gate remain completely
   model-independent.

## 2. Research Inspirations: Legitimate Lessons vs. Unproven Hypotheses

No undocumented mechanisms are attributed to any model family. Each item is
treated as a testable design hypothesis, not a proven gain for AEAN.

| Family | Legitimate Engineering Lessons (No Architecture Surgery) | Unproven / Deferred Hypotheses `[NOT RUN]` |
|---|---|---|
| **DeepSeek** | Modular capability specialization; deterministic task routing before neural MoE; knowledge distillation from stronger teachers into compact specialists. | Modifying Qwen3.5-2B's FFN into sparse MoE layers (breaks checkpoint compatibility; requires large-scale re-pretraining). |
| **Inkling** | Explicit epistemic typing (never treat LLM-emitted numbers as calibrated probabilities); held-out calibration metrics (Brier, log loss, interval coverage, selective risk); bounded post-training only on reproducible failure slices. | Neural uncertainty heads or RLHF/post-training before a real held-out economic dataset exists. |
| **Kimi** | Long-horizon structured planning backed by durable external storage (SQLite) rather than context window alone; typed tool schemas, bounded retries, intermediate verification, and escalation. | Replacing Qwen's attention with custom KimiDeltaAttention (`aean/attention.py` exists as a separate local K3 scaffold, not spliced into Qwen). |
| **GLM** | Explicit orchestration-level reasoning budgets (`FAST`/`STANDARD`/`DEEP`/`RESEARCH` in `aean/efm_provider.py`) capping tokens, tool calls, retries, and latency per task stakes. | Native reasoning-token switching or custom attention changes inside Qwen3.5-2B. |

## 3. Neural Architecture Laboratory Policy

- Invasive neural changes stay isolated from the working AEAN-EFM pipeline.
- Every experiment must preserve an unchanged Qwen3.5-2B baseline, state
  whether checkpoint compatibility is kept, report compute/RAM cost, and
  test general capability regressions.
- Full pretraining or layer replacement on an 8 GB CPU laptop is infeasible
  `[EST]`; local experiments are restricted to prompt/tool/world-state/gate
  ablations and small LoRA adapters only when external GPU compute is
  explicitly approved.
