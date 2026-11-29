# NBI-1 qualification

**NOT_RUN. Progression ineligible.** Evidence commit `91a115320864af0857b5e7578bfd7ec5ece8121a`; integration candidate `c125c49e2d43e2a0d73441aedddd148cbfd6906f`. UCR and AST must qualify before the AEAN-EB route can qualify.

## Inventory and measured tradeoffs

| Route | Weights and parameters | Evidence |
|---|---|---|
| Qwen3.5-2B and Qwen2.5-0.5B assist | Retired by `67a25f8`; local snapshot documented at about 4.3 GiB. Exact live tensor count and peak RSS unavailable. | RHI-002 CPU run took 17,444.2 aggregate seconds and scored 0.125–0.167 in the Megaplan summary. RHI-003 chat template improved separation, with 5 of 6 selection cases still wrong per the summary. FounderBench CUDA harness made 136 LLM calls in 1,216.5 seconds. Both Qwen arms passed S3 only. Aggregate evaluation times omit single-request P95 and tokens/sec. |
| Nanbeige | Adapter exists; no shipped snapshot and no qualified learned heads in pinned checkout. | Snapshot and tokenizer-dependent tests fail on the clean branch. No RAM, latency, retention or decision quality measurement for this review. |
| Ranker v2/v3 | Each tracked checkpoint holds 105,262 tensor elements in ranker state, 427,166 bytes on disk. | Loaded safely on CPU. Dedicated policy/value/reward/uncertainty/belief heads exist. Tensor presence proves saved parameters, while independent supervision and marginal skill per head remain unverified. See frozen `evaluation/next-four-v1` and its source. |
| Kimi-style compact and custom EFM | Source and experimental routes exist. No other tracked trained model checkpoint found in the pinned feature checkout. | `docs/KIMI_K3_BACKBONE.md` and `training/pipeline.py`. The proposed ~895.7M seed with vocab 4096 is quarantined; spec's intended decision surface is ≤200M and targeted to ~1.5 GB free RAM. |
| Tiny Loop Transformer | 1,479,542 randomly initialized parameters, 10 stored layers and 14 passes. | One CPU smoke at eight tokens, finite shape 1×8×512, 20.4 ms forward and 244,244 KiB whole child process peak RSS. Token throughput and decoding P95 unmeasured. Offline cache-parity failures block promotion. |
| 10B Loop design | Analytical 9.426B parameters, 78 stored layers and 106 passes. Configuration evidence only. | `docs/LOOP_TRANSFORMER.md` and `scripts/loop_tf_info.py --preset 10b`. No trained checkpoint or proof of target context, production sparsity, multimodality or hardware feasibility. |

The retirement decision follows adverse measured task evidence, poor resource fit and operator choice. Megaplan's older disk notes record a prior state. The provider decision must use the dated withdrawal amendment and source commit. The feature spine's model arm is gated and advisory. There is no verified operational Qwen decision path on this commit.

Kimi delta attention, MLA, sparse retrieval, MoE, gate sharing, cache reuse, attention residuals, typed state and individual heads have source or experimental evidence of mechanics. None has a qualified isolated entrepreneurial effect. Preserve frozen Loop comparisons and research-freeze results. Future work needs provenance-bound training data, pre-outcome features, protected metrics, fresh holdouts and a sufficient number of resolved actions by regime. No defensible numeric sample requirement was measured here. No model download or training occurred.

Acceptance requires a verified provider or explicit disablement, reviewed feasible CPU configuration where applicable, frozen matched ablations, and protected-metric non-inferiority. Peak RAM and latency on the intended Windows laptop and operational decision contribution remain open. See [existing neural measurements](07_EXPERIMENT_REGISTRY.md).

## Historical mechanism measurements

These comparisons are described in the tracked `docs/LOOP_TRANSFORMER.md` and `AGENTS.md`. Several underlying data outputs and training checkpoints are absent from the clean checkout. The audit did not rerun training.

| Mechanism | Historical measurement | Limitation |
|---|---|---|
| Shared second pass after unlooped pretraining | Three seed deltas +0.0179, +0.0032, +0.0090 nats. Mean +0.0100 fell below the 0.02-nat floor. | Fixed-step tiny byte LM. No FLOP-matched or decision-task result. |
| Damp gates and two-bank reads | v2 reports uniformly slight deterioration for the no-damp arm. The measured relationship of first gate to bigram difficulty was negative in all three seeds, around −0.44 to −0.46. | Direction contradicts the design claim. Independent two-bank contribution and long-document answer gain remain unqualified. |
| Distilled sparse indexer | First indexer trained/random ratios 1.43, 1.29 and 1.23 at length 512 after length-48 training. Deeper indexers varied by seed. | The metric measured attention selection. Verified-answer quality remains unmeasured. Current full clean run fails several cache parity comparisons. |
| Embedding normalization and causal convolution | Both supported under their tiny fixed-step cross-entropy rule. | No proof of entrepreneurial value or deployment resource savings. |
| Quantile gate, multi-token prediction and depth attention/DCA | Neutral in the recorded tiny comparisons. | No scale extrapolation. |
| Gated residual writes | Historical mean +0.170 nats in the v4 tiny comparison. | No executed model-removal mechanism or cost benefit established. |
| Separate two-pass GRU decision deliberation | Paired survival deltas −0.104, +0.115, −0.115, −0.083, Holm p ≥ 0.152. The +0.15 requirement missed. | This result belongs to the GRU ranker experiment. |

A defensible next Loop experiment compares reuse, selective refresh and full refresh on independently authored documents and answer evidence. Freeze accuracy/recall non-inferiority margins and end-to-end latency before running. Count unsupported answers and missed abstentions separately. Cache parity is a prerequisite.
