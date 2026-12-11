# Ecosystem architect v1 — layered architecture design (parallel track, no authority)

Date: 2026-11-26. Status: **design-only** `[NOT RUN]` — no implementation,
no new component, no authority change. Placement: parallel no-authority
track under `docs/MEGAPLAN_V2.md` §8; it does **not** displace Stage S1,
which stays the critical path. Operator-approved in session 2026-11-26.

Evidence labels per `.devin/rules/ai-entrepreneur-direction.md`:
`[MEASURED]` run in this workspace · `[REPO]` verified by reading code ·
`[USER]` operator-reported · `[EST]` unmeasured estimate · `[NOT RUN]`
proposed · `[external]` vendor/publisher claim, not verified here.

## Outcome

A target architecture for AEAN as an autonomous AI economic ecosystem
architect, derived from mechanisms in six reference systems
(Kimi K3.1, DeepSeek V4 Flash, GLM-5.4, Inkling, Fable 5.2, Astra) and
bounded by what this repository has measured. Every borrowed mechanism is
placed at system level — memory, deliberation, runtime, ecosystem
structure — not as model scale. Each proposed layer carries a predeclared
experiment that can delete it. Nothing in this document grants execution
authority or revises the operating policy.

## 1. What constrains the design `[MEASURED]`/`[REPO]`

- Canonical verdict v1 is NO-ADVANCE: rules + VoI probe stay the operating
  policy; the neural transition loses to persistence on 1-step forecasting
  (miss 0.30–0.49 vs 0.08–0.14) and no learned component beats rules by
  the +0.15 survival bar. Learned computation is currently justified for
  exactly one measured sub-problem — ranking actions against adaptive
  competitors. (`docs/PLAN_STATUS.md`, `data/canonical_verdict.json`)
- Stage S1 is blocked on operator inputs (Netlify site ID, warm contacts,
  cockpit approvals), not on any missing architecture. `[REPO]`
- The deployment box has no CUDA and 8.47 GB RAM; experiments are capped
  at 2 CPU-hours each by the Phase-2 protocol. `[MEASURED]`
- The operator retired the Qwen program on 2026-11-26/27 and
  `docs/87_AEAN_MODEL_V1_SPEC.md` proposes the own-backbone decision
  surface. This document is the system-level complement: doc 87 covers
  the decision-token substrate; this document covers the layers around
  it. Neither is built. `[REPO]`
- AEAN already has ~90 design documents. The scarce resource is real
  dated outcomes, not framings. This design therefore exists mainly to
  (a) place borrowed mechanisms where the measured evidence says they
  could matter, and (b) predeclare the experiments that can delete them,
  so future work does not re-derive or overclaim them.

## 2. Inspiration → mechanism → AEAN translation

All mechanism descriptions are `[external]` vendor/publisher claims
unless marked `[REPO]`; none is evidence the mechanism transfers.

| Source | Mechanism (as published) | AEAN translation |
|---|---|---|
| DeepSeek V4 Flash | Hybrid attention: sliding window ∪ compressed-sparse entries gathered by a learned index, plus heavily compressed layers; frozen hash routing in the earliest layers | Three-tier memory over the ledger: recent window / index-retrieved raw evidence / always-loaded digest; deterministic routing before any learned router |
| GLM-5.4 | A shared block of decoder layers is executed twice (loop transformer); published failure mode is overlong reasoning loops | Deliberation block re-run over its own first-pass evidence, hard-capped at two passes with VoI halting — the loop is a deliberation cycle, not layer weights |
| Inkling | Text/image/audio projected into one shared hidden space; mostly local attention layers with periodic global ones | One typed observation space (`observation-v1`) for every source; per-venture local loops with a periodic cross-venture ecosystem pass |
| Astra (GPT-6 Astra) | Async tool calls (issue and continue), mid-turn steering, root agent with parallel subagents, effort levels | Event-driven runtime: approvals are async calls; operator steering events; bounded no-authority sub-workers; effort scaled to decision stakes |
| Kimi K3.1 | KDA/Gated-MLA hybrid attention, latent MoE — already the local `kimi_k3_compact` backbone; external endpoint exists behind `ops/brain.py` opt-in `[REPO]` | Stays an optional drafting/reasoning brain behind brain backends; no authority, budget-capped |
| Fable 5.2 | Internals are not public | Only working habits, already repo rules: verify before claiming, evidence labels, calibrated abstention, bounded parallel work |

