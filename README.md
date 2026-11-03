# AEAN — Entrepreneur Foundation Model (reference implementation)

For persistent customer interviews, consent/deletion controls, review, and the experiment-to-outcome workflow, see [Customer discovery workflow](docs/CUSTOMER_WORKFLOW.md).

For live public-source search, bounded web retrieval, dated source snapshots and cited research briefs, see [Public research engine](docs/PUBLIC_RESEARCH.md).
For GitHub, arXiv and Hugging Face discovery, public creator/model design dossiers and weakness-inversion experiments, see [Research intelligence](docs/RESEARCH_INTELLIGENCE.md).
For the offline twenty-task development/holdout comparison, see [Workflow pilot](docs/WORKFLOW_PILOT.md).

A working scaffold of the AEAN design: a compact, Kimi-K3-inspired neural
backbone (`KimiK3Backbone`) with entrepreneurial decision heads, plus a
procedural multi-agent economy and planner. The larger presets are design
targets; the local reference implementation does not load Moonshot's pretrained
Kimi K3 weights. See [Compact K3 backbone](docs/KIMI_K3_BACKBONE.md) for the
architecture, checkpoint compatibility and a zero-spending CPU smoke command.

**Thesis:** size buys knowledge; architecture + environment + objective buy
judgment. Entrepreneurship is judgment-bound — sequential decisions under
uncertainty with delayed, noisy, survivorship-biased feedback. AEAN learns it
by running companies in simulation, most of which fail, and remembering why.

## Layout

```
aean/
  backbone.py      KimiK3Backbone — explicit local K3-style token/state encoder;
                   validated configuration, preserved flat checkpoint layout
  config.py        AEANConfig — aean_3b (2.6B/1.1B active), aean_seed (~1.5B),
                   aean_scale (~30B MoE), aean_tiny (CPU test)
  attention.py     KimiDeltaAttention — recurrent AND exact chunkwise
                   (UT-transform, decay folded via lambda-rescaling);
                   GatedMLA; RoPE; RMSNorm
  blocks.py        LatentMoE (latent proj, top-k routing, shared expert,
                   load-balance aux), AttnRes (depth attention), Block
  model.py         AEANModel — backbone + tied LM head + EFM heads (beliefs,
                   action+params, value, regret, uncertainty, death-mode)
                   + typed state-encoder input path
  optim.py         MuonClip — Muon (Newton-Schulz) on matrices, AdamW on the
                   rest; qk_clip bounds per-head attention logits
  planner.py       plan(): per-action rollout scoring via snapshot/restore;
                   wm_step()/wm_rollout(): learned world-model substrate
                   ((s,a) -> s',r); mcts_plan(): flat-UCB over either
                   substrate; puct_plan(): AlphaZero-style PUCT tree
                   search inside the world model (policy priors, learned
                   reward edges, value bootstrap, transposition table);
                   wm_rollout reward='learned' = MuZero-style predicted
                   reward accumulation; escalation; advisor_report()
  tokenizer.py     ByteBPE — real BPE trainer/encoder + reserved
                   action/belief structured tokens
  retrieval.py     hash-vector LocalCorpus + EmbeddingCorpus (docs encoded
                   in the model's own backbone space)
  quant.py         QAT — fake-quant Linear (MXFP4-style int4 weights /
                   int8 activations), qat_convert
  escalation.py    adapters: sibling checkpoint, OpenAI-compatible HTTP,
                   mock; unconfigured -> honest deferral
  worldstate.py    hierarchical world state — entities/relations/events
                   with per-field uncertainty + provenance + timescale
                   tags; Pearl-style intervene() (do-operator)
  causal.py        declared causal graph over state fields, affected_by()
                   descendant tracing, counterfactual(state, do(X)),
                   compare_interventions() with common random seeds
  causal_discover.py data-driven edge proposals: action effects
                   (difference-in-means), lagged field->field correlations,
                   split-half replication, missing-variable flags for
                   unexplained drift (proposal -> evidence -> replicate ->
                   promote; never auto-promoted)
  ensemble.py      wm_predict_ensemble — principled uncertainty split:
                   epistemic = cross-head disagreement (MI decomposition),
                   aleatoric = mean per-head entropy; disagreement_map
  error_engine.py  prediction-vs-realized log; typed errors (dynamics /
                   agent-model / regime / structural / unknown-unknown);
                   calibration check; error-priority retraining weights
  active.py        observation_candidates — rank probes by epistemic
                   disagreement per unit cost (Plan2Explore-style EIG)
  memory.py        BeliefHistory — versioned beliefs; VentureWorkspace —
                   local-only append-only venture/evidence/draft/review/
                   result audit chain, field provenance, draft artifacts
                   and operator-facing briefs (no external execution)
  cache.py         BackboneCache — KDA recurrent S + conv tail, MLA c_kv
                   latent cache for incremental decoding
  generate.py      cached autoregressive decode (prefill + 1-token steps)
  longctx.py       windowed long-document encoding + pooling (windowed,
                   not long-context attention)
  media.py         opt-in modality encoders (image/audio/video -> backbone
                   tokens); local stand-ins, not MoonViT-V2
  toolcall.py      ```tool fenced-JSON parsing, ToolRegistry over the
                   bounded ops.adapters, approval status per call
  weights.py       save/load_checkpoint for AEAN weights; ExternalK3Provider
                   stub (needs AEAN_K3_ENDPOINT; refuses otherwise)
  worldsim.py      'one lens, many worlds': stochastic multi-future
                   generation with inspectable traces + multi-timescale
                   field dynamics (slow fields persist); provenance-tagged
  sandbox.py       decision sandbox: K simulated futures per candidate ->
                   distribution comparison -> commit/escalate gates ->
                   DecisionCertificate (basis=simulated, always);
                   stakes-driven adaptive budget (more futures, never
                   deeper imagination); epistemic-disagreement gate
  worldsystem.py   WorldSystem — the full loop as one executable cycle:
                   observe->ground->predict->simulate->decide->compare->
                   attribute error (the architecture diagram, as code)
