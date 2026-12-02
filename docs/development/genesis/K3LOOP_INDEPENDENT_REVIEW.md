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

### Decision headroom and direct six-step values

The exact simulator probe evaluated 192 snapshots. The rules action and four fixed alternatives shared identical starting states and random-number states. The maximum mean six-step gain over rules by regime was 0.0714, 0.0745, 0.2042 and 0.1853, compared with one-step gains of 0.0047, 0.0071, 0.0040 and 0.0069. The oracle changed its selected action between horizons at 77% of citizens-shift snapshots and 75% under combined shift. This identifies delayed decision signal in the simulator. The oracle has privileged state and outcome access, and these gains are not a deployable policy result.

Reproduce with `python /path/to/genesis/probe_k3loop_decision_headroom.py /tmp/k3-headroom.json` in the pinned source checkout. [Headroom results](K3LOOP_DECISION_HEADROOM_RESULTS.json)

The direct-value model has 34,119 parameters. Its frozen snapshot screen used 191 held-out decision points. Mean oracle regret was 0.09212 for rules, 0.05182 for paired ridge, and 0.04098–0.04212 across three neural training seeds. All three neural arms passed the 5% pooled regret-improvement gate and the per-regime regret margin. Snapshot decisions were taken from rules-guided trajectories. That evaluation cannot establish what happens when the candidate visits states created by its own choices. [Snapshot results](K3LOOP_DIRECT_VALUE_RESULTS.json)

Reproduce with `python /path/to/genesis/probe_k3loop_direct_value.py /tmp/k3-direct-value.json`. The follow-up uses `python /path/to/genesis/confirm_k3loop_direct_policy.py /tmp/k3-policy.json`. Both use the original pinned Devin checkout and the offline environment documented above.

#### Full-episode result

All three neural seeds failed both comparisons on 192 fresh paired worlds. Mean return was **0.868–0.999 lower than rules** and **0.385–0.516 lower than ridge**. All per-regime safety screens failed. Neural survival in the combined-shift regime was 33.3%, compared with 75.0% for ridge and 83.3% for rules. The failure appeared when the selector controlled its own trajectory. The snapshot improvement did not transfer to the full episode. This run does not isolate which action sequence or distribution change drove the failure.

Reject unrestricted deployment of the direct-value selector. Preserve rules and persistence as operating defaults. A useful follow-up is to measure state visitation, chosen actions and delayed outcomes before proposing a new controller. No provider, authorization path, or promotion state changed. [Paired episode results](K3LOOP_DIRECT_POLICY_RESULTS.json)

### Full-episode failure trace

Replaying the exposed confirmation set with instrumentation reproduced all original world-level returns and survival outcomes. The three neural arms diverged from rules in all 192 worlds, with median first divergence at month zero. PRICE was the first alternative in 182–192 worlds per seed and represented approximately 75–99% of executed neural actions. Ridge also strongly favored PRICE. Rules never selected PRICE in this sample.

Choosing the first neural alternative once and then following rules improved simulated six-step return on average by approximately 0.075–0.077 over taking the rules action immediately. The unrestricted selectors nevertheless lost over entire episodes. This distinguishes a locally promising first override from the repeated-use policy. The trace does not prove that repeated pricing alone caused the losses. A separate experiment can compare a single bounded override with unrestricted selection on new worlds.

Reproduce in the same detached checkout with `python /path/to/genesis/trace_k3loop_policy_divergence.py /tmp/k3-divergence.json`. The raw traces include only simulator states and decisions. The published summary includes a raw trace fingerprint. [Replay summary](K3LOOP_POLICY_DIVERGENCE_RESULTS.json)

### Single-override confirmation

On 192 fresh paired worlds, limiting each learned arm to one opening action raised mean returns over rules by 0.795–0.841. Each neural seed cleared the comparison with rules. Against equally bounded ridge, the neural mean deltas were −0.00264, −0.04592, and 0.00000. All failed the two-control gate. An exposed-set diagnostic using the fixed opening action `PRICE(0.2)` followed by rules matched the bounded ridge world-level returns and survival in 192/192 worlds. The improvement over rules therefore does not establish a contribution from neural computation in this test.

Reproduce with `python /path/to/genesis/confirm_k3loop_direct_policy.py /tmp/k3loop-single-override.json --first-month-only --world-seed 982000 --axes-seed 983000`. For the exposed-set diagnostic, replace the learned selector with `(0, [0.2, 0.0, 0.0, 0.0])` when `env.state.month == 0` and use `rules_policy(env)` thereafter. Use the same seeds, axes and horizon. This is a comparison result, not an operational recommendation for the opening action. [Paired results](K3LOOP_SINGLE_OVERRIDE_RESULTS.json)

### Adaptive opening choices