What is deliberately **not** borrowed: parameter scale, million-token
contexts, multimodal towers, marathon reasoning. On this hardware and at
this evidence stage they would cost everything and measure nothing
`[EST]`.

## 3. The architecture: one spine, five layers

```text
L5  Ecosystem architect   venture graph, mechanism proposals, portfolio view
L4  Async runtime         root planner + bounded sub-workers, steering events
L3  Looped deliberation   hypotheses -> forecast -> challenge, 2 passes max
L2  Tiered memory         recent window | indexed raw evidence | pinned digest
L1  Observation space     every source -> observation-v1, provenance + known_at
L0  Spine (unchanged)     kernel, hash-chained ledger, approvals, receipts
```

**L0 — Spine (unchanged).** The append-only hash-chained evidence ledger
is the only source of truth; cognition proposes, the kernel disposes
(`docs/22_ONE_SPINE_FOUR_FACES.md`). No layer above can grant authority,
spend, send, deploy or mutate external state. Field-level provenance
(`observed`/`reported_by_source`/`inferred`/`simulated`/`counterfactual`/
`proxy`/`missing`) with `known_at` is preserved end-to-end. `[REPO]`

**L1 — Observation space.** Closes the existing "universal adapter
required" gap named in `docs/38_COGNITIVE_ARCHITECTURE_AS_BUILT_V1.md`:
email replies, web snapshots, interview notes, metrics, provider receipts
all land as one typed observation record carrying source, retrieval time,
quality flags and provenance. This is the Inkling lesson applied at the
type level: one shared input space instead of per-source improvisation.
Build only when S2 produces real records to adapt `[NOT RUN]`.

**L2 — Tiered memory.** Three tiers over the ledger, mirroring the
V4-Flash attention zoo at system level:

1. *window* — the venture's most recent events, always in context;
2. *indexed raw evidence* — top-k retrieval through the existing
   `aean/retrieval.py` corpus machinery, never summarized away;
3. *digest* — a compact per-venture state summary that is always loaded.

Digests are derived views that carry hashes of the exact events they
compress; a digest whose sources fail verification is invalid, never a
fact. Routing to tiers is deterministic (recency, explicit pinning,
index score) before any learned router is considered — the hash-routing
lesson. `[NOT RUN]`

**L3 — Looped deliberation.** One deliberation block —
hypothesize → forecast against baselines → adversarial challenge —
run at most twice: the second pass sees only what the first pass
selected plus the adversary's challenges. Halting is VoI-based with the
hard cap, because GLM-5.4's published failure mode (marathon loops) is
exactly what an uncapped loop imports. Effort scales with decision
stakes and validated fidelity, per the owner brief. Where a learned
ranker participates, it is the doc-87 decision surface or the measured
GRU head-module — and only within the slots evidence has earned.
`[NOT RUN]`

**L4 — Async runtime.** The Astra lesson, mapped onto machinery that
already exists: an approval request is an async tool call — it returns
an id and the loop continues on independent branches instead of blocking
(`ops/approvals.py` is already exactly this shape). Operator corrections
arrive as steering events recorded in the ledger. Sub-workers (research,
adversary, verifier, forecaster) run bounded CPU budgets, return drafts
only, and hold no authority. This layer is mostly a discipline
formalization over `ops/founder_tick.py`, `ops/brain_jobs.py` and the
approvals queue rather than new machinery. `[NOT RUN]`

**L5 — Ecosystem architect.** The genuinely new role, and the reason
for the document title. Above the per-venture loops sits a portfolio
layer that observes the venture graph and proposes changes to the rules
of the ecosystem itself: marketplace pricing, reputation parameters,
vendor eligibility thresholds, settlement terms, experiment allocation
across ventures. Every mechanism proposal is tested in the synthetic
economy first and labelled `simulated`; it can only be confirmed by real
work orders through the existing outcome-order/claim-graph gates, and it
never self-applies — adoption is an operator decision recorded as a
decision event. `[NOT RUN]`

