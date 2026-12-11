# 16 — Next experiment plan (AWI)

Status: v2 items RUN (2026-11-08); remaining items open.

## Done in v2 (`awi-mech-v2`, data/awi_mech_v2.json)

- ✅ Confirmation on untouched seeds + delay sweep {2,3,4,6} + probe
  sweep {4,10,20} + citizens/tom substrates: see docs/awi/11b.
- ✅ Memory-capable baseline: GRU hid=64 — falsified at matched budget
  (0.59–0.83 cash miss vs stale ~0.45).
- New boundary found: detection under-determined at probe=4 (ties →
  short lag); wrong-lag compose < no-compose on safety in one cell.
- Open follow-up: confidence-gated promote threshold (report per-lag
  margin, defer when err(d*)≈err(0) or when multiple lags tie); a
  properly-trained sequence baseline at larger budget; gate task
  remains a standing null.

## Remaining plan

Re-run the *amended* protocol (headroom + safety + pooled arm
precommitted this time) on untouched train/eval/decision seeds, plus:
- delay sweep {2,4,6} — does detection+compose hold off the tested
  point; is the decision benefit monotone in trough depth?
- probe-size sweep {4,10,20} — sample-efficiency curve of
  detection+composition vs `constructed_feat`/`retrain_plain` (the
  feature-stack arm should close the gap with data; quantifies the
  "structure vs data" crossover).
- memory-capable learned baseline — a small GRU over the (obs,action)
  sequence with the same evidence budget: the strongest remaining
  "implicit construction" competitor before crediting explicit
  construction.

## Second mechanism family (E4 generalization)

Settle delay fingerprints through the cash identity. Next mechanism
should NOT: candidates already expressible in the env —
`feedback_delay` is visible in pending effects on quality/reputation
(partial fingerprint), whale-churn is episodic (event fingerprint),
regime transitions are Markov (differentiable but stochastic). A
mechanism with a noisier signature tests whether the library-scan
approach survives off the deterministic-conservation case.

## Transfer (E8 precondition)

- Same mechanism, different substrate: DONE in archived
  `awi-mech-v2` cells (`citizens`/`tom`, `[MEASURED]`). Detection
  does NOT degrade under micro-generated demand: `scan_settle_lag`
  promotes at lag=3 on all substrate cells (residual ~4e-17) with
  `detect_robust` = [3,3,3,3] on every eval seed — the settle
  identity lives on the cash flow, which is exact regardless of
  demand microstructure.
- Environment B (mandate §13): DONE — `awi-mech-v6` (`[MEASURED]`,
  `CROSS_DOMAIN_SUPPORTED`). `env/warehouse.py` (weekly inventory,
  hidden inbound pipeline lag) replicates the full lifecycle: 6/6
  lag-exact detection (residual 0.00), composed model at 0.000
  next-arrived miss vs ~0.60 stale, TEST gate correct 6/6. See
  `docs/awi/11_experimental_results.md` §11f. Remaining Env-B
  extensions: deep-queue decision credit (D=5 tied naive) and a
  stochastic/jittered pipeline delay (the identity here is exact —
  a noisier fingerprint is untested in this ontology).

## Standing warnings carried forward

- Never count simulated replay labels as observed evidence — the
  safety labels are env-replay ground truth inside the toy sim; they
  validate the method, not a real market.
- Keep the `gate` null on record; if a future variant makes the veto
  bind, report it as a new cell, not a rewrite of this one.
