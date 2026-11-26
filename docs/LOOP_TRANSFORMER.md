# AEAN Loop Transformer — reference implementation

Status: **architecture reference implementation** `[REPO]` — forward-pass
correctness and structural invariants are test-covered on a CPU tiny
config `[MEASURED]`; the 10B-class preset is a **design target** `[EST]`
that has never been instantiated at scale, trained, or benchmarked
`[NOT RUN]`. No weights are downloaded; a fresh model starts randomly
initialized. This document pins the operator's architecture diagram
(2026-11-26) to code and records every interpretation made where the
diagram is ambiguous.

Relationship to the program: this is a candidate neural substrate, not a
shipped component. It has no authority, no training run, no measured
capability, and no claim on the operating policy (rules + VoI). It does
not displace `docs/87_AEAN_MODEL_V1_SPEC.md` (the ≤200M decision-surface
proposal) — that document covers the measured-justified decision token
stream; this one is the operator's full foundation-model architecture.
Whether a loop-transformer substrate serves the decision surface is an
empirical question its own predeclared experiment would have to answer.

## Structure

```text
image / video ──→ ViT (vit_layers, patch embed, transformer, projection) ─┐
text tokens ────→ token embedding (+RoPE positions inside attention) ─────┤
                                                                          ▼
PRELUDE  L1..L26   run once ── DSA sparse attention (MLA shape) + MoE FFN
                                                                          ▼ x0
LOOP     L27..L54  weights shared across TWO passes (28 stored layers)
         pass 1: indexer ACTIVE on group-leading layers → indices I
                 KV latents written → BANK A
                 x1 = x0 + β1·(h1 − x0),  β1 = σ(Linear(RMSNorm(x0)))
         pass 2: NO indexer — pass-1 indices reused
                 one softmax over BANK A (pass-1 latents at I) and
                 BANK B (pass-2 fresh KV, causal window of 128)
                 x2 = x1 + β2·(h2 − x1),  β2 = σ(Linear(RMSNorm(x1)))
                                                                          ▼ x2
CODA     L55..L78  run once — same layer shape
                                                                          ▼
                                                                 tied LM head
```

78 stored layers → 26 + 2×28 + 24 = **106 effective layer-passes**
(pinned by test). The diagram's pinned constants are config defaults in
`loop_tf_10b()`; everything it does not pin is a documented design choice:

| Pinned by diagram | Not pinned — design choice `[EST]` |
|---|---|
| 26/28/24 layer split, 2 passes | d_model 1536 |
| MLA kv_lora_rank 512, 64 heads, 64-d RoPE part | q_lora_rank 1024; qk NoPE width 128; v width 128 |
| indexer 32 heads × d128, top-2048, one per 4 layers | indexer scoring = DSA-style head-weighted ReLU dot |
| 256 routed experts, top-8 + 1 shared | expert_hidden 64, shared_hidden 512, sigmoid routing |
| pass-2 window 128, one softmax over two banks | vocab 131072, tied LM head |
| damp-gate form β = σ(Linear(RMSNorm(x))) | init biases β1 −4 / β2 0 (trained split is the goal) |
| ViT 24-layer visual encoder | ViT width 768 / heads 12 / patch 16 |
| 1M-token context target | rope_theta 10000 |

With these choices the analytical parameter accounting (exact —
validated against an instantiated tiny model to the unit) reports
**9.426 B total parameters** for the `loop_tf_10b` preset, of which the
dense-attention-plus-routed-share active compute is ~4.7 B per token
`[EST]`. Two honest tensions the operator should know before any
isoFLOP sweep:

1. With 256 experts × 78 layers pinned, hitting the 10B class forces
   thin experts (hidden 64, ratio 0.042 of d_model — DeepSeek V3's
   ratio is ~0.28). Total params sit in the experts but active compute
   sits in the dense attention: the sparsity barely reduces per-token
   FLOPs. This is what the pinned constants imply, not a recommendation.
2. 64 heads × 192-wide qk with d_model 1536 makes attention projections
   the dominant dense cost. Raising d_model rebalances toward experts
   at the cost of total params.

## Interpretations where the diagram is ambiguous

Each is a design decision, marked in code and reversible:

