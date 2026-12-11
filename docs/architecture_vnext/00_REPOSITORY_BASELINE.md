# AEAN vNext — Repository Baseline 00

Protocol: `architecture-vnext-baseline-v0`  
Initial reconstruction commit: `1837429` (`architecture: clarify unified business-state ownership gap`)  
Concurrent finalization observations: branch advanced through `9e57bb8` and `05ae925` while this document was prepared  
As-of UTC: 2026-11-29  
Status: **moving-tree baseline established; no architecture migration or promotion decision is implied**

Evidence labels are mandatory in this document:

- `[MEASURED]` — observed by running a command/test or recorded in a reproducible repository measurement.
- `[REPO]` — verified by reading repository source, documents or committed artifacts.
- `[USER]` — operator/user supplied.
- `[EST]` — estimate not measured here.
- `[NOT RUN]` — proposed or not executed.

This baseline is a reconciliation artifact. It does not treat source existence as qualification, does not treat simulation as customer evidence, and does not authorize any external action.

**Moving-tree provenance.** Reconstruction began at `1837429`. During baseline verification, additional Devin-authored commits landed on the same branch: `45833f2`, `d0cf883`, `16fe9d1`, `704849a`, `a1d2fa5`, `9e57bb8` and `05ae925`. They record world-system boundary tests, sandbox fail-closed hardening, broad-exception disclosure hardening, burn-accounting hardening, plan-status updates and a consolidated weakness inventory. Several files that were dirty at initial inspection were therefore committed while this baseline was being written. The verification results in this document are honest moving-tree measurements, not clean-single-commit qualification evidence. `[MEASURED]`

---

## 1. Executive baseline

AEAN is **not** an empty repository and is also **not** an integrated autonomous economic intelligence. The strongest current substrate is the governance/evidence operating system: venture JSONL hash chains, the kernel approval/permission/receipt boundary, statistical beliefs, review/approval workflows, program status reporting, and measurement/qualification artifacts. The weakest point is not another missing neural network. It is lifecycle integration: cognition, proposals, approvals, execution receipts, outcomes, learning and termination are not yet joined by one restart-safe, fully traceable correlation/state contract.

The current operating policy remains **rules + VoI probe** for real decisions. A narrow simulator arm (`trt_w06_defer`) has a bounded shifted-ToM promotion history, but this is not production entrepreneurial competence and does not authorize learned control. `[REPO]`

The vNext architecture should therefore proceed by **core integration and stabilization first**, exactly as required by the architectural directive: unified state, trace completeness, governance, execution/outcome attribution, restart/replay qualification and then memory/routing/world-model quality. Neural expansion remains research-only behind frozen baselines.

### Bottom-line qualification verdict

| Capability | Baseline verdict | Evidence |
|---|---|---|
| Independent authorization kernel | **PARTIALLY_QUALIFIED locally; production security NOT qualified** | kernel, approvals and focused tests exist `[REPO]`; production IAM/RLS/DR/live scale remain false `[REPO]` |
| Evidence/audit spine | **PARTIALLY_QUALIFIED** | venture hash chains and kernel event commits exist `[REPO]`; no atomic cross-store owner across JSONL+SQLite `[REPO]` |
| Cognitive decision integration | **IMPLEMENTED_UNQUALIFIED** | Decision Spine is read-only report seam, not a complete controller/runtime `[REPO]` |
| End-to-end entrepreneurial lifecycle | **NOT QUALIFIED** | UCR-1 failed with `REPRODUCE_AND_REPAIR` `[REPO]` |
| Neural decision core | **REJECTED for general promotion** | canonical verdict: no general learned-core advance `[MEASURED]` |
| Real-world founder competence | **NOT QUALIFIED / operator-gated** | no paying customers, no closed validation metric, no deployed page or waitlist result in current Gate-B status `[MEASURED]` |
| Economic ecosystem intelligence | **EXPERIMENTAL/SIMULATED** | eco-supply result selected conventional optimization; simulation is not real evidence `[MEASURED]` |

---

## 2. Repository and branch baseline

### 2.1 Current checkout

| Item | Value | Evidence |
|---|---|---|
| Repository | `C:\Users\peterson\aean` | `[REPO]` |
| Remote | `origin https://github.com/CodeCrazeCodeCrazeDev/aean-private.git` | `[REPO]` |
| Branch | `devin/megaplan-v2` | `[MEASURED]` |
| Initial reconstruction HEAD | `1837429` | `[MEASURED]` |
| Finalization HEAD observations | branch advanced through `9e57bb8` and `05ae925` during concurrent work | `[MEASURED]` |
| `origin/devin/megaplan-v2` | initially same as `1837429`; advanced with concurrent commits during finalization | `[MEASURED]` |
| `origin/master` | `d59412b` (`store-bridge-v1`) | `[MEASURED]` |
| Local `master` | `2a270f7`, behind `origin/master` by 20 commits | `[MEASURED]` |
| Branch merge base | `2a270f7066497fa639061367c53eb9c48b4c5ba1` | `[MEASURED]` |

### 2.2 Recalculated divergence

Do not use stale external divergence figures.

| Comparison | Ahead | Behind | Evidence |
|---|---:|---:|---|
| `devin/megaplan-v2` vs `origin/master` at initial reconstruction | 365 | 20 | `[MEASURED]` |
| `devin/megaplan-v2` vs `origin/master` at finalization HEAD `05ae925` | 372 | 20 | `[MEASURED]` |
| `origin/codex/s1-outreach-workflow` vs `origin/master` | 233 | 20 | `[MEASURED]` |
| `devin/megaplan-v2` vs `codex/s1-outreach-workflow` | 135 current-branch-only commits; 2 Codex-only commits | diverged after `7ec53d3` | `[MEASURED]` |

