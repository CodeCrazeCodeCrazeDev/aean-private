# Sleep framework — transferable principles for AEAN

Source: Google Research blog, "The sleep framework: A new way for LLMs to
retain knowledge in continual learning" (Behrouz, Hashemi, Javanmard,
Mirrokni; Oct 27 2026; arXiv:2606.03979). This file extracts the
*transferable principles* and maps them onto this repository. It is an
analysis, not a component: nothing here is implemented unless a `[MEASURED]`
or `[REPO]` tag says so. The paper's benchmark numbers are self-reported
(unnamed base model, no sleep-phase cost accounting, favorable benchmark
selection) — treat them as motivation for the principles, not evidence they
work here.

## The framework in one paragraph

Replace the train/inference split with a periodic lifecycle. **Wake:** the
model interacts and buffers fragile short-term memory (high-frequency /
in-context). **Sleep:** no new input; two offline stages run —
(1) *consolidation*: expand capacity with new low-rank MoE experts written
into stable low-frequency blocks (grow, don't overwrite), then distill
short-term memory upward into them via on-policy generalized distillation
plus an RL imitation reward, then reset the transient tier (*pruning*);
(2) *dreaming*: generate synthetic practice samples with randomly-activated
experts, filter them by gradient-based data selection, SFT on the survivors,
and measure whether downstream performance actually improved.

## Principles, mapped

### P1 — Separate acting from learning: a distinct offline consolidation phase
Paper: sleep pauses input; consolidation is a scheduled post-training job,
not interleaved updates.
AEAN: wake = `scripts/venture_cycle.py` / evidence ingest / draft-only
recommendations. There is currently **no scheduled sleep job**: error
analysis, dataset rebuilds, consolidation and candidate training are all
operator-invoked ad hoc. `[REPO]`
Transfer: a `scripts/sleep_cycle.py` [NOT RUN] that runs the offline stages
below end-to-end and emits one report. Zero external actions; promotion
still requires the operator (eval_track `promotions.jsonl` already records
recommendations and never applies weights).

### P2 — Two memory tiers with one-directional transfer
Paper: fragile high-frequency memory → stable low-frequency memory; never
implicitly back. The tiers differ in volatility, not just size.
AEAN: partially present `[REPO]` — `ops/memory.py` (MEM-X) already has
episodic → semantic `consolidate()` with `generalizes` links back to source
episodes, and `aean/memory.py` versions beliefs instead of overwriting.
Missing: an explicit *transient tier* (session scratch/context) that is
reset on a schedule, and a rule that consolidation may **never upgrade
epistemic status** — a `simulated`/`inferred` episode must produce a
`simulated`/`inferred` semantic memory. `consolidate()` currently stamps
`provenance="consolidation"`; the epistemic floor of the worst source should
propagate.

### P3 — Grow capacity; never overwrite the old to learn the new
Paper: new knowledge goes into newly unlocked low-rank experts; old
parameters untouched — the structural answer to catastrophic forgetting.
AEAN: already the operating discipline at the *system* level `[REPO]` —
append-only JSONL ledger, versioned beliefs, `generalizes` links instead of
mutation, new checkpoints as new eval-track arms rather than in-place edits.
At the *weight* level it is untested here: venture- or regime-specific
low-rank adapters/experts on top of a frozen shared core is the honest
analog, gated through `scripts/eval_track.py`. `[NOT RUN]`

### P4 — Consolidation is compression, not copying
Paper: knowledge seeding is framed as structured low-rank compression —
keep the directions that preserve behavior and meaning, drop the rest.
AEAN: `consolidate()` clusters episodes into one semantic memory `[REPO]`,
but there is no fidelity check: nothing measures what the compression lost.
Transfer: after consolidation, a *replay test* — the consolidated memory
must answer the probe questions its source episodes answered (the replay
gate the project rules already demand for decision-to-outcome audits).
Divergence = failed consolidation; keep episodes, mark the semantic memory
suspect. `[NOT RUN]`

### P5 — Train on your own trajectories (on-policy distillation)
Paper: student learns teacher feedback on **self-sampled** sequences —
closing the gap between training distribution and inference distribution.
AEAN analog: train ranker/WM on the system's own recorded decision
trajectories and realized prediction errors — `aean/error_engine.py`
already logs prediction-vs-realized and emits error-priority retraining
weights `[REPO]`; `collect_cf_pairs`/`pretrain_ranker_pairwise`
(ranker-ordering protocol) is a working instance of learning from the
system's own counterfactual branches `[MEASURED: cf=8 demoted at w=0.6]`.
Guardrail (already a project rule): own-trajectory data can prioritize
training, but `simulated` outcomes stay out of supervised labels unless
explicitly run as a noisy-proxy task.

### P6 — Select what to keep by semantic/task value, not surface fidelity
Paper: LTI rewards meaning preservation (semantic + Levenshtein similarity),
not token-probability matching — changes *what counts as worth storing*.
AEAN: MEM-X admission control already scores memories on
novelty/importance/causal/failure/surprise/contradiction `[REPO]` — the same
principle at the write gate. Transfer: reuse that scorer to rank
**consolidation candidates** (which episodes are worth compressing) instead
of consolidating on a timer alone. `[NOT RUN]`

### P7 — Prune the transient tier only after verified transfer
Paper: high-frequency parameters are reset *after* consolidation completes,
freeing capacity for the next wake phase.
AEAN: applies to scratch/context/caches — **never to the ledger or raw
evidence** (project rules require replayable provenance). The paper accepts
irreversible pruning; AEAN should not: pruning = dropping volatile working
state whose content is provably consolidated or safely discardable.
Deleting anything epistemic requires the same protections as
`ops/customer.py`'s consolidation cascade (which already deletes dependent
consolidations on erasure). `[REPO]`

