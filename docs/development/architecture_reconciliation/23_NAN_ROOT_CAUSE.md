# Destructive-learning TRUE root cause: numerical divergence to NaN [MEASURED 2026-12-04]

## Evidence chain (all reproduced)

1. Exact harness-replica cycle-1 training (192 transitions — same count
   as original REPLAY cycle-1) produces a transition model with
   29/33 tensors pure NaN (data/replay_c1_core.pt). Ranker untouched.
2. use_nll=True: loss is 0.5*(err/exp(logvar)+logvar) — the classic
   unbounded-NLL instability. logvar collapse or negative spike makes
   err/exp(logvar) explode.
3. Ordinary training already shows gradient-norm spikes to 261
   (unclipped; AdamW lr=1e-3) — divergence is a stochastic event
   depending on batch order (torch.randperm UNSEEDED).
4. A manual re-run of identical training did NOT diverge — confirming
   run-to-run variance: destruction is a lottery, not a certainty.
5. Once NaN: gradients are NaN, further training is vacuous — explaining
   the constant parameter hashes across cycles 2-3 previously misread
   as "convergence to fixed point" (17_ and 21_ documents; corrected
   here — the buffer-overlap arithmetic was real but the constant hash
   was numerical death, not convergence).
6. Compressed repro (4 collection episodes) did not diverge and showed
   ZERO behavioral divergence — consistent: no NaN, no destruction.
7. H1 (ranker-WM incompatibility) and H2-frame catastrophic-forgetting
   interpretations are DEMOTED: the decision-level evidence never showed
   divergence because stable adaptation barely changes behavior at this
   training intensity, and collapsed runs were NaN artifacts.

## Status of earlier claims — corrections

- "REPLAY/HEADS destructive continual learning" [RETRACTED AS LEARNING
  EVIDENCE]: valid as measurements of a numerical-stability failure,
  invalid as evidence about continual learning proper. Artifact preserved.
- "convergence to fixed point" [DEMOTED to unproven]: constant hashes
  are fully explained by NaN-absorbing-state.
- Counterfactual prediction damage ratios (1.155/1.205/1.47) measured on
  the NON-diverged compressed repro remain valid evidence that even
  stable light adaptation degrades off-policy prediction — but its
  decision relevance is unproven (zero behavioral divergence observed).

## Implications per parent directive

The prescribed Task-7 mechanisms — lower learning rates, bounded
parameter updates — are the CORRECT repair candidates, but they are
bugfixes to a numerical instability, not continual-learning research.
The proper sequence: (1) implement stabilization (grad clipping,
logvar clamping, seeded training) as a CORRECTNESS FIX with regression
evidence; (2) only then re-ask whether stable continual adaptation
produces useful economic capability, under a fresh frozen protocol with
adequate power. Ranker co-adaptation is NOT justified: there is no
evidence of a ranker-compatibility problem — the failure never reached
the decision system through model quality at all.