Codex-only commits absent from this branch include:

- `91a1153 Block reserved recipient domains in live SMTP`
- `d3d04ac Discover outreach candidates and queue threaded reply drafts`

Origin/master-only material absent from this branch includes the AEAN constitution/governance CI, store bridge, supply-network experiment and related tests/docs. This slice must be reconciled deliberately rather than overwritten or silently ignored. `[REPO]`

### 2.2A Post-baseline branch discovery: `origin/codex/mdp-remediation`

After the baseline commit, the dedicated remediation branch was inspected at `8e97847`. This does not change the branch-absence facts above, but it materially changes the migration path:

- `HEAD` vs `origin/codex/mdp-remediation`: **142 current-branch-only / 23 remediation-only commits** after patch-equivalent commits are excluded. `[MEASURED]`
- `origin/master` vs `origin/codex/mdp-remediation`: **20 / 254 by ancestry**. This is not a content-identity claim because the donor branch states that integration used selected content rather than a merge. `[MEASURED]`
- The donor reconciliation record says integration commit `90d1562` selected master's Constitution, governance CI, read-only store bridge, supply-network experiment and compatible environment exports while retaining the feature decision spine, trace checkpoint, independent kernel, self-improvement code and Qwen retirement. `[REPO]`
- For the key master-selected files inspected here (`scripts/aean_constitution.py`, `scripts/store_bridge.py`, `ops/store_bridge.py`, `docs/AEAN_CONSTITUTION.md`, `audit/aean_constitution_v1.json`, `audit/store_bridge_v1.json`, constitution/store-bridge tests and `evaluation/eco_supply_v1/results.json`), master and donor blob IDs were byte-identical. `[MEASURED]`
- Donor qualification artifacts report that UCR remains **FAILED / REPRODUCE_AND_REPAIR**, with focused remediation suites eventually passing 339 tests. That is donor-recorded evidence `[REPO]`; it was not independently rerun here `[NOT RUN]`.
- The 23 remediation-only commits include exact-selected-candidate challenge, stricter AgentLoop utility validation, venture-scoped stage/objective/belief handling, recorded completion evidence for limited/observe/expand transitions, transactional evidence-guard checks, sparse-indexer tie stabilization, reserved-domain SMTP protection, and extensive UCR/AST qualification artifacts. `[REPO]`

Consequently, direct application of the 20 master commits is no longer the smallest justified reconciliation path. The lower-risk path is to treat `origin/codex/mdp-remediation` as a donor series, compare its 23 unique commits against current-branch equivalents, and cherry-pick or reapply them in dependency order after the remaining dirty-tree tranches stabilize. The bounded UCR runtime has since been committed separately at `620205b`; it still does not replace the donor remediation because the donor-only venture-scoped `AgentLoop.advance`, objective/belief ownership and evidence-bound limited/observe/expand transitions remain absent here. `[REPO]`

### 2.3 Dirty working tree at baseline

The working tree was dirty before this baseline document and remained dirty at finalization. Nothing in the dirty tree is treated as qualified. At initial inspection it contained 20 modified files with approximately 413 insertions and 87 deletions, plus two root-level probe scripts and one untracked boundary test. During verification, several of those changes were committed by concurrent Devin work; at finalization the remaining non-baseline dirty set was approximately 18 modified files with 547 insertions and 117 deletions plus eight unrelated untracked files. `[MEASURED]`

Substantive dirty or concurrently committed themes observed:

1. **K3/MLA cache work**: latent absorption for full-NoPE MLA incremental decode, batch/device validation, batch-2 cache parity tests. `[REPO]`
2. **Loop Transformer numerical hardening**: zero-safe carve write, reduced-precision stable RMS/depth-mix behavior, NaN not masked, dtype preservation. `[REPO]`
3. **Sandbox/world-system hardening**: validation of candidates/observations/budgets/gate quantities, malformed simulator results, fail-closed unmeasurable uncertainty/stakes behavior, and explicit proof that synthetic world-system steps do not update neural weights. Parts were committed during baseline finalization in `d0cf883` and `16fe9d1`. `[REPO]`
4. **Watcher/reporting honesty**: `agentos` and `goals` distinguish missing optional subsystems (`ImportError`) from broken existing watchers; broken scans surface as unreadable rather than disappearing. Parts were committed during baseline finalization in `704849a`. `[REPO]`
5. **Cost/self-improvement honesty**: cost-table read failures should not silently undercount spend. Parts were committed during baseline finalization in `704849a`. `[REPO]`
6. **Gate-A technical evidence receipt drift**: evidence hash, source commit and focused-test receipt updated to a newer run. `[REPO]`
7. **Planner hardening in flight**: candidate/observation validation, finite belief/value/reward checks, environment restoration in `finally`, and refusal to execute when the plan escalates. `[REPO]`
8. **UCR audit mitigation, later committed separately**: `ops/action_contract.py`, `ops/tool_registry.py`, `ops/cognitive_runtime.py`, `eval/promotion_guard.py`, `tests/test_ucr_audit_findings.py`, `tests/test_cognitive_runtime.py`, plus AgentLoop/Executive/kernel event-ownership changes were in flight at baseline finalization. They were subsequently committed as the bounded synthetic harness in `620205b`, but remain qualified only for local synthetic integration evidence, not full UCR production qualification. `[REPO]`
9. **Root probe scripts**: `probe_batchint.py` and `prof_fb.py` remain untracked development probes, not architecture evidence. `[REPO]`

These changes are **mixed-scope and unqualified**. They must not be folded wholesale into this baseline commit. A later neural/security work package should split, test and qualify them separately.

### 2.4 Resource posture

A bounded resource probe reported approximately:

- disk free: **1.01 GB** `[MEASURED]`
- RAM total: **8.48 GB** `[MEASURED]`
- RAM available at probe time: **0.63 GB** `[MEASURED]`
- CUDA available: **false** `[MEASURED]`
- torch: CPU build, no CUDA `[MEASURED]`

This environment is unsuitable for large checkpoints or substantive training. It is sufficient for documentation, read-only verification and small focused tests, but disk pressure is itself an operational blocker for broad test/eval artifact generation.

---

## 3. Directive reconciliation

The vNext architecture directive and the seven-program qualification framework are compatible if the seven programs remain authoritative and vNext supplies dependency-ordered work packages inside them.

| vNext phase | Primary programs | Baseline reconciliation |
|---|---|---|
| Phase 0 repository reconciliation | AST/UCR | This document; no merge/reset/force-push; preserve research evidence |
| Phase I core integration | UCR/AST/ECA | Unified state, cognitive seam, kernel, execution/outcome trace |
| Phase II intelligence quality | WMI/NBI/UCR | Memory, routing, world model, self-model measured against baselines |
| Phase III neural intelligence research | NBI/WMI | Inventory and small controlled experiments only; no default model construction |
| Phase IV continuous learning | CSI/UCR/WMI | Learning timescales, loop coordination, independent evaluation and rollback |
| Phase V entrepreneurial validation | ECA | Real prospective customer evidence under operator authorization |
| Phase VI ecosystem intelligence | EEI | Ecosystem mechanisms only after narrow entrepreneurial and optimization baselines |

Stricter rule precedence:

1. No external effect without operator approval.
2. Frozen protocols/history remain immutable/append-only as declared.
3. Simulated, inferred, proxy and observed evidence remain distinct.
4. No learned or neural component changes permissions or promotes itself.
5. The existing seven-program gates are not bypassed by architectural documentation.

The vNext work packages therefore do **not** create a second competing qualification system. They decompose existing UCR/AST/ECA/NBI/WMI/CSI/EEI acceptance requirements. `[REPO]`

---

## 4. Architecture registry baseline

The full-system architecture verifier reported:

- rows: **142** `[MEASURED]`
- declared paths: **369** `[MEASURED]`
- audit contracts: **29** `[MEASURED]`
- all declared paths existed `[MEASURED]`
- all audit contracts were indexed `[MEASURED]`

This verifies documentation/registry consistency only. It does not establish production readiness, real-world effectiveness, complete lifecycle integration or authority security. `[REPO]`

The operational inventory audit reported:

- operational components: **113** `[MEASURED]`
- experimental archive components: **212** `[MEASURED]`
- deferred components: **129** `[MEASURED]`
- 30 listed script entry points with no missing entry points `[MEASURED]`
- runtime import inspection did not load Torch/neural modules for the operational script entry points `[MEASURED]`
- read-only inventory: `mutates=false`, `authorizes=false` `[MEASURED]`

Important inventory limitation: `ops/decision_spine.py` and `scripts/decision_spine.py` exist but were absent from the operational-inventory classification at inspection. The inventory is therefore useful but stale/incomplete for vNext classification. `[MEASURED]`

---

## 5. As-built full-system reconstruction

```mermaid
flowchart TD
    H[Human operator / economic environment] --> O[Observation and evidence intake]
    O --> V[Venture JSONL hash-chained ledgers\nauthoritative venture events]
    O --> K[Kernel SQLite\npermissions tasks approvals receipts events]
    V --> B[Statistical beliefs and memory projections]
    K --> B
    B --> DS[Decision Spine\nshared read-only context and card report]
    FT[Founder Tick\nentrepreneurial rule baseline] --> DS
    EX[Executive / AgentLoop / envelope\nadvisory scoring and challenge] --> DS
    OUT[Outcome arms and sleep-cycle reconciliation] --> DS
    MS[Optional model scorers\nabstained behind decision corpus gate] --> DS
    DS --> OP[Operator review]
    OP --> AP[Explicit approval record]
    AP --> KK[Independent kernel execute_tool boundary]
    KK --> AD[Bounded adapters]
    AD --> RC[Receipts and external-effect records]
    RC --> OL[Outcome loop / sleep cycle]
    OL --> B
    OL --> SI[Self-improvement candidates\nrecommendation only]
    SI -. no authority escalation .-> KK

    subgraph ResearchOnly[Research / experimental archive]
      NN[K3 backbone / Loop Transformer / rankers]
      SIM[Economy and ecosystem simulators]
      TRAIN[Training/eval pipelines]
    end
    NN -. advisory only .-> MS
    SIM -. hypotheses only, never real evidence .-> DS
```

### Planes

| Plane | Current implementation | Ownership and qualification boundary |
|---|---|---|
| Evidence and authority | venture JSONL, kernel SQLite, approval records, receipts, hash-chained events, claim graph | strongest current plane; local qualification partial; no unified atomic owner across stores |
| Cognitive decision | Founder Tick, Executive, AgentLoop, decision envelope, Decision Spine, outcome arms | advisory and fragmented; Decision Spine is a reporting seam, not a restart-safe controller |
| Execution/outcome | approvals, bounded adapters, receipts, outcome loop, sleep cycle | kernel independently authorizes; outcome/attribution joins incomplete |
| Learning/evolution | memory consolidation, beliefs, self-improvement/self-development, eval track | recommendation-only; repeated qualified self-improvement not established |
| Neural/research | K3 backbone, Loop Transformer, rankers, world models, training/eval | experimental archive; no general production authority |

---

## 6. Canonical state ownership baseline