### P8 — Dreaming = synthetic scenarios + selection + *measured* improvement
Paper: generate practice samples, filter by gradient signal, SFT on
survivors, then **evaluate whether downstream tasks actually improved**.
AEAN: worldsim/sandbox counterfactuals and `causal_discover.py` edge
proposals are the dreaming substrate `[REPO]`; the missing piece the paper
gets right is the closing step — every dream-derived change is promoted
only through a held-out measured comparison (canonical_verdict /
eval_track / forecast_baselines), exactly the "counterfactual simulation for
prioritization, not proof" rule. The failure mode to import *as a warning*:
a loop that trains on self-generated data has no safety filter —
gradient-based selection optimizes signal, not truth; it will happily
amplify the model's own errors. Dream output is a hypothesis generator,
full stop.

### P9 — Force recombination: random expert activation
Paper: randomly activating unusual experts forces cross-domain mixing and
surfaces latent patterns that wake-time data never produces.
AEAN analog: perturbation diversity in candidate generation — random
regime/regime-mix rollouts in sandbox, cross-sector evidence pairing in
`ops/research*`, stochastic policy perturbation in PUCT priors. Cheap
version: `aean/active.py` already ranks probes by epistemic value; add a
budgeted fraction of *random* probes so exploration isn't fully
exploitation-driven. `[NOT RUN]`

### P10 — Self-modification inside a fixed, human-ruled frame
Paper: everything runs in a fixed architecture under human-defined training
rules — "self-improvement" is an automated post-training loop, not
unbounded self-rewriting.
AEAN: already the architecture `[REPO]` — `ops/self_improve.py` has
immutable eval contracts, capability-delta vectors, collateral-damage
measurement, DO-NOTHING as a first-class outcome, staged
candidate→canary→promote/rollback, and a control plane the loop can never
grant itself. This is the principle AEAN embodies most completely; the
sleep framing adds the *scheduling* (a periodic cycle) rather than the
permissioning.