## 4. Invariants this design does not touch

- Frozen constants, frozen eval casesets, frozen seeds, append-only
  venture history: unchanged (megaplan guardrails).
- Autonomy stays per action class (L0–L3), raised only on forward-tested
  evidence and demoted automatically on regression.
- External actions stay operator-approved per action; the agent prepares,
  never sends. PII stays under `data/private/`.
- The operating policy stays rules + VoI until a candidate beats it under
  the predeclared promotion bar. This document is not a candidacy.

## 5. Predeclared experiments — each can delete its layer

Each experiment is capped at 2 CPU-hours, runs under paired-world
protocol rules with a new protocol id, and reports with evidence labels.
None runs before its entry condition. X1, X2 and X3 have completed
(KEEP-L2/DELETE-L3/KEEP-L4, results below); X4 remains `[NOT RUN]`.

| ID | Layer | Test | Keep the layer if | Entry condition |
|---|---|---|---|---|
| X1 | L2 tiered memory | tiered retrieval vs current `aean/retrieval.py` on the frozen multi-document eval | supported-citation accuracy strictly up AND mean context tokens down | — (no-authority, eval-only) |
| X2 | L3 looped deliberation | two-pass shared-weight GRU ranker vs one-pass, canonical-verdict-style paired worlds, new protocol id | ≥ +0.15 paired survival on at least one table, no table significantly worse, Holm-corrected | X1 done or waived; GRU ranker baseline reproduced |
| X3 | L4 async runtime | workflow eval with approvals pending async: replay-identical event streams, zero orphan receipts | identical replay + no orphan receipts + no deadlock under operator-absent soak | — (no-authority, eval-only) |
| X4 | L5 mechanism proposals | mechanism-proposal quality in the synthetic economy vs hand-set rules | advisory-only quality signal; **no promotion is possible without real work orders** | S2+ real outcome orders exist |

Deletion rule: a layer whose experiment fails is removed from the design
(this document is then amended with the negative result, not silently
rewritten — negative results are evidence).

### X1 result — KEEP-L2 `[MEASURED]` (2026-11-26)

`x1-tiered-memory-v1` (`eval/x1_tiered_memory.py`, artifact
`data/x1_tiered_memory.json`, 23 cases over a synthetic 8-venture
ledger fixture, both arms sharing one deterministic answerer):

| metric | baseline (whole-file top-3, first-1200-chars) | tiered (window+digest+chunks) |
|---|---|---|
| supported-citation accuracy (answerable) | 0.467 | **0.733** |
| mean context words (all cases) | 426.4 | **272.3** |
| gold event in context (memory decomposition) | 0.467 | **1.000** |
| abstention correctness (traps+unanswerable) | 0.875 | 0.875 (guard: no drop) |

Predeclared rule fired **KEEP-L2**; stable across the primary seed plus
three sensitivity seeds (4/4 KEEP-L2, no guard drop). By type: parity on
factoid_early/stable_state (both 1.0 — the testbed is not a blowout);
the entire win is factoid_late granularity (0/4 → 4/4 — the baseline is
structurally blind to evidence beyond its truncation point and abstains);
temporal_latest fails in both arms (0/4) because the shared lexical
answerer cannot resolve "latest" — yet the tiered memory *did* surface
the gold event in context (1.0 vs 0.47), so the end-to-end number
**understates** the memory-layer gap; the shared answerer is now the
measured bottleneck, not memory.

Honest scope: synthetic fixture — it measures memory machinery, not
real-world retrieval, and the magnitude transfers only as far as real
ledger distributions resemble it. The literal `eval/multi_doc_eval.py`
fixture (3 questions, recall-only, no citation or token metric) could
not express the X1 decision rule; the corpus follows its fixture
tradition at venture-ledger scale. Shared-answerer limitations at
parity: no temporal reasoning; non-outcome-phrased questions about
unrecorded metrics can match draft lines. L2 survives as a design layer
— it is not a shipped component and grants nothing. Wall cost ~53 s
including sensitivity, far inside the 2 CPU-hour cap.

