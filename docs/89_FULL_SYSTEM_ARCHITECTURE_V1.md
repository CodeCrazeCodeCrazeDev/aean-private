# Full system architecture v1

Date: 2026-11-26. Contract: `full-system-architecture-v1`.
Status: **current as-built plus target overlay** `[REPO]` — machine-checked by
`ops/architecture_registry.py`. This document authorizes nothing.

This is the canonical reconciliation of the three architecture views:

1. full system / enterprise architecture;
2. world-model, neural-model and decision-search architecture;
3. training, evaluation, promotion and learning-governance architecture.

It corrects the main representation error made by earlier high-level diagrams:
experimental layers and target layers were visually adjacent to built machinery,
which made them easy to misread as shipped. Here every plane, route and layer
carries an explicit status. Cognition and models remain advisory; the kernel,
approval machinery and operator remain the only authority path.

## 1. Non-negotiable authority shape

- The hash-chained evidence/audit spine is authoritative. Derived projections
  are views, never truth.
- Cognition proposes; the operator/kernel disposes.
- Protected execution requires approval/permission, tenant policy where
  applicable, budget, idempotency and a receipt.
- Simulated, counterfactual, proxy, inferred, missing and observed records are
  distinct. Simulated results never become observed outcomes.
- Correction invalidates dependents; unknown is not zero.
- Training/evaluation can recommend promotion but cannot promote, deploy,
  spend, send, purchase or change permissions.
- Qwen is retired as of 2026-11-26. `aean/hf_route.py` currently registers only
  the local-snapshot Nanbeige route. AEAN model v1 is a proposal, not a build.
- Production IAM/RLS/DR, live payment execution, purchase authorization,
  real-world competence and scale remain false.

## 2. Full system diagram

```mermaid
flowchart TB
  OP["Operator — root authority"]
  UI["cockpit / weekly / program status<br/>review, decide, steer"]
  EXT["Untrusted external sources<br/>web · files · inboxes · forms · receipts"]
  WORLD["External world<br/>email · deploys · APIs · customers · providers"]

  OP --> UI

  subgraph L1["L1 observation space — partial"]
    INTAKE["intake adapters<br/>web · review · waitlist · inbound · metrics"]
    OBS["typed observations<br/>source · event time · known_at · units<br/>provenance · verification state"]
    INTAKE --> OBS
  end
  EXT --> INTAKE

  subgraph L0["L0 evidence and authority spine — built with known storage gaps"]
    JSONL["venture JSONL hash chains"]
    KERNEL["Kernel SQLite<br/>ventures · tasks · reports · artifacts<br/>permissions · receipts"]
    BRIDGE["jsonl_bridge<br/>idempotent reconciliation"]
    CLAIMS["claim graph<br/>correction/dependency invalidation"]
    APPR["approvals<br/>pending → decision → execution"]
    GATE["execute_tool<br/>permission + tenant policy + budget<br/>idempotency + receipt"]
    CHAIN["hash-chained event log"]
    JSONL <--> BRIDGE
    BRIDGE <--> KERNEL
    KERNEL --> CLAIMS
    KERNEL --> CHAIN
    APPR --> GATE
    GATE --> CHAIN
  end
  OBS --> JSONL
  OBS --> KERNEL

  subgraph COG["cognitive decision plane — advisory only"]
    MEM["memory / beliefs<br/>persistence · EWMA · ridge · CUSUM"]
    HYP["hypotheses + adversarial review"]
    FC["forecasting + statistical baselines"]
    EN["unified decision envelope<br/>recommend · defer · abstain · stop/pivot"]
    AECS["AECS / AgentLoop / FounderLoop<br/>scored proposals only"]
    MEM --> HYP
    HYP --> FC
    FC --> AECS
    AECS --> EN
  end
  KERNEL --> MEM
  JSONL --> MEM

  subgraph SIM["world model and search — synthetic/advisory"]
    ENV["EconomyEnv + citizens + competitors"]
    WSIM["worldsim futures<br/>basis=simulated"]
    PLAN["planner / PUCT / MCTS"]
    BOX["sandbox certificate<br/>uncertainty · margin · defer"]
    ENV --> WSIM
    WSIM --> PLAN
    PLAN --> BOX
  end
  MEM --> FC
  BOX --> EN

  subgraph EXEC["bounded execution plane"]
    ADAPT["local/read-only/draft adapters"]
    SMTP["email provider — dry-run default"]
    NET["Netlify provider — dry-run without token"]
    IMAP["mailbox/forms pull — consent gated"]
  end
  GATE --> ADAPT
  GATE --> SMTP
  GATE --> NET
  GATE --> IMAP
  SMTP --> WORLD
  NET --> WORLD
  WORLD --> IMAP
  ADAPT --> RCPT["receipts and observed outcomes"]
  SMTP --> RCPT
  NET --> RCPT
  IMAP --> RCPT
  RCPT --> CHAIN
  RCPT --> OBS

  EN -->|typed proposal only| APPR
  UI -->|approve/reject/steer| APPR

  subgraph BIZ["venture + marketplace control plane — records only"]
    LC["venture lifecycle / viability / decision corpus"]
    MKT["packages · quotes · work orders<br/>disputes · settlement candidates"]
    CLOSE["outcome loop / closeout<br/>continue · redesign · terminate"]
  end
  JSONL --> LC
  KERNEL --> LC
  LC --> EN
  MKT --> APPR
  RCPT --> CLOSE
  CLOSE --> MEM
```