env/
  generation.py    SectorAxes -> EconomySpec; AdversarialSampler
  agents.py        HeuristicCompetitor x4 strategies, CheckpointAgent
                   (self-play), InvestorAgent, CustomerSegment (whale risk)
  population.py    CitySim-style citizens: per-agent personality, needs,
                   memory (deque + satisfaction), goals; demand emerges
                   from micro-decisions. citizen_population>0 routes market
                   clearing through them
  agent_model.py   bounded theory of mind: Bayesian posterior over
                   competitor strategy classes from observed actions,
                   action forecasting, anomaly flag when a rival does
                   something no known strategy would do
  economy.py       multi-segment market clearing, reflexive competitors,
                   macro regimes, delayed effects, survival hard-gate,
                   snapshot/restore, 10 death modes, trace records,
                   with_action() — action-type + param-token conditioning
  trace.py         TraceLogger (JSONL w/ hidden truths), counterfactual_replay,
                   action_grid
  trajectories.py  corpus loader + synthetic-history generator +
                   consistency_pairs() for world-model training
  history.py       real-data tooling: schema validator, company-record ->
                   trajectory converter, time-indexed information hiding,
                   held-out splits, seeded public-company episodes
  edgar.py         SEC EDGAR fetcher: reported financial facts with filing
                   dates, accessions, missingness and as-of filtering;
                   survival unknown without external verification, actions
                   inferred rather than observed. Existing fetched corpus
                   may predate these safeguards and needs revalidation.
  agent_model.py   bounded theory of mind: Bayesian strategy posteriors,
                   RecursiveCompetitor — ToM-2 rivals that model the
                   FOUNDER's action pattern and best-respond
                   (EconomyConfig.tom_competitors)
