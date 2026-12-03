# External reviewer handoff (AEAN-ARQ-001)

Date: 2026-12-03. Review target: branch `devin/pinned-candidate-v1`,
pinned at commit 4684cb2 (devin/mdp-implementation-ucr tip) plus
reconciliation documentation commits.

## What is claimed (and exactly what it means)

1. **UCR synthetic-local lifecycle qualification reproduces independently**
   — 20/20 frozen scenarios pass on the pinned candidate, re-run from a
   clean worktree. Scope: control-plane integrity ONLY (receipts, ordering,
   authorization discipline, no auto-promotion). Explicit non-claims:
   real-world outcome, customer competence, causal proof, atomic
   cross-store transactions, superior economic judgment.
2. **The original Codex 16-stage contract was never operationalized** —
   no complete 16-case runner exists in any branch (status NOT_RUN in
   its own manifest). The Devin 12-stage suite covers the same 20 cases
   but compresses objective/state/decision/attribution into other stages.
   Reviewer question: is compression acceptable, or must the 16-stage
   decomposition be built? This is a contract-governance decision,
   not a code defect.
3. **Regression reality**: 23 failed/4 errors/2794 passed — ALL failures
   classified (02B): missing artifacts (15+4) and megaplan/ucr document
   contract divergence (8). Zero in protected execution or decision logic.
4. **Neural architecture**: exactly one neural component has positive
   decision-level evidence (K3Loop transition+ranker inside PUCT search,
   synthetic regimes, selection-conditional). It is strictly dominated
   as a state forecaster by persistence. All other neural components
   (KimiK3, Loop Transformer, SharedRecurrentCore) are untrained
   reference implementations with zero operational usage.
5. **A trivial statistical baseline is strong**: ridge-MPC fitted on
   existing buffer data survives 0.90 in all four regimes on fresh
   seeds (n=30/regime) — vs rules 0.80/0.80/0.87/0.93. The neural arms
   of the matched comparison are still running at time of writing;
   their results will be in data/phase4_*.json with the frozen contract
   in 04_PHASE4_PREREGISTERED_EVALUATION_CONTRACT.md.
6. **Gate A is fact-blocked on operator inputs only** — the machinery
   works; the humans/facts are missing (Phase-6 checklist).

## What the reviewer should scrutinize hardest

- Is the selection-conditional neural superiority claim (train-N-select-1)
  honestly bounded? The campaign evidence says instance quality dominates
  outcomes; a selected instance is not a population-level guarantee.
- Is the compression of 16 stages into 12 material for lifecycle-control
  evidence? (Both manifests in audit/.)
- Is the ridge-MPC baseline implementation fair (fit on the same buffer
  the neural model trained on — legitimate shared-data comparison, but
  check the one-step cash objective: survival-oriented greedy, lower
  in-distribution returns than rules)?
- Are the document-contract regression failures correctly dispositioned
  as reconciliation debt rather than hidden by re-pointing tests?

## Reproduction

```
git worktree add <path> 4684cb2
cd <path>
python scripts/ucr_lifecycle_qualification.py   # 4 implemented gates
python -m pytest tests                          # full regression, ~29min
python scripts/phase4_abcomparison.py cheap     # rules+ridge arms, ~1min
```
Neural arms require the checkpoint artifacts (sha256-manifested in
audit/ens_checkpoint_manifest_v1.json; binaries are untracked — available
in the operator's ucr worktree data/). Artifact availability for
independent reviewers is itself an open reconciliation item (02B).

## Explicitly NOT for review sign-off

production deployment, real-world entrepreneurial competence, causal
claims from simulation, any external action authority. Gate A remains
operator-blocked; no reviewer sign-off substitutes for the missing
professional reviews.