- **Indexer cadence.** "Indexer present on L1, L2, then every 4th layer;
  the 3 following layers reuse its indices" is implemented per section:
  prelude leaders are L1, L2, L6, L10, …, L26 (L1 cannot reuse a later
  layer's indices, so it indexes for itself); non-leader layers reuse
  the most recent leader's selection. The loop block aligns groups to
  its own first layer — 7 groups of exactly 4, indexer active on
  group-leading layers, matching "28 layers = 7 indexer groups of 4".
  The coda restarts the same aligned cadence (6 groups of 4).
- **BANK B window is causal-per-query** (positions t−127…t). Reading
  "the last 128 tokens" as a global sequence tail would leak future
  tokens into earlier positions and break autoregressive causality.
- **Bank overlap is literal**: a position inside both the sparse
  selection and the window is gathered twice and enters the single
  softmax as two entries — once as its pass-1 (global-context)
  representation, once as its pass-2 (refined) one. A test verifies the
  duplicated-entry behavior numerically.
- **No output gate on attention** — the diagram says "MLA shape";
  K3's gated MLA is a different architecture.
- **BANK A stores latents, not keys.** Pass-2 layers up-project pass-1
  latents with their own (pass-shared) weights, which reproduces pass-1
  keys exactly — that is the point of MLA's compressed cache.

## The indexer training problem (architectural, not a bug)

Top-k selection is discrete: **no gradient reaches the indexer through
the attention path**. A test pins this so it is never "fixed" by
accident. The remedy is the one DSA-style sparse attention uses: an
auxiliary distillation objective pulling the indexer's score
distribution toward the main attention's head-summed distribution.
`indexer_distill_loss` implements a simplified version and a test
verifies it delivers gradient and reduces the loss after one exact
step. Any training run must include this loss or the indexer stays
random — and with a random indexer, sparse attention is random-access
attention. `[REPO]`

## Use it

From `C:\Users\peterson\aean`:

```powershell
python -B scripts/loop_tf_info.py --preset tiny
python -B scripts/loop_tf_info.py --preset 10b
python -B scripts/loop_tf_info.py --preset tiny --smoke
```

The first two report configuration and exact parameter accounting
without allocating weights; the third runs one bounded synthetic CPU
forward pass with randomly initialized weights — no training, no
download, no service, no spend.

```python
import torch
from aean import LoopTransformer, loop_tf_tiny

cfg = loop_tf_tiny()                 # CPU-testable tiny preset
model = LoopTransformer(cfg).eval()
ids = torch.tensor([[1, 2, 3, 4]])
with torch.no_grad():
    logits, detail = model(ids, return_detail=True)
# detail: layer_passes, indexer_calls, beta1/beta2 per-token gates,
# loop_indices per indexer group
```

`loop_tf_10b()` is description-only: constructing it allocates tens of
GB. `model.generate()` exists as a greedy reference decoder that
re-encodes the full sequence per step — correct, deliberately
unoptimized; the two-bank incremental cache (bank A latents plus a
128-entry window per loop layer) is a design item, not implemented
machinery.

## What the tests pin `[MEASURED]`

`tests/test_loop_transformer.py` (31 tests, CPU tiny, ~4 min on this
box): stored/effective layer arithmetic (10→14 for tiny, 78→106 for the
target); indexer presence exactly on leader layers and zero indexer
calls in pass 2; causal index selection and prefix-only index
dependence; end-to-end causality of logits; two banks in pass 2 vs one
bank elsewhere, with bank sizes pinned to topk/window; duplicated-bank
overlap semantics; damp-gate math, per-token scalar shape and init
values; exact top-k expert activation counts plus always-on shared
expert; exact match between the analytical parameter estimator and the
instantiated tiny model; greedy generation determinism; no-network
forward; config validation before any weight allocation.

## Evidence experiment: loop-ablation-v1 — verdict LOOP-NEUTRAL `[MEASURED]`

Run 2026-11-26, artifact `data/loop_ablation.json` (1.58 wall-hours):
primary paired deltas CE(loop1) - CE(loop2) = seed11 -0.280,
seed23 -0.014, seed37 +0.418 — mixed signs, so the frozen decision
rule returns LOOP-NEUTRAL. Noise dominated everything: the cross-seed
spread (4.91-6.87 nats) dwarfs the mechanism deltas, ablation
orderings invert across seeds, and every arm was still above the
uniform floor at step 120 (unigram 3.91 / bigram 3.39 on identical
windows) — the arms never left the calibration-recovery regime, as
the measurement-gaps section below predeclared they might. What the
experiment establishes: the mechanism is NOT an obvious large win at
tiny scale — the cheap hypothesis is dead. What it cannot establish:
anything about convergence, scaled init, or scale.

Original protocol text follows.


The architecture's central hypothesis — re-executing the shared loop
block with two-bank attention and damped writes helps — is tested by
`eval/loop_ablation.py` (protocol `loop-ablation-v1`, constants frozen
in the module before the first training result). Four arms, identical
shapes and bitwise-identical per-seed initial weights (pinned by test),
byte-level LM on the pinned docs corpus:

- `loop2` — the architecture as diagrammed
- `loop1` — loop executed once (no re-execution)
- `loop2_nobank` — two passes, no pass-1 bank, no window bank
- `loop2_nodamp` — two passes, gates bypassed (write-through)

Primary predeclared comparison: paired final heldout CE of `loop1`
minus `loop2` across seeds 11/23/37, with a fixed decision rule
(LOOP-SUPPORTED / LOOP-HARMED / LOOP-NEUTRAL). Ablation arms are
descriptive. All arms train the indexer through the distillation
auxiliary only — the attention path cannot (see above). The ablation
knobs live in `LoopTFConfig` (`loop_passes`, `pass2_two_bank`,
`damp_gates`, `indexer_aux`); defaults remain the diagrammed
architecture. Scope is honest by construction: a tiny model on one
small corpus either supports the mechanism at this scale or deletes
the cheap hypothesis — it says nothing direct about the 10B design.

## loop-ablation-v1 measurement gaps (feed a future v2, do not edit v1)

Recorded while v1 runs, so the knowledge survives its artifact:

- v1 trains with library-default init (pinned). Most of its 120 steps are
  spent in the calibration-recovery regime — its verdict reads the
  mechanism's effect on EARLY training dynamics more than asymptotic
  quality. `'scaled'` init is the v2 baseline.
- The heldout curve was still falling steeply at step 120 in the first
  completed arm-seeds — v1 answers at fixed compute, not at convergence.
  v2 needs a budget sized from measured wall-clock, not guesswork.
- v1 records no indexer-distillation loss trajectory and saves no
  checkpoints, so the diagram's trained-division-of-labor claims (beta1
  rising on harder tokens, beta2 opening with training, indexer actually
  learning to predict attention) are untestable from its artifact. v2
  should record aux loss per eval point and save final per-arm weights.
