# Cross-branch qualification memo (work item 6) — 2026-12-02 `[REPO]`

## Divergence measurement
`ops/unified_core.py` differs by +548 lines between `devin/megaplan-v2` (mega
worktree) and `devin/mdp-implementation-ucr` (this worktree); `training/wm_pretrain.py`
by +21. The ucr branch carries the measured economic-experience pipeline:
continuous substrate, K3Loop transition (hist_k=5), RankerCont, uncertainty-
penalized PUCT, drop_reset_transients data hygiene, pricevar+raisevar
identification repairs. The megaplan branch predates all of it.

## What transfers (validated here, consumable there)
1. `drop_reset_transients` — pure data-pipeline filter, zero risk, no env change [MEASURED adopt]
2. The identification-repair method: pricevar and raisevar collection policies
   are self-contained and branch-independent [MEASURED]
3. Ranker-consolidation-on-full-manifold (the watershed repair) is a training-recipe
   change, portable independently of architecture [MEASURED]
4. Ontology validation/audit tooling (`ontology/`) is repo-global, not branch-coupled

## What does not transfer blindly
- The K3Loop/continuous decision path is tightly coupled to this branch's obs_features
  interface and evaluation protocol; porting requires requalification, not copying.
- unc_weight=1.0 and depth-2 operating point were qualified on THIS branch's axes.

## Verdict
The economic experience pipeline is qualified ON THIS BRANCH only `[MEASURED]`.
Cross-branch transfer is a requalification project, not a merge. Recommendation:
keep the research line here; when the venture-side system (megaplan) needs neural
decision-making, port the recipe ingredients (1-4 above) individually with
fit-level then decision-level measurement per the doctrine. No blind merge —
consistent with the branch-reconciliation precedent.
