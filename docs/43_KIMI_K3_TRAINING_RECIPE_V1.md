# Kimi K3 training recipe — how the model was actually made (research v1)

Date: 2026-11-13. Type: external-literature research mapped onto the
as-built system. Not a contract; nothing here grants authority, changes a
frozen protocol, or promotes a capability.

Question asked: *how do you make/train an AI model designed like Kimi K3?*

Method: web research across (a) the Kimi K3 technical report
(arXiv:2607.24653v2, the same document as `.tmp/k3_tech_report.pdf`,
pdfTeX creation date 2026-08-06), (b) the public HF repository file
list and license, (c) open-source implementation status (flash-linear-
attention, MoonshotAI/FlashKDA, MoonshotAI/Moonlight, ISEEKYAN/k3,
torchtitan, Megatron), (d) 2026 small-scale pre-training/RL cost guides.
Repo side: read `docs/KIMI_K3_BACKBONE.md`, `docs/K3_CAPABILITY_GAPS.md`,
`docs/42_AI_MODEL_TO_AI_ENTREPRENEUR_RESEARCH_V1.md`, `docs/PUBLIC_RESEARCH.md`.

Evidence labels: `[MEASURED]` run in this workspace · `[REPO]` verified by
reading code/data · `[USER]` operator-reported · `[EST]` unmeasured ·
`[NOT RUN]` proposed. Numbers below attributed to the technical report are
**Moonshot-reported claims**, not independently reproduced results.

## 1. What this repo already has — and what this doc adds

`docs/KIMI_K3_BACKBONE.md` `[REPO]` already implements the *architecture*
side: `KimiK3Backbone` with opt-in parity flags for KDA (short conv,
full-rank gate, log-space decay), Gated MLA (LoPE q, NoPE+RoPE head
split), Attention Residuals, Stable LatentMoE (SiTU-GLU, Quantile
Balancing, latent norm), Per-Head Muon hooks, plus a weight-exact
MoonViT-V2 port (`aean/moonvit.py`, `data/moonvit_v2.safetensors`).
`docs/K3_CAPABILITY_GAPS.md` `[MEASURED]` records the honest status:
random-init compact weights floor on every generation task; the vision
tower is real but its adapter is untrained.