## 3. Architecture planes

| Plane | Current status | Authority effect | Main known limit |
|---|---|---|---|
| evidence/authority | as-built with known gaps | authoritative kernel/evidence/audit spine | stores remain physically split; no atomic cross-store writes |
| cognitive decision | prototype advisory | proposals, abstention and approval requests only | no consenting-customer calibration |
| world model/search | synthetic research | simulated certificates and diagnostics only | neural WM/search not promoted for real decisions |
| model/training | experimental, not promoted | candidate checkpoints/scores only | Qwen retired; Nanbeige weights missing; v1 unbuilt |
| evaluation/promotion | built for research | append-only evidence and recommendations | mostly synthetic/proxy evidence; no auto-promotion |
| execution/provider | bounded prototype | sole external-effect path after kernel gates | dry-run defaults; provider isolation unqualified |
| venture lifecycle | partially instrumented | read-only lifecycle/outcome projections | real decisions with outcomes remain sparse |
| marketplace/commercial | contract prototype, commerce disabled | commercial records, not transaction authority | provider rights/payments/customer demand unverified |
| security/privacy/resilience | bounded local partial | fail-closed local guards and recovery evidence | production IAM/RLS/DR absent |
| operator experience | local console built | visibility and review queues | operator capacity/SLOs unmeasured |

## 4. World model, neural model and decision search

```mermaid
flowchart TB
  subgraph SYNTH["synthetic economy"]
    GEN["generation / SectorAxes"]
    ENV["EconomyEnv<br/>stocks · flows · market clearing · regimes"]
    POP["citizen cohorts"]
    COMP["competitors / investor models"]
    TRACE["trace + paired counterfactual replay"]
    GEN --> ENV
    POP --> ENV
    COMP --> ENV
    ENV --> TRACE
  end

  OBS["obs_tokens / typed state"] --> STATE["TypedStateEncoder"]
  TEXT["text/evidence"] --> TOK["ByteBPE"]
  STATE --> MERGE["token/state/media merge"]
  TOK --> MERGE
  MERGE --> BACK["KimiK3 backbone<br/>AttnRes + KDA/GatedMLA + FFN/MoE"]
  BACK --> H["decision hidden state"]
  H --> POL["policy/action params"]
  H --> VAL["value · regret · uncertainty · death"]
  H --> WM["world-model bins"]
  H --> ENS["ensemble disagreement"]
  H --> REW["reward head"]

  subgraph ALT["parallel experimental routes"]
    RANK["GRU/MLP/Cont rankers"]
    PERSIST["persistence/ridge transitions"]
    LOOP["LoopTransformer reference"]
    NAN["Nanbeige HF route<br/>weights missing"]
    V1["AEAN model v1 typed decision surface<br/>proposal only"]
  end

  ENV --> GRID["action grid"]
  GRID --> PUCT["PUCT/MCTS/search"]
  POL --> PUCT
  VAL --> PUCT
  RANK --> PUCT
  PERSIST --> PUCT
  WM --> SIMF["stochastic simulated futures"]
  ENS --> UNCERT["epistemic/aleatoric uncertainty"]
  SIMF --> CERT["sandbox DecisionCertificate<br/>simulated, never ground truth"]
  UNCERT --> CERT
  PUCT --> CERT
  CERT --> WS["WorldSystem.step<br/>observe → simulate → decide → compare"]
  CERT -->|defer| FALLBACK["rules + VoI / operator review"]
  CERT -->|synthetic commit only| STEP["env.step"]
  STEP --> ERR["prediction error attribution"]
  ERR --> BELIEFS["belief/error history"]
```

