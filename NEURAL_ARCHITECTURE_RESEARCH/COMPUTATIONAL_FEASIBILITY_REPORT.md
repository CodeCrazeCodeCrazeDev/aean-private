# AEAN Computational Feasibility Report

## Constraints

- CPU-only low-memory workstation; repository instructions require `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`.
- No new dependencies beyond the observed environment.
- Disk is constrained; downloading pretrained weights is blocked pending operator disposition.
- No unapproved spend or external actions.

## Feasible experiment classes

- Tiny byte-level language-model substrate ablations with bitwise-paired seeds.
- Synthetic economy decision comparisons using frozen canonical protocols, with runtime in tens of CPU-minutes.
- Statistical baseline and calibration evaluations.
- Offline literature/mechanism verification and mathematical design.

## Currently infeasible/unjustified

- 3B/pretrained local evaluation until weights, memory, and disk are explicitly available.
- Frontier-scale or 10B-class loop-transformer training.
- Claiming capability from vendor benchmark tables without local reproduction.

## Resource decision

Replication of the surviving small mechanism (Model Carving) has completed successfully at tiny scale. Further compute should first go to mechanism isolation or a decision-boundary test with a declared path to Gate 0–3 relevance; broad substrate scale-up remains unjustified.

## substrate-upgrade-v5 measured cost `[MEASURED]`

Fresh-seed replication cost 0.567 wall-hours for 6 arm-seeds (3 seeds × control/carve), approximately 190–569 seconds per arm-seed under concurrent CPU/memory pressure. This is feasible locally. A removal/pressure iso-FLOP experiment would require longer training and is not justified until a decision-relevant use case exists.

## ranker-arch-ordering-v1 measured cost `[MEASURED]`

The four-arm, three-seed counterfactual architecture screen completed in approximately 80 CPU-seconds after implementation/smoke, well below the two-CPU-hour budget. This demonstrates that representation-level action-ordering screens are cheap; the expensive gate remains paired closed-loop canonical evaluation, which should be reserved for arms that pass head-level criteria.

## ranker-carve-ordering-v1 measured cost `[MEASURED]`

The three-arm, three-seed LoopTF/carve ordering screen recorded 173.5 CPU-seconds of model fitting plus environment collection. The LoopTF substrate was roughly 6-10x slower to train than the GRU on the same labels, which is an additional reason it is not an operating candidate even where the carve mechanisms improve its own control.

## ranker-carve-isolation-v1 measured cost `[MEASURED]`

The five-arm, three-seed component-isolation screen recorded 756.1 CPU-seconds of model fitting plus environment collection. This remains feasible but materially more expensive than the first ordering screen because each seed trains four LoopTF variants in addition to the GRU.


## ranker-gated-write-v1 measured cost `[MEASURED]`

The three-arm, three-seed recurrent gated-write transfer screen recorded 39.85 CPU-seconds of model fitting plus environment collection. Each gated arm adds exactly one trainable scalar (105,263 parameters versus 105,262 for GRU) and trains in roughly the same wall-time envelope as the baseline under this workload; observed train-time ratios ranged from 0.37 to 1.30, too variable to claim a consistent speed difference. This is inexpensive enough to require fresh independent replication before any promotion discussion.


## ranker-gated-write-replication-v1 measured cost `[MEASURED]`

The two-arm independent replication recorded 93.39 CPU-seconds of model fitting plus environment collection. This keeps fresh-seed head-level verification cheap; the next expensive gate is paired closed-loop decision evaluation rather than another representation screen.


## ranker-gated-write-decision-v1 measured cost `[MEASURED]`

The paired closed-loop architecture test recorded 865.71 wall-seconds for shared-label training and 432 learned-policy episodes across four tables. This is feasible locally and establishes that paired architecture-vs-architecture decision screens can be run before promotion discussion; the failed result does not justify a larger decision-scale rerun.


## ranker-gated-write-defer-v1 measured cost `[MEASURED]`

The checkpoint-reuse defer-context test completed in 205.75 wall-seconds for 84 paired cells (72 learned-policy cells plus 12 rules cells). This is substantially cheaper than the raw decision protocol because no training occurred and citizen cells used the rules fallback. The measured cost supports checkpoint-context falsification before any expensive new architecture work, while the negative result closes this gated-write decision branch.


## ranker-inkling-ordering-v1 measured cost `[MEASURED]`

The five-arm, three-seed Inkling factorial screen recorded 546.96 CPU-seconds of model fitting plus environment collection. It is cheaper than the 756.1-second carve factorial because the LoopTF arms train somewhat faster under the fresh seed block, but the substrate remains materially more expensive than the GRU. This keeps factorial mechanism isolation feasible; it does not justify substrate promotion because every LoopTF arm still lost the frozen GRU architecture challenge.


## ranker-embnorm-ordering-v1 measured cost `[MEASURED]`

The two-arm, three-seed competitive-GRU transfer recorded 39.61 CPU-seconds of model fitting plus environment collection. Embedding RMSNorm adds only 64 parameters and trains in the same inexpensive envelope as the baseline. The cheap negative result is useful evidence: it closes the competitive-transfer question without consuming paired closed-loop evaluation budget.