This document covers the layer those docs explicitly leave open
("Still not extractable: 2.8T weights, 1M context, production kernels,
post-training"): **the recipe that produced K3's weights** — pre-training,
post-training, infrastructure — plus what is actually reusable in open
source today and what training a K3-style model would cost.

## 2. Pre-training recipe (tech report §3, Moonshot-reported)

- **Data**: four text domains — Web Text, Code, Mathematics, Knowledge —
  plus a large vision corpus (captions, interleaved image–text, OCR,
  perception, video, visual coding). Pipeline: rule heuristics +
  classifier quality scoring + dedup; domain sampling rates set by
  small-model ablations. Knowledge/math corpora are **rephrased** with
  style-diverse prompting and fidelity verification (token-efficiency
  recipe carried over from K2). Vision side scales *programmatic*
  multimodal data: code paired with rendered SVG/3D/web/game/CAD
  artifacts, coordinate supervision in absolute and normalized forms.
- **Scaling-law retune**: because the architecture changed, batch size,
  LR, tokens-per-parameter and model shape were re-fit on held-out OOD
  validation → claimed ~2.5× overall scaling-efficiency gain over K2.
  Cosine decay beat Warmup-Stable-Decay **under independently tuned
  hyperparameters for each** — a fair-comparison caveat worth copying
  into any AEAN scaling study.
- **Optimizer**: Per-Head Muon for matrix params (§2.5: Newton–Schulz
  orthogonalization per attention-head block instead of per full matrix)
  plus K2's weight-clipping; Quantile Balancing for MoE load balance;
  weight decay 0.1; cosine schedule with 1% linear warmup.
- **Context curriculum**: 8K → 64K during pre-training; 256K → 1M during
  cooldown. Long-context data gets its own cleaning pipeline (exact+fuzzy
  dedup, perceptual hashing for video, structural validation), is
  **upsampled** (genuinely long coherent docs are scarce), and is
  augmented with *synthetic scattered-information tasks* — permuted/
  concatenated documents whose embedded subtasks are solvable only by
  attending across the full window. This last trick is what prevents
  attention degenerating to local patterns at 1M.
- **Native multimodal from step one**: text and vision share one
  next-token-prediction objective from the start — no post-hoc alignment
  stage. MoonViT-V2 is trained **from scratch** (not SigLIP-init);
  Moonshot reports it matched the contrastive-init baseline on vision
  evals while showing lower, stabler gradient norms.

## 3. Post-training recipe (tech report §4, Moonshot-reported)

Three stages: **SFT cold-start → domain RL experts → MOPD consolidation.**

- **SFT**: trajectories synthesized by prior Kimi domain models, then
  multi-stage verification + human-in-the-loop annotation; serialized
  with the XTML chat template. Quantization-aware training (MXFP4
  expert weights / MXFP8 activations) starts here and runs through RL —
  rollout and training share the same quantization, eliminating
  train–serve mismatch.
- **RL — nine expert models**: 3 domains (general / general-agents /
  coding-agents) × 3 reasoning efforts (low/high/max).
  - *Partial rollout*: pause generation once a fraction λ of trajectories
    finish, optimize, resume stragglers next iteration — required because
    million-token agentic rollouts span multiple iterations. Per-token
    regularization tolerates the resulting off-policy staleness.
  - *Reasoning-effort RL*: per-problem token budget b₀(x); trajectories
    exceeding τ·b₀ get reward −1; τ annealed to produce the effort
    variants. Same mechanism caps verbosity for the judge model.
  - *Agentic Generative Reward Model* for non-verifiable tasks:
    mandatory protocol — read output → generate rubric → score each
    candidate → record scores; verbosity cap auto-loses overlong outputs.
- **RL environments** (§4.2 — the part most worth stealing):
  - *Unified white-box environment*: an agent harness is a composable
    module set (tools, system prompts, context management, skills,
    memory, subagents); configurations instantiate Kimi Code / Claude
    Code / Codex / OpenClaw-style scaffolds so the model can't overfit
    one harness.
  - *Knowledge-graph-guided task synthesis*: agents recursively expand a
    concept DAG via web search, retrieve real source material, synthesize
    typed verifiable tasks — controls both granularity and coverage.
  - *Verifiable problems*: multi-step search, professional workflows
    (IB, data analysis, legal) in sandboxes, visual reasoning with a
    Python interpreter loop.
  - *Kernel optimization*: correctness gate (PyTorch reference, error
    threshold → zero reward) + performance vs expert implementation +
    roofline; a dedicated hacking detector penalizes CUDA-graph replay,
    input caching, precision reduction.
  - *Personal assistant*: mock Gmail/Notion/Slack/Canvas apps, persistent
    multi-day state, dozens of interdependent events, thousands of tool
    calls per rollout; per-event deterministic or LLM-judge evaluation.
  - *Autonomous Execution Tasks*: initial state + constrained goal +
    budgets + independent verifier; agents see no reference trajectory;
    hidden verifiers + submission budgets mitigate reward hacking.
  - *Web development*: containerized sandboxes, diverse scaffolds,
    deterministic build/function/pixel checks zeroed on fake artifacts +
    model judging.
- **MOPD (Multi-Teacher On-Policy Distillation)**: consolidate the nine
  experts into one model — sample (domain, effort), take that teacher's
  per-token log-ratio as a clipped dense RL reward on student rollouts.
  Finer top-k distillation gave no benefit in their setting.
- **Deployment-aware**: MXFP4/8 QAT throughout post-training; the
  pre-trained MTP layer is fine-tuned into an EAGLE-3-style draft model
  (fuses layer-1/4/final AttnRes features, LK loss directly maximizing
  speculative-decoding acceptance rate).

## 4. Infrastructure (tech report §5, summary level)

- KDA kernels for training/prefill; intra-device context parallelism for
  the sequence dimension at 1M tokens.
- "MoonEP": perfectly balanced expert-parallel MoE training — bounded
  redundant experts + online planning for exact dispatch balance,
  zero-copy comms, sync-free static shapes, expert-GEMM/overlap.
- Memory-efficient training: unified activation manager, memory-efficient
  MoE and AttnRes, pipeline ZeRO-2 gradient sharding/offload, P2P Muon
  orthogonalization.
- 1M-token agentic RL infra: external KV-cache pool, rollout
  auto-throttling scheduler, persistent sandbox states.
- Serving: KDA-aware prefix caching across the hybrid attention,
  custom kernels, cache-aware fleet scheduling.

## 5. What is actually open-source today (verified 2026-11-13)

| Asset | Status |
|---|---|
| Weights | HF `moonshotai/Kimi-K3`: 96 safetensors shards, ~1.56 TB, MXFP4 experts/MXFP8 acts. Custom **Kimi K3 License**: use/modify/fine-tune/sell allowed; MaaS operators with >$20M aggregate 12-mo revenue need a separate Moonshot agreement; products >100M MAU or >$20M/mo revenue must display "Kimi K3"; internal use exempt. **Training data and training code are NOT released — open weights, not open source.** |
| Model code | HF repo ships `modeling_kimi_k3.py` + `modeling_kimi_linear.py` (adapted from DeepSeek-V3's modeling file; Apache-2.0 for adapted parts, Kimi K3 License for the rest), `configuration_kimi_k3.py`, `encoding_k3.py`, `kimi_k3_processor.py`, `kimi_k3_vision_processing.py`, `media_utils.py`. The full architecture is readable PyTorch/Transformers code — study or adapt, don't expect a training pipeline. |
| KDA kernels | `fla-org/flash-linear-attention` provides `chunk_kda` (chunked-parallel delta rule; implements the Kimi Linear parameterization `g = −e^A·softplus(...)`). `MoonshotAI/FlashKDA` is the official fused backend, auto-dispatched from fla ≥0.5.0. K3's sigmoid-bounded decay variant lives in the modeling code; check fla for the updated gate before assuming parity. |
| Muon | `MoonshotAI/Moonlight` ships the memory-optimal distributed Muon used for Moonlight/K2; also in Megatron Core ("Emerging-Optimizers"), DeepSpeed (`muon_lr` + AdamW fallback), torchtitan. Defaults from the reference impl: lr≈0.02 spectral, momentum 0.95, Nesterov, 5–6 Newton–Schulz steps; AdamW on embeddings/norms/router/1-D params. |
| Training frameworks | `torchtitan` (PyTorch-native; Kimi model family listed, K3 marked as upcoming recipe), `Megatron Core`/`NeMo Megatron Bridge` (DeepSeek-V3/Qwen3/Kimi defs, EP/CP, Muon), `verl`/`OpenRLHF`/`prime-rl`/`mini-verl`/`TRL` for the RL stage. |
| Community reimplementation | `ISEEKYAN/k3` — text-only, single-rank reimpl of the 69 KDA + 24 gated-MLA schedule + AttnRes + LatentMoE; explicitly incomplete (no vision encoder, no distributed kernels, no optimizer integration, no full-checkpoint load). Useful as a reading of the HF custom code, not a training path. |

## 6. What training one actually costs (2026 spot-H100 estimates)

From public 2026 guides `[EST]` — Chinchilla ≈20 tokens/param, but the
field now overtrains (Llama-3 8B ≈200 tok/param; LFM2.5-350M ≈80,000:1):

| Target | Tokens | GPU-hours (H100) | ~Cost |
|---|---|---|---|
| 150M / 30B tok | 30B | ~150 | ~$200 |
| 700M / 40B tok | 40B | ~30 (8×H100) | ~$50–500 |
| 1B / 50B tok | 50B | ~600 | ~$1.5K |
| 1B / 3T tok | 3T | ~16K | ~$10–15K |
| 3B / 60B tok | 60B | ~5.5K | ~$14K |
| 7B / 140B tok | 140B | ~30K | ~$30–50K |
| 7B / 15T tok | 15T | ~3M | $1–2M |

K3 itself: Moonshot does not publish training FLOPs; comparables
(Epoch AI estimates) put frontier 2026 runs at ~10²⁶–10²⁷ FLOP and
$100M+ class, plus the data pipeline, kernel team and RL-environment
team in §4–5. **Pre-training a K3-class model is not a feasible
individual/small-team project.** The recipe is; the scale is not.

Decision rule (consistent with `docs/42` §5): pre-train from scratch
only for a genuinely novel corpus (10B+ clean tokens no open model has
seen), a ≥$20K compute budget, or learning purposes. Otherwise
fine-tune/distill an open model — Kimi K3's own weights included, subject
to the license in §5.

## 7. Mapping the recipe onto AEAN

- **Why the local checkpoints floor** `[MEASURED]` (`K3_CAPABILITY_GAPS`):
  stage-0 = 300 steps on a small licensed corpus; `text_lm_v0` = 200
  steps/~110K tokens. K3's recipe implies the gap is not architectural —
  it is ~10⁶× less data, no quality pipeline, no Muon-scale schedule,
  and above all **no post-training**: K3's agentic behavior comes from
  §3's RL on verifiable environments + MOPD, not from pre-training.
  "Trained loss < random is not useful behavior" is the expected result
  at this scale; it is not evidence the backbone design fails.
- **What transfers cheaply**: cosine+1% warmup+wd 0.1 recipe; Muon via
  Moonlight/Megatron implementations if a real training run is ever
  approved; Quantile-Balancing-style bias updates already flagged in
  `KIMI_K3_BACKBONE.md`; the §3.2 environment pattern (mock apps,
  deterministic + hidden verifiers, white-box harness composition) maps
  directly onto AEAN's sandbox/kernel philosophy for any future
  agentic-RL work on venture tasks.
- **What does not transfer at this scale**: 896-expert latent MoE,
  1M context, MXFP4 QAT, MoonEP, EAGLE-3 drafting — all require the
  production stack; the repo doc already marks them out of scope.
- **Practical route to K3-level capability** remains
  `aean/weights.py::ExternalK3Provider` `[REPO]` — operator-approved
  endpoint, no local weights needed. Local training of the compact
  backbone is a `[NOT RUN]` research direction gated on operator
  budget/hardware decisions; this doc supplies the recipe if that gate
  opens.
- **License note for any future use of K3 weights/code**: internal use
  is exempt; anything customer-facing at scale triggers the MaaS/MAU
  clauses — flag for operator/legal review before downloading the
  1.56 TB checkpoint or shipping derived weights.

## 8. References

- Kimi K3 technical report, arXiv:2607.24653v2 (same as
  `.tmp/k3_tech_report.pdf`); HF `moonshotai/Kimi-K3` model card,
  LICENSE, and custom-code file list.
- Kimi K2 report, arXiv:2507.20534 (MuonClip, 15.5T-token recipe).
- Kimi Linear, arXiv:2510.26692 (KDA origin); `fla-org/flash-linear-
  attention` `fla/layers/kda.py`; `MoonshotAI/FlashKDA`;
  `MoonshotAI/Kimi-Linear`; `MoonshotAI/Moonlight` (Muon);
  `ISEEKYAN/k3` (community reimpl, incomplete).
- `pytorch/torchtitan` (incl. 1T-MoE blog), `NVIDIA/Megatron-LM`,
  `NVIDIA-NeMo/Megatron-Bridge`, `verl`, `TRL`, `prime-rl`, `mini-verl`.
- Cost figures: codersera 2026 self-training guide, Epoch AI
  `frontier_ai_models.csv`, 6ai6 2026 pre-training overview — all
  third-party estimates, `[EST]`.
- Repo: `docs/KIMI_K3_BACKBONE.md`, `docs/K3_CAPABILITY_GAPS.md`,
  `docs/42_AI_MODEL_TO_AI_ENTREPRENEUR_RESEARCH_V1.md`.