Important distinctions:

- `DecisionCertificate` is not permission to act. It is a synthetic decision
  aid with explicit uncertainty and defer behavior.
- `env.step` is synthetic execution. Real execution belongs only to the
  approval/kernel/provider path.
- The measured operating policy remains rules + VoI. Rankers/PUCT are
  experimental decision aids.
- The LoopTransformer is a reference implementation under ablation, not a
  trained foundation model.
- AEAN model v1's typed-decision head is a proposal intended to make malformed
  decision output unrepresentable; it is not built.

## 5. Training, evaluation, promotion and learning governance

```mermaid
flowchart LR
  SIM["synthetic trajectories"] --> WMTRAIN["world-model/policy training"]
  VENT["venture ledgers<br/>real/proxy evidence"] --> GATES["time-safe data gates"]
  TEXT["reviewed text/cases"] --> GATES
  GATES --> SNAP["hash-bound snapshots/manifests"]
  SNAP --> S0["stage 0 language/base"]
  WMTRAIN --> S1["stage 1 world model"]
  S0 --> S1
  S1 --> S2["stage 2 policy RL"]
  S2 --> S3["stage 3 advisor distillation"]
  S3 --> CKPT["candidate checkpoint"]
  CKPT --> FREEZE["hash-pinned frozen artifact"]

  FREEZE --> T1["tier 1 held-out simulation"]
  FREEZE --> T2["tier 2 historical replay"]
  FREEZE --> T3["tier 3 forward decisions"]
  FREEZE --> BAKE["paired baseline bakeoff"]
  FREEZE --> BENCH["FounderBench / RHI / agent/workflow suites"]
  T1 --> STATS["paired intervals · Holm · calibration<br/>regret · defer · cost · operator time"]
  T2 --> STATS
  T3 --> STATS
  BAKE --> STATS
  BENCH --> STATS
  STATS --> REC["promotion recommendation only"]
  REC --> OPDEC["operator promotion decision"]
  OPDEC --> POLICY["operating policy<br/>currently rules + VoI"]
  REAL["real confirmed outcomes"] --> T3
  REAL --> CORPUS["decision corpus<br/>currently far below scale gate"]
```

No part of this flow grants authority. `eval_track`, canonical verdicts,
forgetting gates and benchmark receipts are evidence inputs to an operator
decision, not deployment machinery.

## 6. One-spine/five-layer overlay

| Layer | Current truth | What must not be claimed |
|---|---|---|
| L0 spine | built with known storage gaps | not atomically unified across SQLite/JSON/JSONL |
| L1 observation space | partial read-only adapter built | not universal source coverage |
| L2 tiered memory | X1 positive on synthetic fixture | not shipped production memory |
| L3 looped deliberation | measured DELETE-L3 2026-11-26 — layer deleted per predeclared rule | not a shipped deliberation loop; cheap hypothesis dead |
| L4 async runtime | X3 positive on synthetic scripted workload | not a migrated production runtime |
| L5 ecosystem architect | design-only | no mechanism proposals without real work orders |

## 7. Integration-gap reconciliation

The detailed machine-checked register is `audit/full_system_architecture_v1.json`.
Current counts: 11 partially mitigated, 4 read-only projections done, 5
operator-blocked, 3 external-review-required and 1 open.