### Answerer result — PROMOTE-TA `[MEASURED]` (2026-11-26)

Follow-on experiment targeting the bottleneck X1 measured (the
answerer, not memory). `answerer-temporal-v1`
(`eval/answerer_temporal.py`, artifact `data/answerer_temporal.json`):
the answerer is the ONLY independent variable — both arms read the
identical tiered-memory context over X1's corpus, 34 cases (X1's
temporal/factoid/stable/trap/unanswerable cases reused verbatim, plus
new temporal_earliest / point-in-time / before-cutoff forms and a
temporal-outcome trap). Arms: X1's lexical answerer verbatim vs a
temporal resolver adding only question-form detection, an
observed-provenance epistemic gate, and date resolution.

| metric | lex (X1 control) | temporal |
|---|---|---|
| supported-citation accuracy, temporal types | 0.000 | **0.533** |
| supported-citation accuracy, regression types | 1.000 | 1.000 (pin: identical) |
| abstention correctness (traps+unanswerable) | 0.909 | 0.909 (guard: no drop) |

Predeclared rule fired **PROMOTE-TA**, stable across primary plus
three sensitivity seeds (4/4, identical metrics on every seed).
Decomposition is the honest story: temporal_latest 0/4 → 4/4 (X1's
measured failure closed exactly) and point-in-time 4/4 — where the
evidence is in context, the temporal answerer resolves 8/8.
temporal_earliest (0/3) and before_cutoff (0/4) fail in BOTH arms
because memory never surfaces the gold month-1/month-4 lines
(gold-in-context 0) — memory-bound, not answerer-bound; the answerer
cannot cite what retrieval did not load. Boundary worth recording:
when evidence is missing the temporal answerer commits to the best
available line rather than doubting retrieval completeness — it adds
no epistemic humility, and retrieval of temporally-appropriate
evidence (not just lexically-similar evidence) is the next measured
gap. Pre-run validation disclosure in the protocol header: the first
draft ordered provenance-preference inside the lexical tie pool, which
a smoke probe proved dead (bigram bonuses exclude gold from the pool);
the gate was moved before ranking pre-first-official-run, decision
rule untouched. The one non-abstained unanswerable case (unans_churn)
is shared with lex — X1's known draft-matching limitation, unchanged.
17 machinery tests pass (14 + 3 artifact-pinned). Wall cost ~2.5 min
for all 4 seeds — cap trivially met. This is a component-level design
result on a synthetic fixture with machine-readable dates; it promotes
the temporal-resolution answerer to the reference design for the
memory path and grants no authority.

### Retrieval result — PROMOTE-TR `[MEASURED]` (2026-11-26)

Follow-on targeting the gap the answerer experiment exposed.
`retrieval-temporal-v1` (`eval/retrieval_temporal.py`, artifact
`data/retrieval_temporal.json`): retrieval is the ONLY independent
variable — both arms use the identical PROMOTE-TA temporal answerer
over the verbatim 34-case fixture. Arms: X1 tiered memory unchanged vs
the same memory plus a temporal-index section that fires only on
temporal-form questions, selecting metric records by structural
metadata (venture, type, month) — never answer values. Non-temporal
questions get the control context byte-identical (pinned by test).

| metric | lexret (control) | temporalret |
|---|---|---|
| supported-citation accuracy, temporal types | 0.533 | **1.000** |
| supported-citation accuracy, regression types | 1.000 | 1.000 (pinned) |
| abstention correctness | 0.909 | 0.909 (guard: no drop) |

