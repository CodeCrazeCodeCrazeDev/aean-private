# Task-3 source-review findings: final disposition [2026-12-04]

1. A1 omitted from unrolled finiteness check — CONFIRMED, FIXED
   (A1 now validated; silent chain-input corruption impossible)
2. insufficient-transition early returns bypass zero-step gate —
   CONFIRMED, FIXED (explicit last_train_insufficient_data flag +
   steps_ok=0; callers cannot confuse no-training with success)
3. fresh AdamW does not guarantee optimizer-state integrity —
   REJECTED_WITH_EVIDENCE: fresh construction means optimizer state is
   built exclusively from validated-finite-gradient steps; finite grads
   imply finite exp_avg/exp_avg_sq. No persistent optimizer state exists
   across calls to corrupt.
4. candidate isolation is caller responsibility — CONFIRMED as design
   constraint; battery test verifies reference immutability under
   copy-training; contract documented: train only deepcopies. An
   in-place training accident is detectable post-hoc via parameter
   comparison but not prevented — accepted residual risk (callers in
   all experiment harnesses use fresh torch.load per arm).
5. inference-side variance potentially unbounded — CONFIRMED-PARTIAL:
   measured frozen-checkpoint logvar range [-9.38,-0.43] (moderate);
   no inference clamp applied (would alter frozen semantics — prohibited);
   mitigated by post-training inference-output validation requirement.
6. finite sample weights not necessarily valid — CONFIRMED, FIXED
   (positive-weight validation both routes)
7. skipped batches distort effective coverage — CONFIRMED, FIXED
   (last_train_coverage recorded; stress battery values ~1.0 at healthy
   operation)
8. unrolled chains rely on obs matching — CONFIRMED as limitation, NOT
   fixed: exact-float obs-tuple linking can falsely chain across episodes
   (identical month-0 states) and resolves ambiguity arbitrarily.
   Unrolled route excluded from all experiment arms until episode-id
   provenance is implemented in collection. Recorded as data-integrity
   debt; does not affect train_pairs (no chaining).
9. finite params/clamped outputs don't validate intermediates —
   CONFIRMED as limitation; partially mitigated by inference-output
   validation in battery; full multi-step intermediate validation open.

NS12 addendum: clamp saturation measured 45.5% at [-8,8] floor (severe
distortion), widened to [-11,8] from measured natural range (-9.38);
post-fix saturation 0.0/8 seeds. Inference semantics untouched.
