# AEAN-ARQ-001 — Reconciled architecture specification (capstone)

Date: 2026-12-03. Branch devin/pinned-candidate-v1 @ 4684cb2+docs.
This is the single authoritative consolidated verdict; per-phase
documents hold detail. All numbers [MEASURED] unless labeled.

## Universal progression record

- baseline commit: 4684cb2 (devin/mdp-implementation-ucr tip)
- candidate: same + reconciliation documentation/scripts commits
- implementation changes: NONE to governed runtime — reconciliation
  was measurement/documentation-only by design; new artifacts are
  additive scripts (phase4/phase7 harnesses) and docs
- frozen contracts: 04 (A-H comparison), 07 (continual learning),
  pre-existing frozen UCR/AST manifests honored unchanged
- reproduction commands: per artifact 10 handoff
- resource consumption: regression 1719s; A-H comparison ~5 machine-
  hours across 4 workers; peak RSS 220.8MB neural episode [MEASURED];
  zero expenditure, zero downloads
- security findings: 09 register (unmarked-drift undetectability
  standing; artifact-provenance debt; document-contract divergence)
- independent review status: handoff prepared (10), no review yet
- operator blockers: Gate A facts/reviews/consent (06); integration
  branch decision; artifact availability for reviewers

## Phase verdicts

| phase | status |
|---|---|
| P1 repository reconciliation | QUALIFIED_WITH_LIMITATIONS |
| P2 UCR/AST qualification | QUALIFIED_WITH_LIMITATIONS |
| P3 neural consolidation | QUALIFIED_WITH_LIMITATIONS |
| P4 K3Loop A-H comparison | QUALIFIED (measurement) — NO_ADVANCE for all neural candidates |
| P5 world-model qualification | QUALIFIED_WITH_LIMITATIONS |
| P6 real-world experience | BLOCKED_EXTERNAL |
| P7 continual learning | NOT_RUN — contract frozen, infrastructure verified feasible |

## The one-paragraph truth

AEAN's operational intelligence is a deterministic rules + statistical
(ridge/persistence/EWMA) advisory core inside a governed lifecycle
control plane whose synthetic-local integrity is independently
reproduced (20/20 frozen scenarios). Its neural research line (K3Loop)
is real but instance- and seed-batch-dependent: on fresh uncontaminated
seeds it does not beat a trivial ridge-MPC baseline fitted on the same
data, its central architectural claim (distributional dominance) does
not reproduce as a population result, its ensemble mode is measurably
harmful, and its uncertainty heads are uncalibrated. No neural component
is in or ready for the operational path. Real-world entrepreneurial
competence is unestablished and correctly blocked on operator-side
Gate A inputs. The divergent branches are complementary rather than
competing; integration is an operator decision now fully evidenced.

## Standing operator decisions requested

1. Integration: adopt ucr-line as trunk with megaplan authority/evidence
   spine ported (recommendation in 01), or alternative disposition.
2. Contract governance: rule on 16-stage vs 12-stage lifecycle protocol
   (build the missing runner or amend the contract).
3. Operational policy: rules vs ridge-MPC survival/return tradeoff
   (1.59 vs 1.01 in-dist return; 0.80 vs 0.90 survival).
4. Gate A: work the Phase-6 checklist (operator facts, reviewers,
   recruitment channel).
5. Phase-7 execution authorization: contract frozen; ~6-10 machine-hours
   additional compute, no other cost.
6. Artifact availability: how external reviewers access checkpoint
   binaries (untracked, sha256-manifested).
