# Executable architecture and component boundaries

Pinned source revision is recorded in the [repository reconciliation](01_REPOSITORY_RECONCILIATION.md). Arrows show source calls or writes. Dotted arrows indicate component or research relationships outside the operating path.

## Local entry points
```mermaid
flowchart LR
  Browser --> Cockpit["serve_cockpit.py → cockpit app"]
  Operator --> CLI["scripts/venture_cycle.py"]
  CLI --> Objective["objective_pipeline.run_pipeline"]
  CLI --> WS["VentureWorkspace"]
  CLI --> Bridge["jsonl_bridge, optional kernel DB"]
  Cockpit --> Views["Local setup/login and operator views"]
  Test["Synthetic lifecycle runner"] --> UCR["UnifiedCognitiveRuntime"]
  UCR --> WS
  UCR --> Objective
  UCR --> Agent["AgentLoop.choose"]
  UCR --> Executive["ExecutiveCore.tick"]
  UCR --> Founder["Founder Tick baseline card"]
  UCR --> Kernel["TrustedToolRegistry → kernel"]
```

## Components and reachability
```mermaid
flowchart LR
  Objective --> Templates["Lexicons and deterministic templates"]
  Objective -. separate caller seam .-> Semantic["semantic_enhance_frame"]
  Worker["brain_worker.py"] --> Brain["BrainClient"]
  Research["run_research_cycle"] --> Retriever["Injected retriever"]
  Research --> Hypothesis["Optional HypothesisEngine"]
  UCR --> Beliefs["metric_stream → AgentLoop"]
  UCR --> State["BusinessStateService and projections"]
```

## Experimental neural branch
```mermaid
flowchart LR
  Checkpoint --> Ranker
  Checkpoint --> K3Loop
  Ranker --> PUCT
  K3Loop --> PUCT
  PUCT --> Simulator
  Rules --> Simulator
  Ridge --> Simulator
```

## Data and authority
```mermaid
flowchart LR
  CLI --> Ledger["Venture JSONL event log"]
  Ledger --> Bridge --> SQL["Kernel SQLite projection"]
  UCR --> Ledger
  UCR --> Receipts["SQLite runtime receipts"]
  Operator --> Review["Durable local review"]
  Review --> UCR
  UCR --> Synthetic["Local synthetic tool only"]
```

## Learning and promotion
```mermaid
flowchart LR
  Outcome --> Attribution --> Beliefs
  Beliefs --> AgentLoop
  ProposedChange --> Verifier["Standalone adaptation verifier"]
  Baseline --> Verifier
  Verifier --> Certificate["Advisory eligibility"]
  Certificate -. separate operator authority .-> Promotion
```

| Component | Status in restricted profile | Source boundary |
|---|---|---|
| Cockpit | ACTIVE_OPERATIONAL, loopback startup | `scripts/serve_cockpit.py` |
| Objective pipeline | ACTIVE_OPERATIONAL, deterministic drafts | `scripts/venture_cycle.py:271,307`; `ops/objective_pipeline.py:393` |
| Semantic enhancement | IMPLEMENTED_NOT_INTEGRATED | `ops/semantic_enhancement.py:64`; no production pipeline caller |
| Brain client | IMPLEMENTED_NOT_INTEGRATED into objective extraction; separate worker; remote EXTERNAL_BLOCKED | `scripts/brain_worker.py:35`; `ops/brain.py:219` |
| Research loop | IMPLEMENTED_NOT_INTEGRATED with current CLI/runtime | `ops/research_loop.py:186` |
| Hypothesis engine | INTEGRATED_NOT_QUALIFIED as research evidence updater | `ops/research_loop.py:111` |
| Belief, BusinessStateService | INTEGRATED_NOT_QUALIFIED economically | `ops/cognitive_runtime.py:607,721` |
| AgentLoop, Founder Tick, Executive Core | INTEGRATED_NOT_QUALIFIED economically | `ops/cognitive_runtime.py:743–803` |
| Unified runtime | INTEGRATED_NOT_QUALIFIED for release; synthetic diagnostic reproduced | `ops/cognitive_runtime.py:256` |
| Venture workflow | ACTIVE_OPERATIONAL for local drafts | `scripts/venture_cycle.py` |
| Governance kernel | ACTIVE_OPERATIONAL within local profile | `ops/kernel.py:892` |
| Adaptation verification | IMPLEMENTED_NOT_INTEGRATED as a production promotion route | `ops/adaptation_verification.py:168` |
| Neural planning | SUSPENDED for operations, EXPERIMENTAL in simulator | `aean/planner.py:692`; see [closure](07_DCA01_INDEPENDENT_CLOSURE.md) |