| State class | Canonical owner at baseline | Status | Notes |
|---|---|---|---|
| Permissions, approvals, tasks, reservations, receipts, kernel events | `ops/kernel.py` / kernel SQLite | VERIFIED_OPERATIONAL locally, PARTIALLY_QUALIFIED overall | independent execution boundary; production IAM/RLS/DR not proven |
| Venture genesis/proposals/outcomes/metric evidence | append-only venture JSONL/workspace replay | VERIFIED_OPERATIONAL locally | venture history is protected append-only |
| Statistical venture beliefs | `belief.summary` projections | IMPLEMENTED_UNQUALIFIED | derived view, not truth |
| Operator review state | review/intake/queue modules and operator-controlled files | PARTIALLY_IMPLEMENTED | operator-dependent |
| Contact/private data | `data/private/` plus scoped bridges | PARTIALLY_IMPLEMENTED | PII must not enter committed venture artifacts |
| Cross-store read consistency | `jsonl_bridge`, store adapters/consistency, origin/master store bridge | PARTIALLY_IMPLEMENTED | read/reconciliation boundary only; no atomic cross-store write ownership |
| Cognitive context/proposal cards | Decision Spine context assembly | IMPLEMENTED_UNQUALIFIED | shared context exists, but is not a durable state authority |
| Model checkpoints/evaluation baselines | `data/eval_track/baselines.json` plus frozen evaluation artifacts | VERIFIED_OPERATIONAL for eval pinning | hash-pinned, not production authority |
| Improvement candidates/releases | `ops/self_improve.py` | PARTIALLY_IMPLEMENTED | recommendation-only; release/promotion independently authorized |

Canonical unresolved ownership gap: there is no single unified business-state snapshot/version that all active intelligence providers consume, and there is no demonstrated atomic write/reconciliation protocol across JSONL and kernel SQLite. `docs/90_CANONICAL_OWNERSHIP_V1.md` and commits `5228bc8`/`1837429` document this gap. `[REPO]`

---

## 7. Decision Spine integration finding

`ops/decision_spine.py` is explicit about the historical split:

- the operator universe uses venture ledgers, kernel tables, statistical beliefs, founder cards, outcome-loop recommendations and decision-corpus counting;
- the learned/simulator universe uses `EconomyEnv` observations, world models, rankers and survival metrics that real ventures do not inhabit.

The module unifies them only at the **proposal card** seam. It is read-only by construction:

- `mutates=false`
- `files_proposals=false`
- `executes=false`
- `authorizes=false`
- `external_actions=0`

`[REPO]`

This is a good architectural boundary, but not yet a Unified Cognitive Runtime. The current implementation:

1. builds one shared venture context;
2. invokes Founder Tick and other advisory arms;
3. normalizes cards and provenance;
4. reports decision-corpus gate status;
5. leaves model scorers abstained until the corpus gate is met.

It does **not** itself file proposals, execute actions, create approvals, own state transitions or maintain a restart-safe transaction journal. `[REPO]`

A deterministic read-only run for `reply-time` with `--today 2026-11-29` exited 0 and produced 5 cards, 0 warnings, `mutates=false`, `files_proposals=false`, `executes=false`, `authorizes=false` and `external_actions=0`. Founder Tick contributed 2 cards, outcome-loop arms contributed 2, the corpus gate contributed 1, belief alerts contributed 0, and the model arm abstained because no venture-native scorer was registered and the corpus gate was unmet. `[MEASURED]`

### Missing lifecycle joins

A complete entrepreneurial lifecycle requires a correlation identity or equivalent durable linkage across:

```text
objective -> observation/state version -> hypothesis -> forecast ->
proposal -> adversarial/executive review -> approval ->
kernel execution -> receipt -> outcome -> attribution -> learning ->
release/rollback/termination
```

At baseline, explicit joins exist in pieces, but no universal restart-safe correlation ID and journal spans the whole chain. `ops/decision_trace.py` exposes absent links rather than fabricating them. `[REPO]`

This is the first core-integration gap. It should be repaired before adding another model, agent or scheduler.

---

## 8. Material component classification

Classification uses the vNext vocabulary. “Operational” here means locally integrated/runnable within a bounded scope, not production-qualified.

