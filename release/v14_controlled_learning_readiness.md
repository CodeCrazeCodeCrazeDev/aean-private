# V1.4 controlled economic learning — readiness assessment [2026-12-05]

Status: machinery audit complete. **Learning itself is blocked on genuine authorized
outcomes — none exist, and none can be fabricated.** This document records what is
ready, what is missing, and the exact promotion gate the objective requires.
Neural continual learning remains suspended and untouched; nothing here reopens it.

## What the objective requires

Use genuine authorized outcomes to update economic beliefs, forecast calibration,
experience memory, hypothesis confidence, decision performance records, and skills —
with measurable improvement against frozen baselines BEFORE any adapted decision
mechanism is promoted.

## Machinery that already exists [REPO]

| component | status | notes |
|---|---|---|
| `ops/calibration.py` calibration-v1 | operational | predicted-vs-realized pairing, forward-window classification |
| `scripts/forecast_baselines.py` + `forecast_calibration.py` | operational, 19/19 tests [MEASURED] | frozen statistical baselines (persistence/EWMA/ridge) with held-out evaluation — these ARE the frozen baselines the objective references |
| `ops/outcome_attribution.py` | operational | outcome digest verification + attribution |
| `ops/hypotheses.py` posterior updates | operational, chain-verified | hypothesis confidence updates from outcome evidence inside the learn stage; simulated outcomes labelled `simulated_evidence_not_real_world` |
| `ops/founder_tick.py` decision cards | operational | decision-performance inputs (prediction errors, barrier breaches) computed; cards never execute |
| venture ledger outcome records | operational | record_result + correction discipline, append-only, date-disciplined |
| promotion-gate template | exists for neural (`ops/neural_promotion.py`, fail-closed) | the pattern — frozen protocol, certificate requirements, no self-promotion — is directly transferable to statistical adaptation |

## What is genuinely missing (not blocked — buildable now or when outcomes arrive)

1. **No promotion gate for adapted statistical/rules decision mechanisms.** The
   neural gate is research-scoped; there is no equivalent certificate machinery for
   "a recalibrated forecast or updated decision rule beats its frozen baseline on
   genuine outcomes." This is the central missing control and can be built now,
   before outcomes exist — the gate is infrastructure, not learning.
2. **No genuine outcomes.** Zero real venture outcomes exist in the system. Every
   outcome in every test is synthetic and labelled so. Learning cannot begin until
   Gate-A-authorized operation produces real outcomes; anything earlier would be
   training on simulation — exactly what the direction rules forbid.
3. **Experience-memory consolidation policy.** Persistent memory exists (ledger,
   kernel); what is missing is the explicit policy for what outcome-derived
   experience is promoted into decision-influencing memory vs merely archived.
   Design depends on the promotion gate's shape — sequenced after it.

## What is blocked externally

- Genuine authorized outcomes (Gate A pathway — operator inputs, consent, participants).
- Any claim of improvement (requires (2); cannot be fabricated).

## Recommended sequencing

1. NOW: build the adaptation promotion gate (frozen-baseline comparison certificate,
   fail-closed, review-required) — infrastructure independent of outcomes.
2. NOW: define the outcome-evidence contract for learning-eligible records (must be
   observed, consented, non-synthetic, attributed) as a typed schema.
3. WHEN OUTCOMES EXIST: first calibration update against frozen baselines with
   precommitted comparison windows; promotion only through the gate.