eval/
  harness.py       tier1_benchmark (held-out axes), brier_calibration,
                   tier2_replay (information-hiding historical replay on
                   the trajectory corpus), baselines
  baselines.py     the judgment test, not plumbing: paired-seed policy
                   bake-off — random / hand-coded rules / policy-argmax /
                   wm-greedy / flat-UCB / PUCT / env-oracle ceiling, all
                   on identical episode worlds
  tier3.py         DecisionLedger — append-only forward-test scores at
                   exact 6/12/24-month maturity with dated confirmed
                   outcomes; EDGAR valuation proxy cannot earn a score
training/
  wm_pretrain.py   Stage-1 world-model pretraining: 1-step CE + ensemble
                   heads on bootstrap bags + multi-step consistency (unroll
                   through own argmax predictions, supervise at t+2) +
                   learned reward head + TD value; field_weights from
                   ErrorEngine priorities; fidelity measurement (bin
                   accuracy, compounding error, Spearman rank corr of
                   imagined vs true action rankings)
  loop.py          TD value loss + advantage policy + action-conditioned
                   world-model loss + Brier + regret + death-mode CE +
                   router balance, MuonClip + qk_clip, adversarial
                   curriculum, trace logging
  collect.py       VectorizedRunner — batched multi-env rollout collection
  pipeline.py      Stages 0-4 orchestrator: language base -> world model
                   -> policy RL -> advisor distillation -> shift-triggered
                   refresh, checkpoints between stages
scripts/
  smoke_test.py    end-to-end exercise
  bench.py         device detection + forward tok/s + KDA chunked-vs-
                   recurrent timing + vectorized rollout throughput
  isoflop.py       isoFLOP sweep: config grid at fixed compute -> loss table
  scale_fidelity.py the key experiment: world-model action-ranking rho vs
                   parameter count on a shared corpus — does scale buy
                   fidelity or is the bottleneck data/objective?
  device_audit.py  static device-plumbing audit: every tensor creation
                   must carry device= or ride an input's device; catches
                   CUDA crashers without CUDA hardware
  baseline_bakeoff.py  the experiment that keeps us honest: does search
                   inside the learned world model beat five lines of
                   hand-coded rules? In-distribution AND shifted (ToM
                   rivals + citizen demand the model never trained on)
  venture_cycle.py operator CLI for one real venture decision: evidence
                   -> proposal -> brief -> review -> draft artifacts ->
                   realized result -> report. Hash-chained audit; zero
                   external actions
tests/
  test_aean.py     env determinism, survival gate, snapshot fidelity,
                   router balance, chunked-vs-recurrent KDA equivalence
                   (<3e-5), planner non-mutation, world-model MCTS
                   (determinism asserted, not just shape), vectorized
                   rollout, tokenizer roundtrip, QAT, corpus tooling,
                   tier-3 ledger, escalation, param-token conditioning,
                   paired-seed baseline harness, sandbox commit AND
                   defer paths, masked-pair supervision, CLI venture loop