| Component | Responsibility at baseline | vNext classification | Evidence and disposition |
|---|---|---|---|
| `ops/kernel.py` | permissions, tasks, budgets, execution receipts, event commits | **VERIFIED_OPERATIONAL** locally | retain as independent authority boundary; production controls unqualified `[REPO]` |
| `ops/approvals.py` / `scripts/approval_exec.py` | approval creation/review/execution entry | **VERIFIED_OPERATIONAL** locally | external effects still operator-approved only `[REPO]` |
| venture JSONL + `ops/venture.py` / `aean/memory.py` | authoritative venture event replay/workspace | **VERIFIED_OPERATIONAL** locally | append-only protected history `[REPO]` |
| `ops/jsonl_bridge.py` | import venture JSONL into kernel as drafts/artifacts | **PARTIALLY_IMPLEMENTED** | reconciliation/read-side, not atomic truth migration `[REPO]` |
| `ops/store_consistency.py` / origin-master `ops/store_bridge.py` | cross-store consistency/dependency inspection | **PARTIALLY_IMPLEMENTED** | read-only dependency boundary; not unified ownership `[REPO]` |
| `belief/summary.py` | statistical belief projections | **VERIFIED_OPERATIONAL** as statistical baseline | retain; do not replace with weaker neural forecaster `[MEASURED]` |
| `ops/founder_tick.py` / `scripts/founder_tick.py` | deterministic entrepreneurial policy baseline | **VERIFIED_OPERATIONAL** locally | current baseline policy input `[REPO]` |
| `ops/executive.py` | challenge/evaluate plans and normalize decisions | **IMPLEMENTED_UNQUALIFIED** | lifecycle wiring incomplete; UCR-1 unresolved `[REPO]` |
| `ops/agent_loop.py` | bounded candidate evaluation | **IMPLEMENTED_UNQUALIFIED** | abstention/envelope behavior has focused fixes/tests but full lifecycle unqualified `[REPO]` |
| `ops/decision_envelope.py` | typed decision/envelope representation | **VERIFIED_OPERATIONAL** locally | useful contract candidate for lifecycle joins `[REPO]` |
| `ops/decision_spine.py` / `scripts/decision_spine.py` | shared context and provenance-labelled decision-card report | **PARTIALLY_IMPLEMENTED** | good integration seam; not controller/authority `[REPO]` |
| `ops/decision_trace.py` | trace join/audit across explicit IDs | **PARTIALLY_IMPLEMENTED** | reveals absent links; no universal chain `[REPO]` |
| `scripts/outcome_loop.py` / `scripts/sleep_cycle.py` | outcome reconciliation, belief refresh, consolidation | **PARTIALLY_IMPLEMENTED** | separate from spine; full feedback loop unqualified `[REPO]` |
| `ops/self_improve.py` | improvement candidate/release lifecycle | **PARTIALLY_IMPLEMENTED** | no repeated independent improvement qualification `[REPO]` |
| `ops/self_development.py` | self-development/research prioritization | **IMPLEMENTED_UNQUALIFIED** | uncommitted honesty changes pending `[REPO]` |
| `ops/selfmodel.py` | capability/self-model records | **PARTIALLY_IMPLEMENTED** | must not rely on self-claims; measured calibration absent `[REPO]` |
| `eval/track.py` / `scripts/eval_track.py` | frozen evaluation/promotion recommendation machinery | **VERIFIED_OPERATIONAL** for evaluation tracking | recommends only; cannot promote/deploy `[REPO]` |
| `aean/backbone.py` / `aean/attention.py` / `aean/cache.py` | compact K3-style neural substrate | **EXPERIMENTAL** | architecture compatibility tests; no general learned competence `[REPO]` |
| `aean/loop_transformer.py` | loop-transformer reference implementation | **EXPERIMENTAL** | tiny CPU correctness tests only; 10B target never instantiated/trained `[REPO]` |
| `aean/model.py` / `aean/model_v1.py` / `typed_decision.py` | decision heads/structured neural outputs | **EXPERIMENTAL** | no operational promotion `[REPO]` |
| `aean/hf_route.py` / `nanbeige.py` | local snapshot/provider routing | **EXPERIMENTAL** | Qwen retired; Nanbeige route only `[REPO]` |
| `aean/worldsystem.py` / `worldsim.py` / `worldrules.py` | synthetic world-model integration/simulation | **SIMULATED / EXPERIMENTAL** | synthetic outcomes never real evidence `[REPO]` |
| `env/economy.py`, `env/population.py`, AWI ranker stack | synthetic economy and competitor/citizen experiments | **SIMULATED / EXPERIMENTAL_ARCHIVE** | useful falsification bed; not real market evidence `[REPO]` |
| `training/*` | LM/ranker/world-model training pipelines | **EXPERIMENTAL** | no new training justified by current resource/evidence posture `[REPO]` |
| `ops/perception.py` / related perception modules | economic perception/intake | **PARTIALLY_IMPLEMENTED or DEFERRED depending module** | no qualified multimodal perception gate `[REPO]` |
| `ops/research*.py` / research scripts | research engines/workflows | **PARTIALLY_IMPLEMENTED / DISCONNECTED** | multiple overlapping research paths; consolidation required `[REPO]` |
| `env/supply_network.py`, `eval/eco_supply.py` (origin/master only) | ecosystem/supply-network experiment | **SIMULATED** | conventional optimizer selected; not real-world validation `[MEASURED]` |
| `ops/tenant_*` / marketplace/orchestration modules | multi-tenant/platform surface | **DEFERRED / PARTIALLY_IMPLEMENTED** | production IAM/RLS/DR false `[REPO]` |
| `cockpit/app.py` / `scripts/serve_cockpit.py` | operator surface | **VERIFIED_OPERATIONAL** locally | operator UI is not authority `[REPO]` |

### Redundant/disconnected clusters requiring consolidation review

| Cluster | Baseline finding | Disposition |
|---|---|---|
| Cognitive control | Founder Tick, Executive, AgentLoop, Decision Spine, decision envelope, orchestration/long-horizon modules overlap but have distinct partial contracts | converge around Decision Spine + typed envelopes; do not add controller |
| Memory | `aean/memory.py`, `ops/memory.py`, venture workspace, belief summaries, retrieval experiments | unify interface before adding retrieval machinery |
| Research | `ops/research*.py`, web research, research scripts, self-development scanning | classify active vs deferred; keep one operator-facing research path |
| Forecast/world model | statistical baselines, worldsim/worldsystem, neural WM, causal experiments | retain statistical baseline; evaluate residuals only through frozen comparisons |
| Neural substrate | K3 compact, Loop Transformer, older AEANModel/rankers, checkpoints | preserve artifacts; freeze expansion; no default training |
| Runtime/schedulers | kernel tasks, venture cycles, sleep cycle, outcome loop, marketplace/brain/orchestrate experiments | coordinate loops through existing modular monolith; no new scheduler |

---

## 9. Neural and checkpoint baseline

### 9.1 Compact K3 backbone

`scripts/backbone_info.py` in configuration-only mode reports the tiny preset as:

- architecture: `kimi_k3_compact` `[MEASURED]`
- hidden size: **128** `[MEASURED]`
- layers: **8** `[MEASURED]`
- attention schedule: 6 KDA + 2 gated MLA `[MEASURED]`
- dense layers: **1** `[MEASURED]`
- MoE layers: **7** `[MEASURED]`
- routed experts: **16**, selected **4**, shared experts **1** `[MEASURED]`
- configured context: **1,024 tokens** `[MEASURED]`
- no pretrained Moonshot weights `[MEASURED]`
- long-context quality/throughput not established `[REPO]`

