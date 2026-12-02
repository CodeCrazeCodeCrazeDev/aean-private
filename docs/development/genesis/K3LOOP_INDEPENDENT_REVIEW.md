# Independent verification of the unified neural candidate

The Devin branch at `b7b4a3f0f56fe3f0fcb61f5c3703bf5d8f245c2a` implements `ops/unified_core.py:K3LoopTransition`. It combines shared recurrent refinement and a soft-gated network of dense experts over one economic input. The class is a unified transition predictor. It does not incorporate AEAN's KDA/MLA layers, the separate sparse Loop Transformer, or pretrained Qwen weights.

```mermaid
flowchart LR
  X["Economic bins, proposed action, parameters and past actions"] --> E["Economic evidence encoding"]
  E --> L["Shared refinement block, run twice"]
  X --> M["Soft-gated dense experts"]
  L --> S["State residual"]
  M --> A["Action residual"]
  S --> R["Sum residuals"]
  A --> R
  R --> P["PUCT with separate ranker"]
```

The published balanced-data result reached 100% survival in the citizens-only regime, equal to rules in that run. Its combined-shift survival was 83%, against 100% for rules, and all four mean returns were lower. The later on-policy run also failed its frozen acceptance checks. The newer four-seed script had no tracked receipt at the pinned tip.

## Four-seed replay

A deterministic replay of the four-seed harness and a trace-derived history variant used the same initializations, training schedule, policy search and simulator worlds. The candidate changed only the source of prior-action features in training and inference. Quantized-state matching reconstructed histories that disagree with episode histories on **193 of 677 training rows**. The old reconstruction can match later rows or another episode because it uses values as a substitute for temporal identity. At inference, the original path records the proposal, even when simulator constraints can cause a different executed action.

| Synthetic regime | Rules survival | Original K3Loop | Trace history | Rules return | Original return | Trace-history return |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| In distribution | 91.7% | 91.7% | 91.7% | 1.173 | 2.266 | 1.628 |
| Competitor shift | 91.7% | 83.3% | 91.7% | 1.010 | 0.476 | 1.218 |
| Citizens shift | 100.0% | 16.7% | 25.0% | 0.554 | -0.707 | -0.461 |
| Combined shift | 100.0% | 25.0% | 66.7% | 0.552 | -0.625 | 0.202 |

Each regime contains 12 paired simulator episodes. Both arms failed the original non-inferiority, strict survival-win, and return superiority gates. Trace-derived history improves attribution and several outcomes in this run. It does not close the citizen survival gap. Wall times were 24.6 s and 22.1 s. Peak Linux process RAM was 328,300 KiB and 329,620 KiB. The evaluation seeds are reused for this diagnostic and do not form an independent confirmation set.

The compare-branch core and cache selection recorded 48 passing and five failing tests. All five failures are the previously reproduced sparse selector parity failures. No protected Devin sources or policy weights were imported.

## Reproduction

Execute from a detached worktree at the pinned Devin source. The harness writes a simulator receipt under `data/`, so use a scratch worktree. Set `PYTHONPATH=.`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, and `OPENBLAS_NUM_THREADS=1`. Use PyTorch 2.14.1 CPU and Python 3.12.14.

```sh
python /path/to/genesis/replay_k3loop_temporal.py original /tmp/k3-original.json
python /path/to/genesis/replay_k3loop_temporal.py trace /tmp/k3-trace.json
python /path/to/genesis/probe_k3loop_action_effect.py /tmp/k3-action-effects.json
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q -rfsE -p no:cacheprovider tests/test_unified_core.py tests/test_looptf_cache.py tests/test_indexer_gate.py
```

[Protocol](K3LOOP_TEMPORAL_PROTOCOL.md) · [Machine evidence](K3LOOP_INDEPENDENT_RESULTS.json)

## Action-effect prediction

The preregistered mechanism diagnostic used 96 unseen simulator snapshots, scoring PRICE, BUILD and SPEND relative to WAIT at each shared snapshot. Pooled effect RMSE was 0.02780 for persistence and 0.02656 for ridge. One-pass neural errors ranged from 0.03563 to 0.04917. Two passes improved their paired neural arms by approximately 1% to 3%, short of the frozen 5% threshold, and lost to ridge for every seed. This shows that the small improvement from refinement cannot justify the second pass on that objective.

### Direct paired-target training

On a separate set of 96 held-out snapshots, fitting models to residual and paired effect losses changed the result. Ridge scored **0.02595** effect RMSE. One neural pass scored **0.02534–0.02555** across three training seeds, and two passes scored **0.02536–0.02556**. Both beat ridge descriptively by less than 2.4%. Two passes were slightly worse than one pass on every seed. Ridge still had the lowest absolute forecast RMSE at **0.06603**, against **0.06688–0.06930** for the neural arms. The frozen 5% criterion was not met. This comparison has no episode-return evidence, calibrated probabilities, or promotion claim.

The current result supports testing the paired training objective independently of depth. A further depth increase is unsupported by these data. Keep rules and persistence as operational defaults, and ridge as the stronger measured forecast comparator. The constitutional review, UCR lifecycle gate and mandatory regression status are unchanged.

The direct objective probe is `python /path/to/genesis/probe_k3loop_paired_target.py /tmp/k3-paired-target.json` in the same detached worktree and environment.

### Ridge plus a bounded neural correction

The next frozen comparison used 192 held-out snapshots across 64 newly seeded worlds. The candidate adds a 16,847-parameter one-pass neural correction to paired ridge. The standalone neural control has 177,743 parameters. All learned arms used the same data and objective.

| Method | Pooled absolute RMSE | Pooled action-effect RMSE |
| --- | ---: | ---: |
| Paired ridge | 0.07313 | 0.02450 |
| Standalone one pass, three seeds | 0.07517–0.07663 | 0.02490–0.02553 |
| Ridge plus one-pass correction, three seeds | 0.07320–0.07376 | 0.02474–0.02496 |

The absolute forecast non-inferiority requirement passed for all three initializations. The correction increased action-effect error by approximately 1.0–1.9% relative to ridge, so all seeds failed the primary gate. No follow-on policy comparison was executed. This rejects the tested small correction and scale. It does not settle whether a different economic representation carries useful signal.

Reproduce with `python /path/to/genesis/probe_k3loop_ridge_residual.py /tmp/k3loop-ridge-residual.json` under the same detached source and environment. The full probe ran in 9.49 seconds on Linux CPU. [Machine evidence](K3LOOP_RIDGE_RESIDUAL_RESULTS.json)