- The loop2-vs-loop1 comparison is parameter-matched, not FLOP-matched —
  re-execution is precisely the architecture's value proposition (more
  compute per token at fixed stored parameters), so this is deliberate.
  A FLOP-matched control is a different object (deeper dense model) and
  remains an open design problem, documented here so nobody claims v1
  isolates 'mechanism' from 'compute' — it can't, by construction.

## Initialization `[MEASURED]`

Library-default init is wrong for this architecture in a measurable way:
`nn.Embedding` defaults to N(0,1), and through the tied LM head initial
logits then carry std ~sqrt(d_model) — measured initial cross-entropy
~116 nats where uniform is ln(512) = 6.24 (`loop-ablation-v1` step-0
evals, 2026-11-26). Training spends its first dozens of steps undoing
this — exactly the norm-insanity the damp gates were designed to avoid.
`LoopTFConfig.init_scheme` therefore defaults to `'scaled'` (embedding
re-initialized N(0, 0.02), the standard tied-head remedy), pinned by
test. `'pytorch'` preserves library-default behavior bit-exactly for
replication of the v1 training freeze, whose harness pins it explicitly.

## Honest limitations

- Reference implementation: the sparse gather is materialized densely,
  so memory is quadratic in sequence length at large T — the opposite
  of the architecture's purpose. Production sparse kernels are `[NOT RUN]`.
- Learned capability is zero: weights are random until a training run
  exists, and no training data, budget, or measured baseline exists for
  this architecture. Nothing here is evidence that looping, two-bank
  attention or damped writes help — those are the operator's hypotheses,
  and the repo's measured-standard for any such claim is a predeclared
  paired comparison against simple baselines.
- The ViT tower is a minimal local reference, not a reproduction of any
  published visual encoder; 'file' inputs are a tokenization concern
  and out of scope.
- The 1M-token context is a configuration bound, not measured quality
  or throughput (same caveat as the K3 backbone).
- Uncertainty about sizing is real: dims not pinned by the diagram need
  an isoFLOP sweep, and the expert thinness/attention density tension
  above may move the operator to change pinned constants instead.

## Separation from authority and evidence

This module produces representations and logits. It connects to no
kernel, ledger, approval or execution machinery, and grants no
authority. If it is ever trained, its outputs remain proposals behind
the same operator gates as every other component.