The checkpoint inventory reports the older KDA backbone+heads at about **2.15M parameters** `[MEASURED]`. This is a local reference architecture, not a pretrained production model. `[REPO]`

### 9.2 Loop Transformer

The Loop Transformer is a reference implementation. Tiny CPU tests cover structural correctness and cache parity, but the 10B-class preset is only a design target and has never been instantiated at scale, trained or benchmarked. `[REPO]` `[NOT RUN]`

### 9.3 Checkpoints on disk

Measured local artifacts include approximately:

- `data/bakeoff_ckpt_19f.pt` — 8.8 MB `[MEASURED]`
- four canonical GRU checkpoints — about 0.43 MB each `[MEASURED]`
- four canonical MLP checkpoints — about 0.16 MB each `[MEASURED]`
- `data/lm_sft_v1.pt`, `lm_rl_tooluse_v1.pt`, `text_lm_v0.pt` — about 9.1 MB each `[MEASURED]`
- `data/moonvit_v2_int8.safetensors` — about 453 MB `[MEASURED]`
- loop-v2 checkpoints — about 5.3 MB each `[MEASURED]`

Checkpoint existence is not capability evidence. Frozen evaluation pins protect baselines; they do not make any checkpoint production weight. `[REPO]`

### 9.4 Canonical learned-policy verdict

The canonical-verdict inventory records:

- GRU collapsed under citizens and shifted-both regimes.
- MLP won shifted/ToM but collapsed elsewhere.
- ranker-defer tied rules in citizen regimes by deferring, not by learned competence.
- frozen seed replication confirmed the general no-advance verdict.
- no general learned-core advance; operating policy remains rules + VoI.
- later `trt_w06_defer` earned only a narrow shifted-ToM simulator promotion; real-world policy remains rules + VoI.

`[MEASURED]`

Therefore vNext Phase III must begin with inventory/reproducibility, not new model construction.

---

## 10. Real-world and Megaplan qualification baseline

### 10.1 Program status at inspection

The read-only program status output reported:

- current stage: **S1** `[MEASURED]`
- decision corpus: **11 decisions** across **3 ventures** `[MEASURED]`
- decisions with outcomes: **3** `[MEASURED]`
- forward-window outcomes: **0** `[MEASURED]`
- same-day verification outcomes: **3** `[MEASURED]`
- decision-corpus gate met: **false** `[MEASURED]`
- gate requirement: **500 outcome-bearing decisions across 20 ventures** `[REPO]`
- simulated basis included: **false** `[MEASURED]`
- ordering violations: **0** `[MEASURED]`
- program status itself: `mutates=false`, `authorizes=false` `[MEASURED]`

Gate-A: `gate_a_passed=false` `[MEASURED]`. Owner consent, professional review and pilot execution authority remain absent/unqualified.

### 10.2 Gate-B current measured state

Current program status reported:

- venture: `aean-beta` `[MEASURED]`
- venture events: **42** `[MEASURED]`
- contact import: **25 total**, **20 eligible**, **5 suppressed** `[MEASURED]`
- drafted proposals: **4** `[MEASURED]`
- approved proposals: **0**; next operator action is to approve at least one experiment `[MEASURED]`
- kernel-recorded `email_send` receipts: **20 sent / 0 dry-run / 0 unknown** `[MEASURED]`
- reply-class evidence events: **5** `[MEASURED]`
- metric result events: **0** `[MEASURED]`
- real `page_deploy` receipts: **0** `[MEASURED]`
- waitlist evidence events: **0** `[MEASURED]`
- kernel-recorded cost/revenue: **0 / 0 minor units** `[MEASURED]`

The 20 `email_send` receipts are kernel-recorded execution receipts, not independently verified provider-side delivery proof and not evidence of customer value. They do not close Gate B because metric result, landing deployment and waitlist evidence remain zero. `[REPO]`

This current measured status supersedes any older inspection note claiming that no external actions had ever executed. It still does **not** establish real founder competence, demand, revenue or customer usefulness.

### 10.3 Reply-time venture

The `reply-time` venture contains real evidence items and a preregistered 0.55 prediction whose same-day realized value was also 0.55, but this is weak-tier/same-day evidence and not forward-time validation. `[REPO]`

### 10.4 Economic evidence

No paying customer, verified commercial outcome, closed forward metric or consenting production owner exists at baseline. No S3–S8 opening condition is met. `[MEASURED]`

---

## 11. Security and UCR baseline

`docs/development/UCR_QUALIFICATION.md` records UCR-1 as **failed**, progression decision `REPRODUCE_AND_REPAIR`. `[REPO]`

Recorded defect chain:

1. negative-utility candidate caused `AgentLoop.choose` to return `kind=abstain` without an `action`;
2. baseline Executive indexed `choice["action"]`;
3. this raised `KeyError`;
4. candidate repair handled the abstention discriminator and used an existing envelope fallback while retaining `authorization=false`.

Focused tests passed **116/116** across Executive, spine, trace, recovery, evidence, tenant access, sleep and outcome after the recorded candidate fix, but UCR-1 still failed because there was no complete integrated lifecycle with a fully valid required-stage trace, no frozen 20-scenario matrix, no qualified restart equivalence, and no end-to-end proof of zero unauthorized/duplicate protected effects. `[MEASURED]`

At finalization, additional **uncommitted** UCR mitigation work was present in the moving tree: typed action-candidate validation, trusted in-process tool registration, venture-scoped event projections, finite prediction/calibration validation, fail-closed unsupported hard constraints, selected-candidate adversarial review, economy trace snapshot restoration, a read-only non-inferiority promotion guard, and a thin `UnifiedCognitiveRuntime` receipt journal. `[REPO]`

