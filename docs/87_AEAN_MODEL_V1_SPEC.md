# AEAN model v1 — own-backbone design spec (proposal)

Status: PROPOSED `[NOT RUN]` — operator decision 2026-11-26 retired the
Qwen program (3.5-2B backbone route, 2.5-0.5B assist backend, all
`qwen_colab_*` runners, 4.3 GB local snapshot). This document is the
design input for what replaces it.

> Amendment 2026-11-26: the structured-decision surface skeleton now
> exists as UNTRAINED reference machinery — `aean/typed_decision.py`
> (malformed unrepresentable by construction) + `aean/model_v1.py`
> (K3 backbone composition), 15 tests. Two measured sizing facts:
> the seed preset is ~895.7M params even at vocab 4096 (full-scale
> LatentMoE dominates — over the ≤200M target), so the surface config
> starts at mid scale with a domain vocabulary. Nothing is trained,
> nothing is evaluated, the eval contract below is untouched and unmet.

## What the measurements bought us

Five real-weight interventions on the frozen procurement protocol
(`docs/84_RHI_002_V1.md`) all converged on heldout 0.167 with the only
success arriving via **abstention**, and FounderBench
(`data/founder_bench_v1_qwen_colab.json`) shipped exactly one skill —
S3 openers — out of five for a 2B-class general model. The Phase-2
thesis already says learned computation is justified for *one*
measured sub-problem: ranking actions against adaptive competitors.

Design consequence: AEAN model v1 is **not** a general chat LM. The
failures were a format/capability mismatch between "produce arbitrary
prose that happens to be JSON" and what the system actually needs —
a constrained, auditable decision token stream. v1 makes schema
faithfulness structural instead of prompt-hopeful.

## Roles the model must fill

1. **World-model / decision substrate** — already ours: the K3
   backbone (`aean/model.py`, `blocks.py`, `backbone.py`) with EFM
   heads (belief, action, value, regret, calibration, death, WM
   ensemble). v1 keeps and extends this; it is the measured-justified
   seat of learned computation.
2. **Structured-decision surface** — the thing Qwen failed at:
   emit `DecisionCertificate`-compatible choices (recommend/defer/
   abstain + typed fields) as a *decoding-constrained* output, not
   free-form JSON. The decision over a catalog is a classification
   over candidate IDs plus a small field vocabulary — design for
   that, and "malformed" becomes unrepresentable rather than common.
3. **Draft text assist** (later, gated) — S3-grade drafting only,
   behind the same verify/fallback machinery that already exists.
   Not a v1 requirement.

## Architecture sketch `[EST]`

- Backbone: existing K3 stack, extended with a **typed-decision
  head** — token grammar restricted to the decision schema's field
  names, candidate IDs and scalar literals (decoding mask, not
  prompt instruction). Output that cannot be malformed by
  construction.
- Size target: ≤ ~200 M params for the decision surface — the
  deployment box's 1.5 GB free-RAM gate is a hard constraint
  (`ops/brain.py`); value is in the operator machinery, not scale.
- Tokenizer: domain vocabulary (env fields, product/evidence schema,
  ledger entity aliases) — no borrowed HF tokenizer dependency.
- Uncertainty head stays first-class: abstain-on-empty is the
  measured win pattern, so epistemic output is a required channel,
  not an add-on.

## Training data + leakage rules

- Sources: env episode trajectories, frozen RHI/FounderBench-style
  casesets (dev splits only — heldout stays held out forever),
  venture ledger events with `known_at` provenance.
- Hard rules: temporally-safe splits (Gate-3), inferred/simulated
  labels marked and never presented as observed, no SEC-proxy or
  generated conversations as ground truth.

## Evaluation contract (predeclared)

A v1 candidate earns the slot only by beating the *rules/scripted*
baselines on the same frozen graders — heldout verified_success >
rules arm on `rhi-procurement-v1`, and FounderBench thresholds
predeclared before the run, exactly as WP-C2 required. Malformed-by-
construction removes that failure class; correctness is still
measured, never assumed.

## Non-goals

- No general-language ambition, no chat surface.
- No claim of human-equivalent judgment; the operator loop and
  approval gates are unchanged.
- No remote-code or auto-download anywhere — the seam that
  `aean/hf_route.py` keeps is local-snapshot only.

## Open decisions for the operator

1. Name/version pinning: what protocol id stamps the first v1
   checkpoint (`aean-v1`?) and which config factory registers it.
2. Whether the structured-decision head is trained supervised on
   dev-case + env trajectories first, or bootstrapped through the
   existing scripted provider's labeled outputs (its verdicts are
   ground truth by construction — a clean distillation source).
3. Whether `ops/brain.py`'s retired `local` backend binds to v1
   when it ships, or the decision surface stays inside the world-
   model path only (recommended: decision path first, brain later).

## Agent input on the open decisions (2026-11-28; recommendations only — the decision stays the operator's)

1. **Protocol id**: stamp `aean-v1` only when a candidate *meets the
   eval contract*, not at skeleton time. The frozen-protocol
   convention elsewhere in the repo reserves a protocol id for a
   declared, measured artifact; naming the untrained skeleton v1
   would grant protocol status to random weights.
   `aean-model-v1-skeleton` is already honest. Recommended: name at
   promotion, not before.

2. **Label source**: the measured answer may be "neither, for this
   task." `typed-rhi-v1` `[MEASURED]`: rules heldout 1.0, learned
   typed head 0.667, linear scorer 0.667 — the scripted validator is
   already perfect on this caseset. Distillation to imitate rules
   adds inference cost, not capability; dev-split supervision on ~8
   cases is an overfit/leakage risk against a 6-case heldout. The
   falsification did its job — the learned decision surface is not
   justified on procurement. If v1 training proceeds anyway (for the
   K3/EFM action-ranking seat where learned computation IS
   measured-justified), scripted-provider labels are the clean
   source: ground truth by construction, free, and cannot leak.
   Recommended: do not train the procurement decision head; the
   open training question belongs to the ranking substrate, not
   this surface.

3. **Brain binding**: keep the decision surface inside the
   world-model path (the doc's own recommendation stands). The
   `local` backend retired on a *measured* capability failure;
   binding a new unvalidated surface to `ops/brain.py` re-couples an
   unproven component to the operational seam. Revisit only after
   the eval contract is met on frozen graders.

Related machinery landed since the spec: non-finite input handling
is now constructive at every consumer of model outputs —
`typed_decision` (abstain + `nonfinite_channel_state` basis),
`sandbox_decide` gates (fail closed), `worldsim`/planner
(`UnmeasurableFutures` → auditable defer/escalate), `error_engine`
(flagged record, no EMA poison), `aecs.choose` (non-finite score =
unsafe), `generate` (stop at bound). The v1 surface inherits all of
it by construction.
