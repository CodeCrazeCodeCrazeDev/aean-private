# Architectural bottleneck verdict: the world model is decision-irrelevant [MEASURED 2026-12-04]

## Measurement (Task 7, scripts/scla01_wm_contribution.py)

Same ranker, same planning budget (n_sims=8 depth-2), same 12 stratified
probe states (ordinary/shifted/crisis), only the transition varies:

- neural K3Loop vs PERSISTENCE (imagines NOTHING ever changes):
  action divergence 0.0, param divergence 0.0 — identical everywhere
- neural vs ridge statistical: identical everywhere
- persist vs ridge: identical everywhere

## Interpretation

Under the existing planner configuration the transition model's CONTENT
does not influence decisions at all. The decisions are driven by the
ranker's prior/value structure; imagined dynamics contribute nothing
measurable, even at crisis states where dynamics decide survival. This
is the Task-10 architectural-bottleneck case: measurement must precede
any further neural training, because training a component that cannot
affect decisions is definitionally pointless.

## Reconciliation with the NaN collapse (consistency proof)

If the WM is decision-irrelevant, why did NaN adaptation collapse
survival? Because arithmetic poisoning is not content: NaN imagined
states produce NaN edge rewards/values in PUCT selection, corrupting
the selection arithmetic itself — the search degenerates independent
of what the dynamics say. Confirmed by the divergence asymmetry:
NaN model 100% decision divergence; content-altered models 0%.

## Consequences for the program (per Task 10)

1. The A-F continual-learning comparison (Task 8) is demoted: training
   the transition cannot change economic behavior under this planner —
   the experiment would measure nothing. Running it anyway would waste
   the compute budget the directives repeatedly protect.
2. The decisions live in the RANKER (prior + value heads). This is now
   measured evidence — but ranker adaptation remains gated: the correct
   next experiment is a PLANNER-SENSITIVITY diagnostic, not ranker
   training. Specifically: at what search budget/depth does transition
   content begin to matter, if ever? If the answer is "never at any
   feasible budget", the imagination architecture itself is the wrong
   substrate and the statistical/rules baseline verdict is final.
3. Sensitivity caveat honestly recorded: unsampled depth-2 decisions in
   this diagnostic were uniform (action 1 everywhere) — behavioral
   diversity in the deployed configuration comes partly from sampled
   imagination noise, not state-dependent search. This strengthens
   rather than weakens the bottleneck verdict.
4. Ridge-MPC/rules operating baseline: further strengthened — they at
   least USE their forward model in decision scoring (ridge_pol scores
   actions by predicted delta; PUCT apparently does not).

## Required next measurement (small, decisive)

planner-sensitivity scan: decision divergence neural-vs-persistence as a
function of n_sims in {8, 32, 128} x depth in {1, 2, 4} on the same
probes, plus oracle-value sanity anchors. Cost ~1-2h CPU. This is the
gate measurement for any future neural world-model work.