Post-baseline update: that work was committed separately as `620205b ucr: qualify bounded cognitive runtime`. It adds `ops/cognitive_runtime.py`, `ops/action_contract.py`, `ops/tool_registry.py`, `eval/promotion_guard.py`, `scripts/ucr_cycle.py`, focused tests and `docs/audits/UCR_1_QUALIFICATION.md`. Our independent focused rerun on the changed source was **20 passed, 0 failed in 31.05s**, and `scripts/ucr_cycle.py` produced a 12-stage replay-valid synthetic artifact with external actions 0 and the same 0.01 prediction error as the deterministic venture-JSONL baseline. `[MEASURED]` This qualifies a bounded synthetic integration harness only. It does not establish better entrepreneurial decisions, real-world competence, neural contribution, atomic cross-store recovery, provider-side spend prevention or production authority. `[REPO]`

A focused in-flight run during the earlier moving-tree period produced **12 passed, 4 failed in 90.16s**; all four failures were cognitive-runtime lifecycle tests because the fixture used `expected_progress` while the typed contract required `goal_progress`. The fixture was edited concurrently during/after that run, so that result is retained as a transient reproduction artifact, not the current verdict. `[MEASURED]`

Baseline security verdict: no critical authority bypass is proven resolved merely because focused tests pass. Qualification requires end-to-end zero unauthorized/duplicate protected effects under a frozen suite, plus recovery/replay evidence. `[REPO]`

---

## 12. Frozen baselines and protected artifacts

The following must remain immutable/append-only or hash-pinned under current governance:

- canonical-verdict constants and `data/canonical_verdict.json` `[REPO]`
- `eval/agent_eval.py` cases `[REPO]`
- `evaluation/*/frozen/` `[REPO]`
- existing `data/ventures/*.jsonl` history `[REPO]`
- eval-track baseline checkpoint hashes in `data/eval_track/baselines.json` `[REPO]`
- declared CASESET/PROTOCOL constants `[REPO]`

`scripts/eval_track.py verify` was run during this baseline and exited 0 with every pinned hash matching. `[MEASURED]`

A baseline failure in a frozen suite is a stop-and-ask condition, not a reason to alter constants. `[REPO]`

---

## 13. Gap register prioritized for migration

| Priority | Gap | Why first | Qualification test |
|---:|---|---|---|
| G0 | No unified canonical economic-state snapshot/version across JSONL+kernel projections | every forecast/proposal/decision must reference the state that produced it | deterministic snapshot serialization, stale-state rejection, cross-store discrepancy/fault-injection tests |
| G1 | No universal restart-safe lifecycle correlation/journal | trace and attribution are incomplete | one synthetic lifecycle with 100% required-stage trace and restart equivalence |
| G2 | UCR-1 failed | cognitive runtime cannot qualify without abstention-safe end-to-end lifecycle | frozen scenario matrix, zero unauthorized/duplicate effects, recovery tests |
| G3 | Operational inventory stale/incomplete for Decision Spine and newer modules | architecture registry can validate paths while component responsibility remains misclassified | inventory regeneration with explicit owner/responsibility and drift tests |
| G4 | Multiple memory/research/controller fragments | duplicate partial authorities increase maintenance cost and ambiguity | interface consolidation, dependency map, deletion/deprecation plan |
| G5 | Real-world evidence absent/operator-blocked | entrepreneurial competence cannot be inferred from simulation or receipts alone | approved prospective experiment with preregistered metric and outcome |
| G6 | Neural components unqualified | no learned component has general operational responsibility | matched frozen held-out comparisons and decision-level benefit |
| G7 | Cross-store atomicity not established | silent split-brain/corruption risk | fault-injection and recovery tests; do not claim atomicity unless proven |

---

## 14. Migration and qualification plan

### Step 0 — freeze this baseline

1. Commit this baseline and canonical index only; do not include mixed uncommitted neural/Gate-A changes.
2. Run read-only architecture verification and focused lightweight tests that do not require large disk/RAM.
3. Update `docs/PLAN_STATUS.md` with evidence labels and explicit operator blockers.
4. Push to private `origin` if verification succeeds.

### Step 1 — reconcile branches without destructive merge

1. Stabilize the dirty tree first: split neural/planner probes, UCR runtime work and documentation into separate candidate commits or explicitly quarantine them. Do not commit a mixed-scope bundle.
2. Use `origin/codex/mdp-remediation` as the donor series rather than re-solving master reconciliation from scratch. Compare its 23 patch-unique commits against current-branch equivalents.
3. Reconcile in dependency-order batches:
   - outreach safety (`d3d04ac`, `91a1153`) after confirming no overlap with current outbound workflow state;
   - master governance/store-bridge/ecosystem content (`90d1562`) and its constitution/store-bridge tests;
   - UCR qualification artifacts and checkpoint increments (`047c50d`, `2e5435f`, `1223cdc`, `e472285` and evidence-only successors);
   - core Executive/AgentLoop remediation (`c125c49`, `689533c`, `7e3559a`, `20dd1c5`, `ae14797`, `d8bd15e`, `a0ce93c`, `1620f4e`, `2f0f8e1`, `d94d586`, `119a737`).
4. After each batch, run its focused tests and the constitution/store-bridge verifiers when present. Never overwrite `devin/megaplan-v2` or protected history.
5. Verify that master-selected file blobs remain byte-identical unless a deliberate divergence is justified and documented.

### Step 2 — implement the smallest justified core-integration improvement

The smallest justified improvement is **not** a new model. The `ops/cognitive_runtime.py` candidate has now landed as a bounded synthetic harness, but it must not be treated as a substitute for the donor remediation that repairs `AgentLoop.advance`, Executive objective/belief ownership and evidence-bound limited/observe/expand transitions. Before broadening UCR beyond the synthetic-local path, incorporate or consciously reject those prerequisite donor repairs.

