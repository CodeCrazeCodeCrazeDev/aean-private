# nad-multiseed-screen-v1 — frozen pre-registration

Status: FROZEN before execution at 2026-12-15T16:55:00+0300. No results have been observed under this protocol at freeze time. Any change to seeds, rungs, elimination or advancement rules after results are observed requires a new protocol id.

Qualification boundary: synthetic validation-only screening. No real-data training, no real-evidence credit, no production authority, no external action, no architecture qualification regardless of outcome.

## Frozen parameters

- Protocol id: `nad-multiseed-screen-v1`
- Tasks: `lagged_interaction`, `regime_switch`, `cross_leadlag`, `noise_control` (unchanged generator, seed-shifted per seed)
- Seeds: (11, 22, 33); model init seed = `seed * 1000 + arm_index`
- Dataset: n=384, seq_len=16, input_dim=4, output_dim=1; chronological 60/20/20 split with embargo; train-only normalization
- Training: Adam lr=3e-3, batch=64, heteroscedastic Gaussian NLL, grad clip 5.0, torch single thread
- Successive-halving rungs: rung 1 = 4 epochs for all five arms; rung 2 = +8 epochs (12 total) for survivors only
- Elimination: after rung 1, rank arms by mean validation MSE averaged across the three designed cells (`lagged_interaction`, `regime_switch`, `cross_leadlag`) and all three seeds. Keep the top 3 of 5 arms (`ceil(5/2)`); the other 2 are eliminated and receive no further training. Eliminated arms are still evaluated and reported at their rung-1 state. `noise_control` is never a selection cell.
- Advancement rule: an arm is flagged `validation_advancement` only if (a) its mean validation MSE across seeds beats every simple baseline (zero_mean, persistence_last_channel, ridge_flat) on at least one designed cell, and (b) noise_control is not its only baseline-beating cell. Test metrics are reported descriptively for all arms; advancement is validation-only and does not constitute confirmation or qualification.
- Noise-only guard: any arm whose only baseline-beating cell is noise_control is automatically marked `noise_control_only_no_advance`.
- Compute disclosure: same epochs/batch/optimizer/input across arms within a rung; per-step cost and parameter counts differ and are reported as Pareto information rather than FLOP-matched. Survivors receive more total compute than eliminated arms by design; this is disclosed in every row via `rung_reached`.
- Checkpoints: final model state for every (task, seed, arm) is written to `NEURAL_ARCHITECTURE_RESEARCH/nad_checkpoints/` as torch state_dict; sha256 of the exact file bytes is recorded per row in the artifact.
- Failure criteria: nonfinite outputs; validation advance claimed on noise_control alone; any real-evidence interpretation; retuning of frozen parameters after seeing results.

## Expected outcomes and decision rule

- If no arm earns `validation_advancement`, record `NO_ARCHITECTURE_ADVANCEMENT`, preserve negative results, and do not retune the same arms without a new mechanistic hypothesis.
- If one or more arms advance, the next step is a confirmation proposal (fresh seeds, matched compute disclosure, persisted checkpoints) — not adoption.
