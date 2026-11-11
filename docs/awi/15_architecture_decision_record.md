# 15 — Architecture decision record (AWI, ADR-001)

Date: 2026-11-08. Status: **Phase-1 confirmed exploratory decision**
(`awi-mech-v2` replicated v1 on untouched seeds) — still not a final
A/B/C verdict; that requires the E1–E8 ladder on independent
environment families.

## Decision

For the hidden-mechanism problem tested (`settle_delay_months` 2–6 in
`env/economy.py`), retain **Architecture C in its equation-composition
form** (`ConstructedTransition`: base ridge + detected settlement-lag
term wired into the cash field) over:

- Architecture A (single universal ridge): rejected — misses the lag
  term it cannot express; cash miss 0.41–0.45 vs 0.18–0.19.
- Architecture B (retrained specialist): rejected — probe-only refit is
  data-starved (0.51–0.58); the fair pooled refit cannot express lag
  either (0.41–0.43).
- Feature-stack composition (`constructed_feat`): rejected at this
  evidence budget — cannot learn the mechanism from ~200 examples.
- Explicit BIND/UPDATE/… operator routing: **rejected without
  implementation**, per mandate §4 — the mechanism scan + equation
  override achieved oracle-level recovery with ~100 lines and zero
  learned routing overhead.

## Why (measured)

`awi-mech-v1` (`data/awi_mech_v1.json`, 3 train × 4 eval seeds):
detection 15/15 + 3/3 reject; cash miss 0.19 vs 0.43 stale & pooled;
safety +4pp acc, −18% false-approve; headroom +1.094 vs +0.95 reward,
0.36 vs 0.41 death. Constructor overhead: one median scan — negligible.

`awi-mech-v2` (`data/awi_mech_v2.json`, untouched seeds, delay grid
{2,3,4,6} × probe {4,10,20} + citizens/tom): detection promote 42/42,
control reject 42/42; correct lag everywhere except probe=4 ties and
one d6_p10; constructed < stale AND pooled in 42/42 cells and ≈oracle;
substrates hold (0.17–0.19 vs 0.44–0.50). GRU implicit construction
falsified at this budget (0.59–0.83 cash miss, worse than stale).
Decision layer: safety replicates (+acc, −fa); headroom positive D≤4,
mixed D=6 (retrain_plain survives deep troughs by accidental
pessimism); gate task null again.

## What could reverse this decision

1. A learned recurrent model with memory matching the lag recovery
   without explicit construction — **tested in v2: GRU hid=64 at
   matched evidence budget loses badly** (0.59–0.83). Undertraining is
   plausible; the surviving claim is "at CPU-class budget", not
   "RNNs can't". A properly trained sequence model remains the
   strongest re-opener.
2. Mechanisms lacking an accounting fingerprint: **confirmed in v3**
   — `price_latency` (implemented, env-tested) is below the detection
   evidence floor AND near-inconsequential to predictions; the scan
   even false-promotes. New promotion rule: detection proposes,
   held-out validation decides; a composed model that regresses vs
   its base is rejected.
3. High-dimensional, non-parametric mechanism changes (lag>6 already
   out of grammar) where finite libraries can't reach.
4. **New from v2**: detection is under-determined at tiny evidence
   (probe=4 lags tie at err≈0; argmin picks short). And wrong-lag
   composition can beat no composition yet trail retrain_plain on
   safety — detection errors propagate into decisions; a confidence-
   gated promote threshold is warranted before autonomy.

## Consequences

- The env now carries a hidden `settle_delay_months` flag + receivables
  pipeline; obs schema unchanged (test-pinned); trace `hidden` records
  ground truth for evaluators only.
- `awi/` package is the constructor home: `collect` (history-aware
  transitions + snapshot capture), `constructor` (scan + compose),
  `decide` (gated/headroom policies + safety labels).
- Next gate before scaling C: reproduce on an independent mechanism
  (not a reparameterization of settle delay) and on the citizens/ToM
  env substrates, and pit against a memory-capable learned baseline.
