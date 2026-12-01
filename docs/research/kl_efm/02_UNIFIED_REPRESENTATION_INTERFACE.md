# Unified representation interface

**Proposed.** Reuse Kimi's state encoder and economic heads. Expose the normalized Loop hidden sequence from the existing full-forward path in a later change. Use versioned input field ordering, explicit validity, and a decision-time cutoff outside tensor storage. Require true prefix visibility and reject unsupported mask, width, cache, and experience combinations before computation. Match checkpoint keys and preserve the existing Kimi entry points. Padding, economic field validity and observation provenance need independent tests. See the NAR certificate for gating.

## Existing Kimi boundary reproduction

The tiny route accepts 18, 19 and 20 fields even though the encoder declares 19 identities. Swapping field positions 18 and 19 in a 20-field input changed action logits by only 2.09e-7 because both positions share the last field identity. A NaN in a nominal 19-field input produced non-finite values in all returned tensors. The future interface needs exact width and version validation plus explicit missingness. Detect invalid values before entering the backbone.

Four text tokens and one economic state step advance the cache to position five. An incremental call correctly rejects resubmission of economic state. The one-shot public API appends state after the text argument. A future streaming parity probe must preserve the actual order of text prefix, economic state, and generated tokens.

Reproduce from the repository root with `PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python docs/research/kl_efm/probe_economic_inputs.py`. This probe reconstructs existing behavior. The URI gate has not opened.