A privileged simulator oracle gained 0.610 mean 24-step return over the best fixed development action on 128 held-out worlds. This justified a separate test of whether observable features contain useful signal. The learned comparison used 192 other held-out worlds and fit the fixed comparator using training worlds only.

The fixed comparator and ridge chose PRICE(0.2) in all 192 worlds. One neural seed switched some in-distribution and competitor-shift worlds to PRICE(0.35), improving pooled return by 0.111 over fixed and ridge (one-sided adjusted bootstrap lower bound 0.011). The other two seeds exactly matched fixed and ridge. All seeds failed the survival screen against rules in the citizens shift, where survival fell from 93.75% to 87.50%. The candidate failed the frozen gate. The ridge comparator included action intercepts but no explicit state-by-action interactions. A stronger statistical ablation could test whether the positive seed's behavior needs a neural model.

Reproduce with `python /path/to/genesis/probe_k3loop_opening_ceiling.py /tmp/k3loop-opening-ceiling.json` and `python /path/to/genesis/confirm_k3loop_adaptive_opening.py /tmp/k3loop-adaptive-opening.json` in the pinned checkout. [Ceiling results](K3LOOP_OPENING_CEILING_RESULTS.json) · [Adaptive comparison](K3LOOP_ADAPTIVE_OPENING_RESULTS.json)

#### Stronger statistical control

With 192 fresh held-out worlds and the same training data, interaction ridge gained 0.135 pooled mean return over additive ridge. The three neural seeds trailed interaction ridge by 0.030, 0.135 and 0.135, and all failed the frozen superiority gate. The return advantage from the prior positive seed did not survive the stronger statistical comparison. Interaction ridge itself also trailed rules in in-distribution return by about 0.176, so this diagnostic does not support changing operating defaults.

Reproduce with `python /path/to/genesis/confirm_k3loop_adaptive_opening.py /tmp/k3loop-interaction-ridge.json --holdout-seed 988000 --interaction-control`. [Full paired evidence](K3LOOP_INTERACTION_RIDGE_RESULTS.json)

## Delayed effects outside the opening-policy family

The 6,825-parameter GRU shares a sequence encoder across three intervention heads. It forecasts normalized six-step effects on cash, product quality and revenue, relative to WAIT, from six observed rows and executed actions. Targets come from paired simulator rollouts. Controls use the identical observable histories. The original probe scored 186 held-out snapshots. Pooled effect RMSE was 0.04435 for zero effects, 0.03827 for ridge and 0.03767–0.03825 across the three GRU seeds. All fell short of the frozen 5% improvement requirement. In-distribution non-inferiority failed for two seeds. These are synthetic paired state forecasts, with no closed-loop policy result.

The data-dose test used 1,125 training snapshots and 374 fresh held-out snapshots. The strongest pooled comparator was compact-history ridge at **0.03704** RMSE. GRU errors were **0.03706–0.03751**. The additional data did not produce a neural win. The tested sequence architecture remains unqualified. A future sequence comparison has to justify a materially different information source or inductive bias.

From the pinned detached source, use `python /path/to/genesis/probe_delayed_sequence_forecasts.py /tmp/delayed-effect.json` and repeat with `--data-dose` and a separate output path. [Initial results](K3LOOP_DELAYED_EFFECT_RESULTS.json) · [Data-dose results](K3LOOP_DELAYED_EFFECT_DOSE_RESULTS.json)

### Observable commitments

An isolated fixture confirmed that the commitment estimate uses cash observed before the executed action and lands in the correct dated slot. On 373 fresh held-out snapshots, compact-history ridge scored 0.03766 pooled RMSE. Ridge with explicit commitment features scored 0.03824. The 3,241-parameter neural model using those same features scored 0.03758–0.03869 across three seeds. The best neural seed improved on compact-history ridge by about 0.21%, and no seed reached the frozen 5% threshold. The reconstructed features estimate spending commitments. They do not recover exact settlement timing or the simulator's outstanding queue.

Reproduce in the pinned detached checkout with `python /path/to/genesis/probe_delayed_commitment_forecasts.py /tmp/genesis-delayed-commitments.json`. [Measured results](K3LOOP_DELAYED_COMMITMENT_RESULTS.json)

### Delayed-effect error decomposition

The diagnostic exactly reproduced the commitment experiment's baseline and neural errors on its already exposed worlds. No individual action/target pair improved by 5% across all three seeds. Cash accounted for 51.0% of compact ridge's squared error, product quality for 47.9%, and revenue for about 1.2%. Neural errors on BUILD and SPEND quality were consistently worse than ridge. The aggregate result does not conceal a robust win on any of the nine reported channels. This is an exposed comparison, so it does not supply fresh evidence for choosing a new target or threshold.

Reproduce the breakdown with the same commitment command and `--channel-diagnostic`. [Channel metrics](K3LOOP_DELAYED_CHANNEL_DIAGNOSTIC.json)