```

## Run it

```bash
PYTHONPATH=. python tests/test_aean.py     # unit tests
PYTHONPATH=. python scripts/smoke_test.py  # end-to-end exercise
PYTHONPATH=. python training/loop.py       # toy training (MuonClip)
PYTHONPATH=. python eval/harness.py        # Tier-1 baselines + Brier
PYTHONPATH=. python scripts/baseline_bakeoff.py  # does planning beat rules?
PYTHONPATH=. python scripts/venture_cycle.py --help  # real venture loop
```

## Does planning beat rules? (the check that prevents self-deception)

`baseline_bakeoff.py` answers the question the rest of the stack rests
on. Every policy plays the *same* episode worlds (paired axes draws and
env seeds), so differences are policy differences:

- **random** — the floor
- **rules** — five lines of founder heuristics on observable state. This
  is the bar: if the learned stack can't beat it in its own sandbox, the
  complexity is unjustified *by construction*
- **policy_argmax** — the model's policy head, no search
- **wm_greedy** — 1-step world-model lookahead (batched, one forward)
- **flat_search / puct** — world-model rollouts / PUCT tree search
- **env_oracle** — true-env rollouts under the rules policy: the
  perfect-model ceiling. If *it* doesn't beat rules, search has no
  headroom in this env at all and the whole question is moot here

The **shifted** tables rerun every policy under dynamics the world model
was not trained on. `--ablation` decomposes the shift: ToM-2 rivals only,
citizen-driven demand only, then both — trained with `--mixed` on the
three separate conditions while holding the *combination* out as the
honest generalization test. `--seeds N` retrains and re-evals per seed;
reported values are seed-level mean ± SE because small RL evals mislead.

**Measured result (Oct 18, 19-field obs, 4 seeds × 4 paired episodes per
table, horizon 20, mixed-dynamics WM training on 50 episodes — small n,
directional):**

survival (seed-mean ± SE):

| policy | in-dist | +ToM rivals | +citizens | +both |
|---|---|---|---|---|
| random | 0.00 | 0.00 | 0.00 | 0.06 |
| rules | 0.50±0.18 | 0.31±0.16 | 0.38±0.16 | 0.38±0.16 |
| policy_argmax | 0.25 | 0.25 | 0.06 | 0.06 |
| wm_greedy | 0.31 | 0.25 | 0.19 | 0.19 |
| flat_search | 0.44±0.21 | 0.50±0.18 | 0.38 | 0.38 |
| puct | 0.50±0.18 | **0.75±0.14** | 0.06 | 0.06 |
| env_oracle | 0.94 | **1.00** | **0.94** | **0.94** |

Honest reading:

- **PUCT beats rules where it should — under adaptive competitors**
  (0.75 vs 0.31 survival, ≥ rules on all 4 seeds). Modelling rival
  pre-emption is exactly what tree search is for. The earlier 2-seed
  in-dist "win" evaporated at 4 seeds: 0.50 = rules, a tie.
- Under citizen-driven demand nothing learned beats rules (flat_search
  ties at 0.38; PUCT collapses to 0.06). Deeper search through the
  still-noisy churn model is worse than shallow — short-rollout
  literature in action. The true-env oracle still survives 0.94, so
  **WM fidelity under agent-modeled demand remains the bottleneck**.
- The dominant gains came from code fixes, not capacity: PUCT now
  commits to the highest-Q arm instead of most-visited (the prior can
  starve the best arm), and three founder-observable citizen aggregates
  (`subscribed_frac`, `subscriber_sat`, `at_risk_frac`) exposed the
  demand driver to the model — learned-vs-rules under citizens went
  from clearly behind to tied.
- `churn` next-state miss is ~0.39–0.45 under citizens vs ~0.01 under
  aggregate demand (`scripts/wm_field_error.py`) — the emergent driver
  is now observable but its remaining error is largely aleatoric at
  n=64 citizens.
- Decision time: rules ~0ms, wm_greedy ~0.3s, puct ~3.5–4.5s,
  flat_search ~5–7.4s, oracle ~0.06–0.36s per decision.
- Oracle headroom is real and large (+5.5 to +419 return over rules,
  biggest under ToM where anticipating rival pre-emption pays most).
- **Forecast-quality isolation (`scripts/forecast_baselines.py`, same
  held-out histories for every method, 1-step top-1 bin miss, mean
  over 19 fields):** persistence (`next = current`) 0.08–0.14, ridge on
  one-hot(obs, action) 0.10–0.20, **neural WM 0.30–0.49**. The neural
  model loses to the trivial baseline on 17–18 of 19 fields in every
  regime — it even misses the deterministic `month` counter >90% of
  the time. It wins on exactly one field: `churn` under citizen demand
  (0.39 vs 0.49), the only emergent variable. So PUCT's ToM advantage
  is NOT coming from 1-step state-prediction accuracy; it comes from
  the search structure plus whatever the value/reward heads learned
  about action ranking. Forecast quality and closed-loop decision
  quality are different questions, and here they diverge sharply.
- **E1 transition ablation (4 seeds, `data/e1_merged.json`):** PUCT
  with the neural transition swapped for persistence/ridge/noise.
  Under ToM: neural 0.75 > ridge 0.62 > persist 0.50 > noise 0.50 >
  rules 0.31 — heads+search alone beat rules, the learned transition
  adds +0.25 on top. Under citizens every transition collapses
  identically (~0.06): the citizens bottleneck is in the
  action-ranking/objective layer, NOT the transition model. And
  `puct_defer` (gate on the observable citizen fields, which fire at
  step 0) already recovers rules-level survival under citizens.
- **E3 ranker ablation (4 seeds, `data/e3_results.json`):** a
  105k-param GRU over the obs+action token sequence (policy/value/
  reward/uncertainty heads, persistence transition — `puct_gru`)
  ties the 2.15M model on ToM (0.75 vs 0.75) and beats it
  in-distribution (0.69 vs 0.50) at ~50x less decision latency. A
  39k orderless MLP control (`puct_mlp`) loses everywhere, so
  sequence position — not just head size — carries the signal.
  **However, the GRU edge does not replicate across runs:** later
  protocol variants demoted it (`ranker_v2` falsifier hit;
  `ranker_defer` lost to rules both in-distribution and on ToM).
  The honest reading is that no learned component has shown a
  replicated advantage over rules under one fixed evaluation
  config — the ~100k GRU is a *candidate*, not a settled result,
  and the default remains rules + the VoI probe pending the
  canonical-protocol rerun.
- **E4 VoI probe (4 seeds, `data/e4_merged.json`):** choosing each
  action by info-per-cost (ensemble disagreement / ACTION_COST)
  matches rules on in-dist/citizens/both (0.50/0.38/0.38) and beats
  rules on ToM (0.44 vs 0.31); random is ~0.00 everywhere. It is the
  only learned-adjacent policy that never collapses under citizens —
  VoI over *what to observe* is safer than search over what to do.
- **Depth-contrastive decoding (LoopCD-inspired, tested, negative):**
  adapted arXiv:2610.02185 — our backbone is not looped, but `prev`
  block outputs give aligned weak/strong predictions. Contrastive
  logit subtraction (`--contrast layer,alpha` on
  `forecast_baselines.py`) *hurt* (0.48-0.63 vs 0.45 baseline) at
  α=1.0, neutral at α=0.5. The model's problem is representational,
  not decoding. Early-exit at layer 4 was marginally *better* than
  full depth (0.435 vs 0.453) — consistent with the paper's "half
  depth is enough" claim — but still ~3× worse than persistence.
  Code kept (`model.forward(contrast=...)`) for future reuse.
- **Uncertainty gating (tested, negative result):** the uncertainty head
  is regime-aware (mean 0.29 aggregate/ToM vs 0.85 citizens/both — 3×
  separation), so `puct_gated` was built to defer to rules when
  uncertainty exceeds 0.5. It produced *identical* outcomes to raw PUCT
  (0.00 under citizens): the head reads ~0.25 at episode start (before
  citizen-state observables diverge) and only flags the shift after
  ~5 steps — by which point the confident early decisions have already
  done the damage. A per-step uncertainty gate is a lagging detector,
  not protection: the model is most confidently wrong exactly when the
  shift is fresh. Gate-3's "reliable defer under shift" is NOT met by
  this mechanism.

**Failure forensics (states immediately before death):**
- `regulated_out`: pre-death cash is already ≈ −0.02…−0.15 with burn
  0.16–0.28 — policies arrive at the regulatory shock *already starved*;
  the shock administers the kill. Learned policies carry higher burn
  (~0.28) than rules (~0.16).
- `competitor_crush`: share ≈ 0.02–0.05 by month 8–11 under ToM rivals —
  genuine share erosion (only labeled when citizens defect to competitor
  offers, not on demand starvation).
- Under citizens, honest deaths are `no_demand` — emergent starvation.

**Environment bugs this benchmark caught and fixed:**
- Citizen acquisition was calibrated ~50× too low (double probability
  scaling) — citizen demand produced *exactly zero* customers and every
  policy, including the true-dynamics oracle, died. Fixed: each citizen
  now carries `seg.size/seg_weight` customer units; the regime is now
  hard-but-survivable (rules 0.38, oracle 0.88) with a regression test.
- Deaths under citizens were mislabeled `regulated_out`/`competitor_crush`
  — the shock fired on an already-starved balance sheet and competitor
  shares never update under citizen demand. Labels now reflect mechanism.
- Unguarded `total_score` division crashed when prices saturated; prices
  now cap at 50 (founder and competitors).

Reproducibility: `--save-ckpt` stores the trained weights plus the full
run config (seeds, episodes, horizon, mixed/ablation flags) inside the
checkpoint; `--load-ckpt` replays eval on the same weights. Results land
in the `--out` JSON (`run_config` + per-seed/per-table metrics +
aggregate) with `.partial` rewritten after every table so a crash can't
lose the run. `--seed-start`/`--seeds` resume a multi-seed run from a
given index and `--tables`/`--policies` run subsets for fill-in.
Deterministic seeds make reruns bit-identical (verified: independent
runs reproduced identical numbers). The 4-seed run was assembled from
partials across process kills via `scripts/merge_19f.py`; the
pre-calibration run that surfaced the citizen-demand bug is archived at
`data/bakeoff_run_prefix.log`.

Scope discipline: even a clean PUCT win only proves the machinery works
in this hand-built economy. Real-world validity still requires realized
outcomes via `venture_cycle.py` — the bakeoff decides whether the
*planning* code earns its keep, not whether entrepreneurship is solved.

One real founder workflow has been executed end-to-end
(`data/ventures/reply-time.jsonl`, hash-chain verified): the venture
hypothesis is missed-call/speed-to-lead loss in local service businesses;
three real evidence items logged (operator-reported Sept 2026 booking
data from a home-services newsletter — same-day slot books 93% vs 3-day
72%, a missed-call→bad-review industry analysis, and 10 directly-read
Shopify app reviews). A preregistered experiment predicted ≥55% of 20
fresh unviewed booking-app reviews would explicitly cite
responsiveness/speed; realized outcome was 11/20 = 0.55 (prediction
error 0.0). Caveats that keep it honest: the prediction was informed by
the first page of the same source, n=20 is a point estimate, and public
competitor reviews are weaker evidence than customer interviews — this
exercises the loop, it does not validate the venture.

## Verified

- Chunked KDA (UT transform) matches the recurrent reference to ~2e-5 max
  error across decay settings — exact, including the decayed case — and is
  ~6x faster per sequence at T=256 on CPU (37ms vs 231ms).
- Planner scores all 11 candidate openings via env rollouts, restores env
  state (verified non-mutating), escalates on knife-edge margins.
- World-model substrate: MCTS rolls (s,a) -> s',reward through the model
  itself with no env access. Actions are conditioned on type AND params;
  the wm head reads the last hidden state (causal obs positions can't see
  a suffix action token — fixed after the first fidelity run measured
  Spearman exactly 0.0).
- Measured fidelity frontier (toy scale, ~4k transitions): imagined-world
  action rankings correlate with true-env rankings at 1 imagined step
  (rho ~ +0.18) and decorrelate to ~0 or negative at depth 2+. Hence
  wm_rollout is depth-limited (depth=1) with a value-head bootstrap —
  short imagination + learned value, not deep imagined rollouts. Raise
  depth only as the world model's measured fidelity supports it.
- Training loop: all six losses + MuonClip + QK-clip run finite on
  adversarially-sampled failure-dominant episodes.
- Tier-2 replay skips missing fields and excludes inferred actions from
  action-match scoring; with no eligible observations it reports no score.
  Tier-3 records outcomes only when dated, and scores only human-confirmed
  observations at elapsed calendar horizons (proxies remain unscored).
- Corpus tooling validates/converts external company records into the
  schema; `data/edgar_corpus.jsonl` holds 4 SEC-derived public-company
  trajectories (198 quarterly steps) with filing-date provenance,
  missing-vs-zero distinction, and `action_basis="inferred"` labels.
  These are proxies — public filings are not founder trajectories — and
  the loader rejects the older schema that lacked those guarantees.
- Stage pipeline runs checkpoint->checkpoint; stage-4 shift detection
  verified (untrained model: wm loss 2.98 on new data -> auto-retrain).
- Baselines sanity-check the env: random policy dies ~immediately, a simple
  survival heuristic survives ~50% at horizon 36.

## Scaffold vs. production

| Component | Status |
|---|---|
| Backbone incl. chunked KDA | Real; kernel-level speedup (Triton/CUDA) still needed for scale |
| EFM heads + actions + typed state input | Real |
| Economy env | Real mechanics, toy fidelity; SEC EDGAR filings supply dated public-company financial facts, not startup decisions or verified death labels |
| Self-play | Plumbing done; needs trained checkpoints |
| Planner | Real: beam-over-futures, flat-UCB, AND PUCT tree search over either substrate; params + learned reward reach the world model |
| World model | Real training path (wm_pretrain) + fidelity metric (Spearman of imagined vs true action rankings); toy-scale fidelity is weak — the honest open question is how it scales |
| SiTU-GLU, quantile balancing | Real implementations; not yet benchmarked against the baselines they replace |
| Training | All 5 stages runnable end-to-end at toy scale via training/pipeline.py; real runs need scale + data |
| Optimizer | MuonClip implemented; not benchmarked vs AdamW |
| Tokenizer | Real byte-level BPE; vocab small, no pretrained merges |
| Retrieval | TF-IDF + model-embedding corpus; needs a real document set |
| Escalation | Adapters: sibling checkpoint, OpenAI-compatible HTTP endpoint, mock; frontier calls untested without credentials |
| QAT | int4-weight fake-quant forward verified; no export/hardware validation |
| Vectorized rollouts | Batched collection works; env steps still sequential per env |
| GPU path | device_audit.py clean (0 violations): all tensor creation device-respecting, CPU encoders moved at call sites; bench.py auto-detects CUDA — runtime correctness still needs hardware |

## The provenance invariant

The design rule the user set: *simulation replaces guessing, but
simulated reasoning is never mistaken for ground truth.* Enforced in code:

- Every trace record from the real env is `basis="realized"`.
- Every world-model future is `basis="simulated"`, `ground_truth=False`.
- The sandbox certificate and the advisor report label all
  model-generated evidence; commits are gated on margin, uncertainty,
  and simulated P(death) — the gates can and do refuse (`commit=False`).
- Unresolved decisions escalate rather than fabricate.

References the world-model design draws on: CitySim (Bougie & Watanabe,
EMNLP'25 — LLM citizens with beliefs/goals/memory), Generative Agents
(Park et al. 2023 — memory stream + reflection), AgentSociety, Agentopia,
Light Society (1B-agent scale), GenSim. Planning/world-model: MuZero
(Schrittwieser et al. 2020 — plan in latent space through a learned
model), MBPO (Janner et al. 2019 — short model rollouts branched from
real data, ensembles — the same "trust the model shallowly" result the
fidelity sweep measured), Deep Ensembles (Lakshminarayanan et al. 2017 —
epistemic via disagreement), Plan2Explore (Sekar et al. 2020 — expected
information gain from ensemble disagreement), Pearl (do-calculus —
interventions vs observations).

## The 22-point world-model design, mapped

Where each architectural idea lives in code:

1. Hierarchical state, not one latent vector — `worldstate.py`
   (entities/relations/events/uncertainty/provenance)
2. Multiple timescales — `FIELD_SCHEMA` timescale tags; worldsim
   `multiscale` sampling (slow fields persist)
3. Macro/meso/micro hierarchy — worldstate entities (global / market /
   firm / citizens) — partial: propagation via env, not learned
4. Causality first-class — `causal.py` declared graph + do();
   `causal_discover.py` proposes/replicates edges from transition data
   (difference-in-means + lagged correlations — honest toy estimator,
   confounded, labeled as such; proposals never auto-promote)
5. Native counterfactuals — `causal.counterfactual`,
   `compare_interventions`, `env.trace.counterfactual_replay`
6. Agent models / bounded ToM — `env/agent_model.py` (1 level of
   recursion; deeper nesting is research)
7. Belief state — belief head + worldstate sigma/provenance
8. Epistemic/aleatoric split — `ensemble.py` (MI decomposition over K
   wm heads)
9. Predicted uncertainty — calibration head TRAINED in wm_pretrain
   against the model's own realized field-error rate (before that, the
   number was init noise) + ensemble spread
10. Prediction-error engine — `error_engine.py` (typed errors, not
    just loss.backward)
11. Unknown-unknowns — error_engine novel-bin flags + agent_model
    anomaly detection — scaffold
12. Expandable ontology — `causal_discover` unexplained-field flags +
    error_engine novel-bin detection feed a propose->replicate->promote
    pipeline; promotion is still manual — scaffold
13. Hierarchical/versioned memory — `memory.py` BeliefHistory
14. Model ensembles — `wm_ensemble_heads` (K=4 default), trained on
    bootstrap bags in wm_pretrain so disagreement is real signal
15. Disagreement as information — `ensemble.disagreement_map`, feeds
    active.py and the sandbox epistemic gate
16. Active observation — `active.py` (info-per-cost probe ranking)
17. Hierarchical simulator depth — env planner vs world-model vs
    ensemble; sandbox gates choose the substrate
18. Simulation budget — `sandbox.adaptive_budget`: stakes buy more
    futures, never deeper horizons (measured fidelity frontier)
19. Explicit interventions — `worldstate.intervene` (provenance becomes
    "intervened"), `causal.intervene_tokens`
20. Learn hardest from failures — `error_engine.priority_weights`
    wired into wm_pretrain field-weighted CE
21. The loop — `worldsystem.WorldSystem.step()` runs the full cycle
22. Provenance/safety wrapper — basis tags everywhere; sandbox gates;
    certificates

## Honest scope

The pieces that carry the thesis — the environment, the planner, the
training objectives — now all exist and interoperate. What is unproven is
transfer to reality, which only a real trajectory corpus and Tier-2/3
evaluation can decide.

Findings from the honesty audit (all fixed):

- The `uncertainty` head was never trained — every certificate's number
  was init noise. It is now supervised against realized field-error
  rate in `wm_pretrain`.
- The `policy` head was never trained either — `policy_argmax` in any
  comparison was init noise. Now behavior-cloned on recorded actions
  (imitation of the corpus policy, not an optimized policy — labeled).
- The sandbox's default gates (0.5 uncertainty ceiling etc.) were magic
  constants that effectively always deferred; `calibrate_thresholds()`
  now derives them from the model's measured operating range, and the
  commit path is test-covered.
- `pairs_from_trajectories` used to supervise fabricated zero-fields as
  targets — a missing-vs-zero violation inside the training path. Now
  masked: only observed fields are supervised (main head AND ensemble
  heads), and partial pairs are excluded from reward/value/policy
  losses entirely. Pairs are kept whenever ANY field overlaps between
  consecutive steps — the EDGAR corpus (cash-only masks) now yields
  194 real supervision pairs.
- `measure_fidelity` simulated with the model's action params but
  executed `[0.2]*4` in the env — the fidelity number was measuring a
  slightly different action than it claimed. Fixed both call sites.
- `stage4_refresh` crashed on the 8-tuple pairs and scored placeholder
  fields as drift. Both fixed; verified against the real corpus.
- KILL was priced as a free probe in `active.py`; PIVOT rebuilt the
  segment list while citizens still indexed into it (crash). Both fixed.
- The shipped EDGAR corpus was the legacy schema the loader rejects;
  re-ingested under the repaired pipeline.
