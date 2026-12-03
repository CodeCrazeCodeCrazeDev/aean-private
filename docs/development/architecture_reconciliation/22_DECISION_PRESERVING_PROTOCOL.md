# Decision-preserving learning research protocol (CEA-01 Task 7/8 framework)

Status: FRAMEWORK — population depends on replica-test outcome.
Frozen sections marked [FROZEN]; conditional sections marked [COND].

## Research hypothesis [FROZEN pending replica outcome]
H-final determination awaits cea01_replica_test.json. The hypothesis
space has been narrowed by measurement to:
 (a) adaptation damage is real but behaviorally latent at cycle-1
     intensity — requires multi-cycle compounding or harder training;
 (b) destruction is a stochastic-training draw — high-variance outcome
     of unseeded optimization, not a deterministic adaptation effect;
 (c) the original collapse measurements are dominated by eval noise
     (n=9, unseeded sampling, unpaired cycle environments).

## Already-established constraints on any future experiment [FROZEN]
1. torch.manual_seed + training-seed declared as experimental factor;
   single draws are inadmissible as evidence (R1-R3 reproducibility debt).
2. Training-window overlap ~87% between cycles makes post-cycle-1
   continual training vacuous at current lr/epochs — convergence-to-
   fixed-point confirmed with fresh-data control. Any future continual
   experiment must justify why its window/epochs escape this.
3. Aggregate on-buffer MAE is inadmissible as a model-quality measure;
   only counterfactual paired evaluation (snapshot/restore ground truth)
   measures planner-relevant prediction quality.
4. Decision-level evidence requires divergence measurement on states
   the candidate policy actually visits — rules-manifold probes are
   insensitive (prior dominance documented).
5. Eval noise floor must be measured per experiment by repeated FROZEN
   eval before cross-arm comparisons are interpreted.

## Suspension conditions [FROZEN]
Per parent directive: if no learning method demonstrates useful
incremental economic capability, frozen/statistical baselines are
retained. Neural continual adaptation remains suspended unless a
controlled intervention reproducibly repairs decision performance —
and the replica test must first establish that damage itself
reproducibly exists.

## Conditional next experiments [COND — do not execute before freeze]
E1 (if damage reproducible): multi-cycle replication with seeded
   training, n>=5 training draws, measuring divergence-vs-training-draw
   distribution rather than point outcomes.
E2 (if damage stochastic): variance-reduction experiments — lower lr,
   bounded updates — each mechanism isolated, per parent directive.
E3 (ranker co-adaptation): justified ONLY if damage is reproducible
   AND decision-level divergence is demonstrated; training ranker to
   repair behavior that was never damaged is not a result.
