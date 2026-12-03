# Complete component inventory (AEAN-ARQ-001)

Pinned candidate 4684cb2. Classification: OPERATIONAL (in production
advisory path) / EXPERIMENTAL (research consumers only) / REFERENCE
(untrained implementation) / RETIRED.

## Decision spine (OPERATIONAL)
- ops/decision_spine.py — evidence->context->arms->advisory cards
- ops/intelligence_router.py — measured-evidence provider routing,
  fail-closed abstain (canonical typed advisory interface)
- eval/baselines.py rules_policy — deterministic operating baseline
- belief/ persistence+EWMA+ridge statistical beliefs
- ops/cognitive_runtime.py — 12-stage lifecycle control plane (observe,
  ground, understand, predict, generate_alternatives, evaluate,
  challenge, authorize, execute(synthetic), observe_outcomes, learn,
  improve_or_terminate)
- kernel/approval/receipts (SQLite durable cursors, ucr_runs/ucr_receipts)

## Governance/evidence (OPERATIONAL)
- belief/causal_gate.py — asymmetric causal-claim levels
- belief/forecast_scoring.py — Brier/coverage proper scoring
- ops/commercial_readiness.py + scripts/gate_a_* — Gate A machinery
- audit/ frozen manifests + QUALIFICATION_CERTIFICATES.json

## World-model/neural (EXPERIMENTAL unless noted)
- ops/unified_core.py NeuralTransitionModel/K3Loop — the only neural
  component with positive decision-level measurements; checkpoints
  data/ens_core_60xx/70xx.pt (untracked, sha256-manifested)
- aean/backbone.py KimiK3Backbone — REFERENCE, zero importers
- aean/loop_transformer.py — REFERENCE, probe consumers only
- aean/recurrent_backbone.py SharedRecurrentCore — EXPERIMENTAL optional,
  cache correctness unestablished
- ops/brain.py — REFUSES pending AEAN-v1 (no operational LLM)

## Providers (LEGACY/RETIRED)
- aean/hf_route.py nanbeige4_1 — registered, never exercised
- Qwen — RETIRED 2026-11-26, modules removed, receipts frozen

## Data/memory (fragmented — consolidation debt)
- SQLite kernel store (authoritative for lifecycle)
- venture JSONL projections (append-only history)
- memory.py episodic/semantic research memory (ucr-line)
- bridge/projection layers — ownership matrix in docs/90-92 contracts;
  atomic cross-store writes absent (standing blocker)

## Synthetic environment (research substrate)
- env/economy.py, population.py, agent_model.py, env/trace.py
  action_grid (11 actions, BUY(2)/KILL(9) excluded by frozen protocol)
- eval/harness + baselines + aecs benches

## Duplicate/conflicting implementations (reconciliation debt)
- lifecycle protocols: codex-16-stage (never operationalized) vs
  devin-12-stage (implemented/passed) — contract governance decision open
- document-contract test expectations: megaplan-line vs ucr-line (8
  regression failures, classified debt 02B)
- memory/state ownership fragmented across 4 layers (above)