| Gap | Status | Remaining truth |
|---|---|---|
| CG/EOS-01 split stores | partially mitigated | read adapters/consistency plus canonical ownership declarations exist; atomic writes/migration absent |
| CG-02 observation schema | read-only projection done | adapter exposes unknowns; source schema still narrow |
| CG-03 hypothesis duality | read-only projection done | bridge joins views; no synchronized truth |
| CG-04 forecast calibration | operator-blocked | prospective target-business outcomes required |
| CG-05 self model | partially mitigated | coverage derivation exists; production/staff/legal completeness absent |
| CG-06 external review | partially mitigated | binding exists; independence and entailment incomplete |
| CG/EOS/MKT customer outcome gaps | operator-blocked | no consenting-customer calibration/economic proof |
| EOS-02 production identity/DR | partially mitigated | local tenant guards/drill exist; production IAM/RLS/DR absent |
| EOS/MKT finance gaps | partially mitigated | local journal/settlement prototypes; no live reconciliation/payment authority |
| EOS-04/MKT-06 lifecycle/order split | read-only projection done | canonical projections exist; no write coordinator/migration |
| EOS-05/07, MKT-02 commercial/legal rights | external-review-required | professional/provider decisions absent |
| EOS-06 support capacity | operator-blocked | staffing/service levels unmeasured |
| MKT-05 taxonomy | partially mitigated | initial validation exists; ontology/schema evolution partial |
| MKT-07 connector isolation | open | no production-qualified isolated execution environment |
| MKT-09 reputation | partially mitigated | counters/source-concentration clues only; no universal score |

## 8. Cross-cutting architecture additions

These are controls that the original three diagrams did not make explicit:

| Control | Status | Why it matters |
|---|---|---|
| policy decision/enforcement separation | partial | approvals/kernel enforce; autonomy evaluation exists but is not yet the sole executor door |
| end-to-end decision trace | partial | no universal correlation id yet spans proposal→approval→receipt→outcome |
| tenant security | partial | local guards exist; production IAM/RLS absent |
| privacy/data governance | partial | PII boundaries exist; unified classification/retention registry absent |
| resilience/recovery | prototype | local encrypted restore drill is not production DR |
| evaluation governance | built for research | freeze pins, append-only runs, forgetting and contract-drift checks exist |
| observability/operator load | partial | cockpit/status/review queues exist; no production monitoring or operator-time SLOs |
| financial controls | prototype | journal/settlement prototypes are not live accounting/provider reconciliation |
| connector supply chain | partial | connector contracts exist; signing/isolated execution/dependency scanning absent |
| model risk management | partial | frozen evals exist; no champion/challenger, shadow deployment or production rollback |

## 9. Contradictions corrected by this contract

- README no longer presents the retired Qwen route as active.
- Qwen retirement date is consistently 2026-11-26 in current operational docs.
- Megaplan T-M now carries an explicit amendment instead of silently directing
  agents toward removed Qwen runners.
- Contract index rows that were stranded after the invariant epilogue are back
  in their proper sections.
- Missing integration contracts are indexed: observation adapter, hypothesis
  bridge, product taxonomy, lifecycle/order projection, self coverage,
  external review, store adapters/consistency, autonomy, viability, decision
  corpus, X1/X2/X3 and loop ablation.
- Target layers L1–L5 are labeled as partial/experimental/design-only instead
  of visually implied production components; L3 is now measured negative
  (DELETE-L3) rather than open.

## 10. Verification

```powershell
$env:PYTHONPATH='.'
python -m scripts.full_system_architecture verify
python -m scripts.full_system_architecture gaps --status operator_blocked
python -m pytest tests/test_full_system_architecture.py -q
python -m scripts.contract_coverage verify
```

The verifier is read-only. It checks canonical plane/flow/layer/route/gap
structure, implementation paths, retired-model drift, README/current-doc
consistency and required contract-index rows. A green result means the
architecture map matches the repository; it does **not** mean production,
commerce, real-world competence or autonomy is qualified.
