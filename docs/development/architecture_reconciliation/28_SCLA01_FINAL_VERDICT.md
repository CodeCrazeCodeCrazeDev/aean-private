# SCLA-01 final verdict [MEASURED 2026-12-04, commit HEAD]

## The planner-sensitivity scan resolves the program

divergence neural-vs-persistence (6 stratified probes, deterministic search):
  n_sims=8  (DEPLOYED): 0.0 / 0.0 / 0.0 at depths 1/2/4 — and neural
      action variety is literally {1}: ONE constant action for every
      state, stratum, depth, and transition model
  n_sims=32 (4x budget): divergence 1.0 / 0.833 / 0.667 — transition
      content strongly shapes decisions; variety {1,4,5,8,10}

## Conclusions

1. At the operational budget the PUCT policy collapses to a constant
   action; all behavioral variation in historical experiments came from
   sampled-imagination noise, not state-dependent search. The world
   model is decision-irrelevant AT THE DEPLOYED CONFIGURATION — not in
   principle (it matters at 4x budget).
2. This retrospectively explains the entire negative-result cascade:
   Phase-4 neural/statistical parity, memory nulls, continual-learning
   nulls — the component being adapted could not affect decisions at
   the budgets used. The NaN collapse was the exception that proves it:
   only arithmetic poisoning (not content) could reach the decisions.
3. A-F continual-learning comparison: correctly NOT RUN — it would
   measure noise around a constant policy. Justification documented,
   not a dropped obligation: the prerequisite gate measurement failed
   the program, not the experiment.
4. Ridge-MPC/rules retained as operating baseline — they actually use
   their forward models in scoring, unlike PUCT-at-8-sims.

## Established this program phase (implementation-level, Codex pending)

- numerical integrity: stress battery 11/11, bitwise seeded
  reproducibility, zero global-RNG mutation, fail-closed rejection
  verified for injected failures, 8-seed finite-rate 1.0, saturation
  measured and fixed (45.5% -> 0.0), both training routes hardened
- NS11 CLOSED with T1-T4 evidence; NS findings classified (27_)
- all historical artifacts preserved incl. invalid/negative results

## Honest status of remaining directive items

- Task 6 eval noise floor: DEFERRED-WITH-JUSTIFICATION — cross-arm
  comparison moot while the policy is budget-collapsed; noise floor
  matters again only if a viable decision configuration is found
- Task 8 A-F comparison: NOT RUN (justified above)
- Task 5 Codex independent review: REQUIRED before any confirmation —
  implementation evidence herein is not independent qualification
- D3/D4/D5 engineering: unchanged priorities, not blocked by this work

## The only worthwhile neural-forward experiment left

If the operator wants neural planning at all, the single admissible
question: does high-budget PUCT (n_sims>=32) with the neural model beat
ridge-MPC economically, at acceptable CPU cost? This requires a fresh
frozen protocol with compute budget justification — and should first
reproduce that high-budget neural decisions track oracle better than
persistence does (weak signal observed: probe 4 oracle=4=neural,
persist=8; n=6 insufficient). Without that, the statistical baseline
is the end of the road — and an honorable one: it uses its model.

## Final CSI-1 progression verdict

NO_ADVANCE for neural continual learning — not because learning is
destructive (it never verifiably happened) but because the substrate
it would improve cannot affect decisions at feasible budgets.
Architectural bottleneck classified per Task 10. Statistical/frozen
baselines retained. All negative evidence preserved.
