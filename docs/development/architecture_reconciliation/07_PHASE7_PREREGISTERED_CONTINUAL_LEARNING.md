# Phase 7 — FROZEN continual-learning contract (AEAN-ARQ-001)

Frozen 2026-12-03 BEFORE any Phase-7 measurement. Runs only after Phase-4
completes (resource policy: bounded parallelism, no oversubscription).

## 1. Candidates

- FROZEN: selected instance 6003, never updated
- MEMORY-ONLY: frozen model + episodic outcome memory consulted at
  decision time (retrieval-adjusted action scoring; no parameter change)
- STATISTICAL: ridge-MPC refit each cycle (the trivial adaptive baseline —
  motivated by its Phase-4 strength; if it dominates all neural adaptive
  candidates, that is the verdict)
- HEADS-ONLY: neural fine-tune of output heads only (transition backbone
  frozen); parameter change verified by hash comparison per cycle
- REPLAY: neural fine-tune with replay buffer mixing new + historical
  transitions (the standard continual-learning recipe)

## 2. Cycle structure (3 controlled cycles)

Stream design: each cycle = 8 training episodes in a regime stream with a
declared drift point (in_distribution episodes for cycles 1-2, shifted_citizens
introduced at cycle 3 — adaptation target). Per cycle:
1. collect transitions from evaluation-policy episodes (train seeds
   cycle-specific: 300+cycle*10+i, never reused across cycles)
2. adapt candidate per its rule (fitting/retraining bounded: <= 10 min
   CPU per cycle, one process)
3. measure: held-out performance on 9 fresh episodes/regime in BOTH
   in_distribution (retention/forgetting) and shifted_citizens
   (adaptation) — eval seeds 400+cycle*10+i, seed_base 6000-series,
   disjoint from everything prior
4. record wall time and peak RAM of adaptation

## 3. Measurements (per candidate per cycle)

- post-adaptation survival/return in both probe regimes
- forgetting: in_distribution survival delta vs the candidate's own
  pre-adaptation baseline (negative = forgetting)
- adaptation gain: shifted_citizens delta vs pre-adaptation
- parameter-change verification: sha256 of affected state tensors
  pre/post (must differ for HEADS-ONLY/REPLAY, must NOT differ for
  FROZEN/MEMORY-ONLY/STATISTICAL-neural-parts)
- learning cost: seconds + peak RAM
- economic decision improvement: regret vs rules on identical episodes

## 4. Rejection gates (frozen)

- any adaptive neural candidate that fails to beat STATISTICAL
  (ridge refit) on shifted_citizens survival by >= 0.05 in >= 2/3 cycles
  is REJECTED — trivial-baseline gate per directive
- any candidate with forgetting worse than -0.10 in_distribution in any
  cycle without compensating adaptation gain >= 0.15 is REJECTED
- inconclusive cycles (within noise floor +-0.09 at n=9x3=27 aggregated
  per cycle across 3 probe repetitions) are reported as NO_CHANGE, not
  success

## 5. Rollback demonstration (frozen)

After cycle 3: restore the pre-cycle-1 checkpoint bytes, verify
bit-identical parameters and identical decisions on a fixed probe state
batch (10 states, exact action match required). Rollback qualifies only
if exact.

## 6. Success criteria

QUALIFIED requires: 3 cycles completed, at least one adaptive candidate
passes all rejection gates, rollback exact, no automatic deployment
anywhere in the pipeline. Partial results report as
QUALIFIED_WITH_LIMITATIONS / NO_ADVANCE per evidence.