Predeclared rule fired **PROMOTE-TR**, 4/4 seeds with identical
metrics. Every temporal type resolves fully: earliest 3/3,
before_cutoff 4/4, latest 4/4, point-in-time 4/4 — the exact cases
that were memory-bound (gold-in-context 0) in the answerer experiment
now load their evidence through the index. The two experiment chain
reads end-to-end: X1 showed memory organization matters, the answerer
experiment showed resolution matters where evidence is present, and
this shows retrieval must understand temporal structure for the
evidence to be present at all. Honest scope unchanged: synthetic
fixture, machine-readable dates, index restricted to metric records.
The temporal-indexed retrieval + temporal-resolution answerer pair is
now the reference design for the memory path — still design-level,
no authority, nothing shipped. 9 machinery tests pass including
byte-identical regression pins and artifact reproduction; wall cost
~2 min for all 4 seeds.

### X3 result — KEEP-L4 `[MEASURED]` (2026-11-26)

`x3-async-runtime-v1` (`eval/x3_async_runtime.py`, artifact
`data/x3_async_runtime.json`): a deterministic step harness driving the
REAL approval/kernel machinery (in-memory sqlite; only time is
virtualized, after a wall-clock-in-constructor bug made replay digests
diverge — caught by the conformance test itself, fixed pre-first-run).
Two scheduling disciplines, identical everything else:

| property / metric | blocking (serial control) | async (L4 discipline) |
|---|---|---|
| replay-identical (same-process) | yes | **yes** — also cross-process under PYTHONHASHSEED 0/42 |
| orphan receipts | 0 | **0** |
| operator-absent soak | stalls at first approval, step 16, nothing executes | stalls with all items parked, step 31, nothing executes — **no spin, no deadlock** |
| base completions (same item set) | 7/10 | 7/10 |
| base halt step | 97 | **48** |
| mean completion step | 40.3 | **18.1** |
| steering wasted units | 0 | **10** |
| steering completions | 5/10 | 5/10 |

Predeclared rule fired **KEEP-L4** — all three conformance properties
hold in the async arm on production code paths. The comparative numbers
are genuinely two-sided: async halves completion latency (the Astra
mechanism measured) at a real, bounded cost — 10 units of parallel work
thrown away when steering cancels mid-flight, where the serial loop
loses nothing because it had not started. Cancellation semantics held:
a pending approval for a cancelled item receives the operator's
decision but never executes (inert-decision path), and rejected items
(i4, c1a) reach no provider in either arm. c1b stays correctly
chain-blocked forever — dependency integrity.

Honest scope: the scenario is synthetic and the operator is a script;
what transfers is the discipline (async filing, steering, bounded
workers, quiescence), not the magnitudes. The harness exercises
approval machinery, not yet brain_jobs/founder_tick integration. L4
survives as a design layer — nothing shipped, no authority. Wall cost
<1 s of the 2 CPU-hour cap.

### X2 result — DELETE-L3 `[MEASURED]` (2026-11-26)

`x2-looped-deliberation-v1` compared the two-pass shared-weight GRU
(`make_ranker("gru2")`) against the one-pass `ranker_gru` on
canonical-verdict-v1-mirrored paired worlds (same seeds, tables,
horizon, sims, depth). Head-to-head paired survival deltas
(two-pass − one-pass), Holm-adjusted across the four tables:

| table | Δ survival | Holm p | verdict |
|---|---|---|---|
| in_distribution | −0.104 | 0.152 | ns |
| shifted_tom | +0.115 | 0.152 | ns |
| shifted_citizens | −0.115 | 0.152 | ns |
| shifted_both | −0.083 | 0.171 | ns |

No table clears the +0.15 survival bar with Holm p<0.05, and the
two-pass arm is directionally worse on the citizen-shifted tables —
**DELETE-L3**: the looped-deliberation layer is removed from the
design. The second GRU pass buys no paired survival over the
one-pass readout under identical weights and training data. Wall
~100 min under external CPU contention (6009 s), inside the 2
CPU-hour compute cap. Synthetic paired worlds — measures machinery,
not real-world transfer; nothing shipped, no authority.

Harness validation `[MEASURED]`: the rules baseline reproduces the
frozen canonical-verdict-v1 rules cells EXACTLY on the two tables
whose physics are unchanged (in_distribution 0.375, shifted_tom
0.292 — bitwise-identical pairing machinery). The citizen tables
cannot reproduce by design: `7c68b81` (CitizenPopulation physics
fix) postdates canonical, and because citizens64 is one of the
three training configs, the trained rankers themselves differ from
canonical's — the +0.09..+0.14 ranker_gru reproduction gap is
environmental, not a harness defect. The one-pass arm remains the
correct control because both X2 arms share identical data, weights
and worlds.

