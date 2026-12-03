# Corrections to overstatements [2026-12-04] — Task 1
Preserves all prior documents; corrects interpretive overstatements in
34_CONTRACT_VALIDATION_AND_PILOT_CONFOUND.md and
33_INDEPENDENT_CLOSURE_REGISTER.md. Does NOT reinstate the invalid
best-effort pilot as qualification evidence.

## C1 — visit-margin feasibility at n_sims=8
34_ said qualification is "STRUCTURALLY near-impossible" at n_sims=8.
Overstated: 8 simulations over 11 candidates leave >=3 unvisited, but
nothing prevents concentration — e.g. visits (4,2,1,1,0,...) yields
visit margin 2. What is MEASURED: 0/9 probed states reached the gate
empirically because PUCT's exploration term spreads early visits. The
correct statement: qualification at n_sims=8 is empirically rare on
probed states, not structurally impossible.

## C2 — probe measurements are samples, not universals
"0/9 qualified" and "1/9 qualified" are measurements on a stratified
probe SAMPLE (3 ordinary/3 shifted/3 crisis states). They do not
establish universal qualification rates; the margin-calibration
diagnostic (scripts/dca01_margin_calibration.py) measures rates on a
larger state sample.

## C3 — implementation verification is not independent verification
Closure-register entries marked CLOSED_VERIFIED mean verified by
implementation-side tests and reproduction scripts in this workspace.
Independent verification requires Codex reproduction of closure
against pinned revisions (Task 3/Task 8 package). Register entries are
hereby reclassified CLOSED_IMPLEMENTATION_VERIFIED pending Codex
reproduction; no finding is claimed independently verified.

## C4 — top-two margins do not measure neural-vs-fallback advantage
34_ interpreted flat top-two score margins as hostile to promotion.
Overstated as written: the margin measures separation BETWEEN NEURAL
CANDIDATES, not the advantage of the best neural action OVER THE
FALLBACK. A flat landscape among near-identical top candidates is
compatible with all of them being much better (or worse) than rules.
Whether neural actions beat the fallback is an empirical counterfactual
question — exactly what the margin-calibration diagnostic measures.
The correctly narrowed prior concern is only that IF margins are flat
AND realized neural-minus-fallback deltas are noise-centered, deferral
costs little; that conditional is now being tested, not assumed.