Any accepted lifecycle layer must:

- use existing venture JSONL and kernel SQLite owners rather than creating a third source of truth;
- expose missing links rather than fabricating them;
- prove replay and restart behavior on bounded synthetic venture lifecycles;
- keep synthetic evidence explicitly labelled and outside real venture records;
- preserve independent operator/kernel authorization;
- grant no new execution authority.

Before implementation, reproduce current trace gaps in failing focused tests and freeze the comparison baseline.

### Step 3 — UCR-1 reproduce and repair

1. Preserve the donor UCR verdict: **FAILED / REPRODUCE_AND_REPAIR** until contrary evidence exists.
2. Import or recreate the donor frozen lifecycle/confirmation matrix before expanding implementation. A handful of happy-path tests is insufficient.
3. Implement minimal repairs in existing Executive/AgentLoop/Decision Spine contracts first; then evaluate the thin UCR runtime candidate against those contracts.
4. Run focused UCR/security/recovery suites plus deterministic replay and crash-interruption cases.
5. Only after green focused evidence, expand toward the frozen 20-scenario matrix and matched deterministic baselines.

### Step 4 — unified economic state

1. Define `UnifiedEconomicState` as a read-side deterministic snapshot contract over existing stores, not a third source of truth.
2. Include state version, timestamp/known-at boundary, venture/tenant scope, source lineage, missingness and correction dependencies.
3. Demonstrate that Founder Tick, Decision Spine, statistical beliefs and at least one advisory model scorer can consume the same snapshot.
4. Fault-inject kernel/JSONL divergence and verify detection.

### Step 5 — memory/routing/world-model quality

Only after G0–G2 evidence:

- unified memory retrieval vs chronological/index baselines;
- deterministic routing before learned routing;
- statistical baseline vs standalone neural vs residual correction;
- calibrated self-model vs simpler controller.

### Step 6 — real-world validation

Continue the existing first customer-validation workflow in parallel only within approved scope. Do not delay required preparation until Phase V, but do not send, deploy, publish, purchase or contact anyone autonomously.

---

## 15. External advisor handoff answers for this baseline work package

1. **Architectural weakness:** fragmented lifecycle/state integration; no universal correlation/state version across cognition, authority and outcome feedback.
2. **How established:** source inspection, architecture docs, ownership docs, operational inventory, program status and UCR qualification record.
3. **Alternatives considered:** merge origin/master wholesale; add a new controller; begin neural inventory/training; create five new services. All rejected as destructive, unnecessary or premature.
4. **Why selected:** baseline/documentation-first reconciliation is reversible, low-resource and required before safe implementation.
5. **Existing code reused:** all current kernel/ledger/spine/eval infrastructure; no new runtime dependency.
6. **New complexity introduced:** one canonical baseline/index document; no runtime complexity yet.
7. **Components removed/consolidated:** none.
8. **Measured:** branch divergence, registry counts, inventory counts, resource posture, program status, neural configuration.
9. **Baseline used:** current HEAD `1837429`, existing frozen canonical verdict/eval-track records.
10. **Measured improvement:** none; this is a baseline, not an optimization.
11. **Uncertainty remaining:** exact runtime behavior of mixed uncommitted changes; branch reconciliation conflicts; completeness of inventory beyond known omissions.
12. **Failed hypothesis:** the implicit hypothesis that more neural architecture is the immediate bottleneck is contradicted by integration/evidence findings.
13. **Regressions:** none introduced by this document.
14. **Computational costs:** bounded read-only inspection; no training; no external spend.
15. **Security implications:** confirms authority boundary and unresolved UCR qualification; does not prove security.
16. **Remains unqualified:** UCR lifecycle, unified state, memory routing, neural operational use, real entrepreneurial competence, ecosystem intelligence, production IAM/RLS/DR.
17. **Real-world evidence:** limited kernel/venture records described above; no paying customer or forward-validated outcome.
18. **Operator involvement required:** approve/deny experiments, provide Gate-A facts/review/consent, execute or explicitly authorize live external actions, decide branch reconciliation and S3+ openings.
19. **Work permitted next:** read-only verification, branch reconciliation planning, failing tests for lifecycle trace gaps, minimal integration repair.
20. **What would justify reversal:** evidence that this baseline misclassifies a qualified component, omits a material authority path, or conflicts with frozen protocol facts; corrections must invalidate dependent conclusions explicitly.

---

## 16. Immediate operator blockers

| Blocker | Why autonomous resolution is impossible | Affected gate | Safe parallel work |
|---|---|---|---|
| approve/deny drafted experiment proposals | approval is an operator authority decision | S1/Gate B | prepare clearer proposal comparison and risk summaries |
| independent professional technical review | independence cannot be self-generated | Gate A/S2 | prepare review packets and evidence manifests |
| consenting owner/participant | consent cannot be fabricated | Gate A/S2 | prepare consent forms and participant materials |
| metric result/landing/waitlist closure | requires authorized external execution or explicit zero-closure decision | Gate B | implement measurement/reconciliation and draft artifacts |
| branch reconciliation approval for protected histories | destructive/semantic merge risk | Phase 0 | produce diff/test plan without merging |
| S3–S8 opening | explicit operator decision required | later stages | continue only dependency-safe local integration work |

---

## 17. Baseline decision

**Decision: BASELINE_ACCEPTED_FOR_RECONCILIATION, NOT QUALIFIED_AS_SYSTEM.**

The repository contains substantial useful infrastructure and a disciplined evidence/governance direction. It does not yet contain a qualified unified economic intelligence runtime. The next justified engineering target is lifecycle/state integration and UCR repair under frozen tests. No new neural model, new agent, new scheduler or external action is justified by this baseline.