Cost note `[MEASURED]`: the run only fit the cap after bitwise-exact
speedups (`ddd219c` — time-major GRU layout, inference_mode in the
eval path, opt-in exact edge memoization; outputs pinned identical
by test). Unoptimized projection was >2 CPU-hours. A duplicate
pre-optimization execution of the same deterministic experiment was
launched concurrently by the parallel loop-transformer session
(14:31, before the speedups existed) and was still incomplete when
the optimized run finished; its science is bitwise-identical by
construction, its CPU cost is not counted in the experiment's cap
accounting, and if it completes it overwrites the artifact with
identical content bar wall_seconds.

## 6. Relationship to existing documents

- `docs/21_UNIVERSAL_AEAN_DESIGN.md` / `docs/22_ONE_SPINE_FOUR_FACES.md` —
  the object model and as-built map; this design is a layer refinement
  over the same spine, not a replacement.
- `docs/38_COGNITIVE_ARCHITECTURE_AS_BUILT_V1.md` — the nine cognitive
  components; L1–L4 are integration mechanisms for those components,
  not new components.
- `docs/75_AEAN_ENTREPRENEURIAL_INTELLIGENCE_SYSTEM_V1.md` — the venture
  lifecycle and decision core; L5 sits above its per-venture loop.
- `docs/87_AEAN_MODEL_V1_SPEC.md` — the own-backbone decision surface;
  it is the learned substrate that may plug into L3 where evidence
  admits it.
- `docs/61_AUTONOMOUS_ECONOMIC_INTELLIGENCE_V1.md` — autonomy envelope;
  unchanged.

## 7. Honest status and explicit unknowns

- L3 is deleted (X2 DELETE-L3 above); L1 and L5 remain `[NOT RUN]`.
  L2/L4 have fixture- and harness-level evidence only (X1, X3 above):
  the mechanisms work on seeded ledgers and real approval machinery
  in memory, nothing is implemented in the operator path, and this
  document itself adds no capability.
- Whether any borrowed mechanism transfers to a CPU-only 8.47 GB box is
  unknown; the donors are 100–1000× beyond local compute `[EST]`.
- The vendor claims in §2 are unverified here; several carry vendor
  caveats (e.g. GLM-5.4's loop pathology, Astra's unpublished internals).
- L5 has no evidence base at all until real outcome orders exist; it is
  the most speculative layer and the easiest to delete.
- The design does not address the actual program bottleneck: S1 operator
  inputs. It exists so that parallel no-authority work is spent on
  predeclared, deletable hypotheses instead of ad-hoc components.

## 8. Verification and next gate

- No executable contract is declared in this document; nothing is added
  to `docs/24_CONTRACT_INDEX.md` until an X-experiment ships code.
- Next gate: X1 KEEP-L2 (`x1-tiered-memory-v1`) and X3 KEEP-L4
  (`x3-async-runtime-v1`) are complete and X2 looped deliberation is
  done DELETE-L3 (`x2-looped-deliberation-v1`) — the two-pass
  shared-weight GRU does not beat the one-pass ranker, so L3 is
  removed from the design. X4 stays blocked on S2+ real outcome
  orders. S1/S2 remain the critical path; any conflict resolves in
  their favor.

## Measured experiment outcomes

- X2 outcome (measured 2026-11-26): DELETE-L3 — two-pass shared-weight
  GRU cleared the +0.15 paired-survival bar on no table and showed no
  Holm-significant loss (`data/x2_looped_deliberation.json`); the
  looped-deliberation layer is deleted per its predeclared rule.
- Loop-mechanism ablation outcome (measured 2026-11-26): LOOP-NEUTRAL
  (`data/loop_ablation.json`) — the cheap neural-loop hypothesis is
  dead at CPU-tiny scale; the reference implementation stays as
  documented machinery, not a validated design.