### P11 — The phase boundary itself is a safety seam
Paper-implied, underused there: sleep is when input is *stopped*. For an
operator-controlled system, the sleep boundary is the natural place for
things that must not race with live decisions: checkpoint freezing,
ledger reconciliation (`jsonl_bridge` already reconciles after each
command `[REPO]`), calibration audits, regression-set runs. Sleep =
quiescent state = safe mutation window. This maps directly onto layered
autonomy: sleep-phase work is L2 (sandboxed) by default; any promotion
requesting L3 waits for operator wake-time review.

## Deferred: weight-level continual learning (hardware gate)

Not rejected — **deferred behind explicit preconditions**. MoE expert
expansion, GKD and RL-imitation at LLM scale are infeasible on the Yoga 11e
CPU box `[MEASURED: 3B training infeasible ≥6× EST]`, and the repo's own
measurements argue against ungated weight updates (neural WM loses to
persistence on 17–18/19 fields; uncertainty head lags ~5 steps; "defer
under shift" gate NOT met). When hardware arrives, weight-level
consolidation enters through the same gates as everything else:

**Preconditions (all must hold before the first weight-level sleep):**
1. **Hardware:** enough compute for candidate-scale training runs (CUDA
   or equivalent); verified by `scripts/device_audit.py` plus an actual
   training benchmark, not a static check.
2. **Forgetting regression set:** `[MEASURED — exists]` 
   `scripts/forgetting_regression.py` (`forgetting-suite-v1`) freezes a
   seeded synthetic-economy battery (forecast mean miss + gap-vs-
   persistence + per-field max regression across aggregate/ToM/citizens
   configs) against a sha256-pinned baseline checkpoint
   (`data/forgetting_suite.json`, frozen on `bakeoff_ckpt_19f.pt`).
   `run` emits pass/regress verdicts; a regress blocks promotion review.
   Frozen baseline [MEASURED]: neural mean miss 0.31/0.36/0.44 across
   the three configs, gap-vs-persistence 0.22/0.26/0.27 — the gate is
   that gaps must not widen, not that they must close.
3. **Defer-under-shift gate met:** NOT met. `ranker_defer` gates the
   *marked* citizen regime (canonical promotion, citizens exact-ties by
   construction) `[MEASURED]`. For the generic unmarked case,
   `scripts/defer_shift_probe.py --detect-only` (`defer-shift-v1`,
   20 eps × 16 steps × 2 regimes, rules-driven) measured a calibrated
   ridge-residual CUSUM firing in **0.75 of episodes in BOTH**
   in-dist and shifted regimes (first hit ~8.7 vs ~8.9) — the detector
   detects nothing; residual noise dominates the shift signal
   `[MEASURED, data/defer_shift_detect.json]`. Follow-up: a learned
   discriminator on transition features [f_t, Δf_t] was ALSO measured
   — per-transition firing 0.20/0.20, episode-mean firing 0.00/0.00
   (the 99th-pct in-dist threshold exceeds every shifted episode mean)
   `[MEASURED]`. The shift is consequential (survival 0.90→0.80,
   return +0.24→+0.07) but its transition footprint is below the
   detectability floor of single-episode statistics at h=16 under
   rules. Three detector classes tried and failed: ridge-residual
   CUSUM, supervised transition discriminator, episode-mean
   aggregation. What this rules OUT for generic defer: cheap
   single-episode signals. What remains: marked channels (work),
   outcome-level aggregation over more steps/episodes, or the unc
   head (lags ~5 steps but is the only signal that DID separate
   regimes historically — 0.29 vs 0.85). h=32 rerun: disc P-gap grew
   0.065→0.16 (signal compounds with horizon as predicted) but in-dist
   episode-mean tail (99th pct 0.896) still swallows it — needs longer
   horizon, more training data, or a stronger spec distance
   `[MEASURED, data/defer_shift_detect_h32.json]`. Fourth detector
   measured: the unc head itself is SILENT in both regimes on this
   spec-param shift (0.00/0.00 — the shift it separated was citizens'
   reward noise, not all dynamics change) `[MEASURED]`. Four detector
   classes exhausted; the only defer signals that work are the marked
   observable channel and, in principle, multi-episode outcome
   aggregation. Probe now writes incremental per-regime reports —
   prior full runs died silently on this box and lost everything.
4. **Architecture analog:** `[MEASURED — built]` `aean/adapter.py`:
   `LinearAdapter` wraps named Linears (y = Wx + α/r·BAx, B zero-init
   so adaptation starts identity), `attach()` freezes every base
   parameter, adapter weights save to their own file, `merge()` is an
   explicit promotion-only fold into a NEW checkpoint. Measured probe
   `scripts/adapter_probe.py` (`adapter-probe-v1`): rank-8 adapter on
   `wm_head` (3,456 params) trained on citizens-regime transitions —
   base .pt untouched; measured target-regime delta −0.0199 mean miss
   with a per-field regression (comp_px +0.09) — the collateral signal
   the field-max gate exists to catch `[MEASURED, data/adapter_probe.json]`.
5. **Truth filter on self-generated data:** dreaming output can
   prioritize experiments but stays out of supervised labels unless run
   explicitly as a noisy-proxy task (existing project rule).

At small scale the *scheduling* is already in place: the sleep cycle's
candidate stage (eval_track, recommendation-only promotion) is the
protocol weight-level updates will plug into.

## What does NOT transfer

- **The paper's numbers.** Unnamed base model, no sleep-phase compute cost,
  no old-task retention number on SQuAD, benchmark selection favoring the
  Hope architecture's strengths. No claim here inherits them.
- **"Self-improvement" as evidence.** A sleep cycle that produces a better
  eval-track score is a candidate, not an improvement; promotion rules are
  unchanged.
- **Irreversible pruning of evidence.** The paper resets transient
  parameters freely; AEAN's ledger and raw evidence are never the
  transient tier.

## Implemented: `scripts/sleep_cycle.py` (`sleep-cycle-v1`) `[MEASURED]`

One script, six deterministic stages, all offline, all logged:

1. **Reconcile** — `jsonl_bridge` venture JSONL → kernel store +
   post-import check (no missing artifacts, no auto-verified reports).
2. **Attribute** — report provenance/status counts + workspace
   prediction-vs-result errors.
3. **Consolidate** — MEM-X episodic→semantic with epistemic-floor
   propagation (`EPISTEMIC_FLOOR` in `ops/memory.py`: a counterfactual
   or proxy source drags the semantic claim down to its level;
   consolidation is capped at `inferred` regardless of source strength)
   plus `consolidation_fidelity()`, a replay check that flags any
   compression that lost an episode's content.
4. **Rebuild** — time-safe dataset export: reports with
   `known_at <= --as-of` only, future reports withheld and counted.
5. **Candidate** — opt-in (`--candidate KIND`): one eval_track
   candidate arm via subprocess; skipped by default.
6. **Prune + report** — integrity audit + lowest-retention list as
   recommendations only; `deletions: 0` — the ledger and raw evidence
   are never the transient tier. Report carries
   `external_actions: 0` and a `no_action`/`operator_review`
   recommendation with named reasons.

    PYTHONPATH=. python scripts/sleep_cycle.py --db <kernel.sqlite> \
        --venture <name> --jsonl <workspace.jsonl> [--candidate gru]

Tested (`tests/test_sleep_cycle.py`): floor propagation, inference
ceiling, confidence floor, fidelity catch, end-to-end run, idempotent
reconcile, no re-consolidation, time-safe rebuild, tampered-chain
rejection. `[MEASURED: 11 tests green]`

Exit gate for calling it real: a sleep cycle runs end-to-end on the
reply-time venture, the report replays against the ledger, a forgetting
regression set shows no degradation, and every field in the report carries
its provenance label.
